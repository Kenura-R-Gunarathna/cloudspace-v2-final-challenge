package com.erp.procurement.invoice;

/** Turns invoice PDF bytes into structured fields. */
public interface InvoiceExtractor {
    ExtractedInvoice extract(byte[] pdf);
}
