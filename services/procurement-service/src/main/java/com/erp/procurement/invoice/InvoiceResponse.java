package com.erp.procurement.invoice;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.List;
import java.util.UUID;

public record InvoiceResponse(
        UUID id,
        UUID purchaseOrderId,
        String fileName,
        long fileSize,
        String invoiceNumber,
        String vendorName,
        String poReference,
        BigDecimal invoiceTotal,
        SupplierInvoice.Status status,
        List<String> discrepancies,
        String extractor,
        Instant createdAt
) {
    public static InvoiceResponse from(SupplierInvoice i) {
        return new InvoiceResponse(i.getId(), i.getPurchaseOrderId(), i.getFileName(), i.getFileSize(),
                i.getInvoiceNumber(), i.getVendorName(), i.getPoReference(), i.getInvoiceTotal(), i.getStatus(),
                i.getDiscrepancies() == null ? List.of() : List.of(i.getDiscrepancies().split("\n")),
                i.getExtractor(), i.getCreatedAt());
    }
}
