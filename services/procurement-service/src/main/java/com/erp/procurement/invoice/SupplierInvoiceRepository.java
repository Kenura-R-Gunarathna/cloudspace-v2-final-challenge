package com.erp.procurement.invoice;

import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;
import java.util.Optional;
import java.util.UUID;

public interface SupplierInvoiceRepository extends JpaRepository<SupplierInvoice, UUID> {

    List<SupplierInvoice> findByTenantIdAndPurchaseOrderIdOrderByCreatedAtDesc(UUID tenantId, UUID purchaseOrderId);

    Optional<SupplierInvoice> findByIdAndTenantIdAndPurchaseOrderId(UUID id, UUID tenantId, UUID purchaseOrderId);
}
