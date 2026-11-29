package com.erp.procurement.invoice;

import java.math.BigDecimal;
import java.util.List;

/** Fields pulled out of a supplier invoice, whichever extractor produced them. */
public record ExtractedInvoice(
        String invoiceNumber,
        String vendorName,
        String purchaseOrderReference,
        BigDecimal total,
        List<Line> lines,
        String extractor
) {
    public record Line(String productCode, BigDecimal quantity, BigDecimal unitPrice) {
    }
}
