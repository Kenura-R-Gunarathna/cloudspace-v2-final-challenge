package com.erp.procurement.invoice;

import jakarta.persistence.*;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;
import org.springframework.data.domain.Persistable;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.UUID;

@Entity
@Table(name = "supplier_invoices")
@Getter
@Setter
@NoArgsConstructor
public class SupplierInvoice implements Persistable<UUID> {

    public enum Status { MATCHED, NEEDS_REVIEW }

    @Id
    private UUID id;

    @Transient
    private boolean isNew = true;

    @Column(name = "tenant_id", nullable = false)
    private UUID tenantId;

    @Column(name = "purchase_order_id", nullable = false)
    private UUID purchaseOrderId;

    @Column(name = "blob_name", nullable = false)
    private String blobName;

    @Column(name = "file_name", nullable = false)
    private String fileName;

    @Column(name = "file_size", nullable = false)
    private long fileSize;

    @Column(name = "invoice_number")
    private String invoiceNumber;

    @Column(name = "vendor_name")
    private String vendorName;

    @Column(name = "po_reference")
    private String poReference;

    @Column(name = "invoice_total")
    private BigDecimal invoiceTotal;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 20)
    private Status status;

    @Column(columnDefinition = "TEXT")
    private String discrepancies;

    @Column(nullable = false, length = 40)
    private String extractor;

    @Column(name = "uploaded_by", nullable = false)
    private UUID uploadedBy;

    @Column(name = "created_at", nullable = false, updatable = false)
    private Instant createdAt;

    @Override
    public boolean isNew() {
        return isNew;
    }

    @PrePersist
    void onCreate() {
        createdAt = Instant.now();
    }

    @PostPersist
    @PostLoad
    void markNotNew() {
        isNew = false;
    }
}
