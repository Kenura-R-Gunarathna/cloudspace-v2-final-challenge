package com.erp.procurement.invoice;

import com.erp.procurement.service.ProcurementException;
import org.springframework.http.ContentDisposition;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping("/api/v1/purchase-orders/{purchaseOrderId}/invoices")
public class InvoiceController {

    private final InvoiceService invoiceService;

    public InvoiceController(InvoiceService invoiceService) {
        this.invoiceService = invoiceService;
    }

    @PostMapping(consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public ResponseEntity<InvoiceResponse> upload(@PathVariable UUID purchaseOrderId,
                                                  @RequestPart("file") MultipartFile file) {
        byte[] content;
        try {
            content = file.getBytes();
        } catch (IOException e) {
            throw new ProcurementException(HttpStatus.BAD_REQUEST, "Could not read uploaded file");
        }
        SupplierInvoice inv = invoiceService.upload(purchaseOrderId, file.getOriginalFilename(), content);
        return ResponseEntity.status(HttpStatus.CREATED).body(InvoiceResponse.from(inv));
    }

    @GetMapping
    public ResponseEntity<List<InvoiceResponse>> list(@PathVariable UUID purchaseOrderId) {
        return ResponseEntity.ok(invoiceService.list(purchaseOrderId).stream().map(InvoiceResponse::from).toList());
    }

    @GetMapping("/{invoiceId}/file")
    public ResponseEntity<byte[]> file(@PathVariable UUID purchaseOrderId, @PathVariable UUID invoiceId) {
        SupplierInvoice inv = invoiceService.get(purchaseOrderId, invoiceId);
        return ResponseEntity.ok()
                .contentType(MediaType.APPLICATION_PDF)
                .header(HttpHeaders.CONTENT_DISPOSITION,
                        ContentDisposition.attachment().filename(inv.getFileName()).build().toString())
                .header("X-Content-Type-Options", "nosniff")
                .body(invoiceService.download(inv));
    }
}
