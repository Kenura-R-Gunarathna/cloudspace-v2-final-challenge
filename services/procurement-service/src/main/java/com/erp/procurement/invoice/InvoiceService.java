package com.erp.procurement.invoice;

import com.erp.procurement.config.TenantContext;
import com.erp.procurement.domain.PurchaseOrder;
import com.erp.procurement.domain.PurchaseOrderLine;
import com.erp.procurement.domain.PurchaseOrderStatus;
import com.erp.procurement.repository.PurchaseOrderRepository;
import com.erp.procurement.service.ProcurementException;
import org.springframework.context.annotation.Lazy;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.UUID;

/**
 * Supplier invoice intake with an automated three-way match:
 * invoice (extracted) vs purchase order (ordered) vs goods receipt (received).
 * Only mismatches need a human - the month-end bottleneck in the architecture notes.
 */
@Service
public class InvoiceService {

    static final long MAX_BYTES = 10L * 1024 * 1024;
    private static final BigDecimal TOLERANCE = new BigDecimal("0.01");

    private final PurchaseOrderRepository purchaseOrders;
    private final SupplierInvoiceRepository invoices;
    private final InvoiceStorage storage;
    private final InvoiceExtractor extractor;

    public InvoiceService(PurchaseOrderRepository purchaseOrders, SupplierInvoiceRepository invoices,
                          @Lazy InvoiceStorage storage, InvoiceExtractor extractor) {
        this.purchaseOrders = purchaseOrders;
        this.invoices = invoices;
        this.storage = storage;
        this.extractor = extractor;
    }

    // Deliberately not @Transactional: extraction (Document Intelligence can take
    // seconds) must not pin a pooled DB connection; only the final save is a tx.
    public SupplierInvoice upload(UUID purchaseOrderId, String fileName, byte[] content) {
        TenantContext.Ctx ctx = TenantContext.get();
        validatePdf(content);
        PurchaseOrder po = loadPo(purchaseOrderId, ctx.tenantId());

        ExtractedInvoice extracted = extractor.extract(content);
        List<String> discrepancies = match(po, extracted);

        SupplierInvoice inv = new SupplierInvoice();
        inv.setId(UUID.randomUUID());
        inv.setTenantId(ctx.tenantId());
        inv.setPurchaseOrderId(po.getId());
        inv.setBlobName(ctx.tenantId() + "/" + po.getId() + "/" + inv.getId() + ".pdf");
        inv.setFileName(sanitize(fileName));
        inv.setFileSize(content.length);
        inv.setInvoiceNumber(truncate(extracted.invoiceNumber(), 100));
        inv.setVendorName(truncate(extracted.vendorName(), 255));
        inv.setPoReference(truncate(extracted.purchaseOrderReference(), 100));
        inv.setInvoiceTotal(extracted.total());
        inv.setExtractor(extracted.extractor());
        inv.setUploadedBy(ctx.userId());
        inv.setStatus(discrepancies.isEmpty() ? SupplierInvoice.Status.MATCHED : SupplierInvoice.Status.NEEDS_REVIEW);
        inv.setDiscrepancies(discrepancies.isEmpty() ? null : String.join("\n", discrepancies));

        storage.put(inv.getBlobName(), content);
        return invoices.save(inv);
    }

    @Transactional(readOnly = true)
    public List<SupplierInvoice> list(UUID purchaseOrderId) {
        UUID tenantId = TenantContext.get().tenantId();
        loadPo(purchaseOrderId, tenantId);
        return invoices.findByTenantIdAndPurchaseOrderIdOrderByCreatedAtDesc(tenantId, purchaseOrderId);
    }

    @Transactional(readOnly = true)
    public SupplierInvoice get(UUID purchaseOrderId, UUID invoiceId) {
        return invoices.findByIdAndTenantIdAndPurchaseOrderId(invoiceId, TenantContext.get().tenantId(), purchaseOrderId)
                .orElseThrow(() -> new ProcurementException(HttpStatus.NOT_FOUND, "Invoice not found"));
    }

    public byte[] download(SupplierInvoice invoice) {
        return storage.get(invoice.getBlobName());
    }

    static List<String> match(PurchaseOrder po, ExtractedInvoice inv) {
        List<String> issues = new ArrayList<>();
        if (inv.purchaseOrderReference() == null) {
            issues.add("No purchase order reference found on the invoice");
        } else if (!inv.purchaseOrderReference().equalsIgnoreCase(po.getId().toString())) {
            issues.add("Invoice references PO " + inv.purchaseOrderReference() + ", not " + po.getId());
        }
        if (po.getStatus() != PurchaseOrderStatus.RECEIVED) {
            issues.add("Goods not received yet (PO status " + po.getStatus() + ")");
        }
        if (inv.total() == null) {
            issues.add("No invoice total found");
        } else if (inv.total().subtract(po.getTotalAmount()).abs().compareTo(TOLERANCE) > 0) {
            issues.add("Invoice total " + inv.total().toPlainString() + " does not match PO total "
                    + po.getTotalAmount().toPlainString());
        }
        if (!inv.lines().isEmpty()) {
            BigDecimal invoiced = inv.lines().stream().map(ExtractedInvoice.Line::quantity)
                    .filter(q -> q != null).reduce(BigDecimal.ZERO, BigDecimal::add);
            BigDecimal ordered = po.getLines().stream().map(PurchaseOrderLine::getQuantity)
                    .reduce(BigDecimal.ZERO, BigDecimal::add);
            if (invoiced.compareTo(ordered) != 0) {
                issues.add("Invoiced quantity " + invoiced.stripTrailingZeros().toPlainString()
                        + " does not match received quantity " + ordered.stripTrailingZeros().toPlainString());
            }
        }
        return issues;
    }

    private PurchaseOrder loadPo(UUID id, UUID tenantId) {
        return purchaseOrders.findByIdAndTenantIdFetchLines(id, tenantId)
                .orElseThrow(() -> new ProcurementException(HttpStatus.NOT_FOUND, "Purchase order not found: " + id));
    }

    private static void validatePdf(byte[] content) {
        if (content == null || content.length == 0) {
            throw new ProcurementException(HttpStatus.BAD_REQUEST, "Empty file");
        }
        if (content.length > MAX_BYTES) {
            throw new ProcurementException(HttpStatus.PAYLOAD_TOO_LARGE, "Invoice PDF exceeds 10 MB");
        }
        byte[] magic = "%PDF-".getBytes();
        if (content.length < magic.length || !Arrays.equals(Arrays.copyOf(content, magic.length), magic)) {
            throw new ProcurementException(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "Only PDF invoices are accepted");
        }
    }

    private static String sanitize(String name) {
        String base = name == null ? "invoice.pdf" : name.replaceAll(".*[/\\\\]", "");
        base = base.replaceAll("[^A-Za-z0-9._ -]", "_");
        return truncate(base.isBlank() ? "invoice.pdf" : base, 255);
    }

    private static String truncate(String s, int max) {
        return s == null || s.length() <= max ? s : s.substring(0, max);
    }
}
