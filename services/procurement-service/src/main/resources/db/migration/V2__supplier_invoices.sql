-- Supplier invoices: PDF in Blob storage, extracted fields + three-way match
-- result (invoice vs purchase order vs goods receipt).
CREATE TABLE supplier_invoices (
    id                UUID PRIMARY KEY,
    tenant_id         UUID NOT NULL,
    purchase_order_id UUID NOT NULL REFERENCES purchase_orders(id),
    blob_name         VARCHAR(400) NOT NULL,
    file_name         VARCHAR(255) NOT NULL,
    file_size         BIGINT NOT NULL,
    invoice_number    VARCHAR(100),
    vendor_name       VARCHAR(255),
    po_reference      VARCHAR(100),
    invoice_total     NUMERIC(14,2),
    status            VARCHAR(20) NOT NULL,
    discrepancies     TEXT,
    extractor         VARCHAR(40) NOT NULL,
    uploaded_by       UUID NOT NULL,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_supplier_invoices_tenant_po ON supplier_invoices(tenant_id, purchase_order_id);
