package com.erp.procurement.invoice;

import com.erp.procurement.service.ProcurementException;
import org.apache.pdfbox.Loader;
import org.apache.pdfbox.pdmodel.PDDocument;
import org.apache.pdfbox.text.PDFTextStripper;
import org.springframework.http.HttpStatus;

import java.io.IOException;
import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Local fallback when no Azure AI Document Intelligence endpoint is configured:
 * reads the text layer of a (digitally generated) invoice PDF and pulls fields
 * with label-based patterns. It cannot read scanned images - that is exactly
 * what the prebuilt-invoice model is for in Azure.
 */
public class PdfTextInvoiceExtractor implements InvoiceExtractor {

    private static final String AMOUNT = "([0-9][0-9,]*\\.[0-9]{2})";
    private static final Pattern INVOICE_NO = Pattern.compile("(?im)^\\s*invoice\\s*(?:no\\.?|number|#)\\s*[:#]?\\s*(\\S+)");
    private static final Pattern VENDOR = Pattern.compile("(?im)^\\s*(?:vendor|supplier|from)\\s*[:]\\s*(.+?)\\s*$");
    private static final Pattern PO_REF = Pattern.compile(
            "(?i)\\b(?:PO|purchase\\s+order)\\s*(?:no\\.?|number|#|ref(?:erence)?)?\\s*[:#]?\\s*"
                    + "([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})");
    private static final Pattern TOTAL = Pattern.compile(
            "(?im)^\\s*(?:invoice\\s+|grand\\s+)?total(?:\\s+due)?\\s*:?\\s*(?:[A-Z]{3}\\s*)?" + AMOUNT + "\\s*$");
    private static final Pattern LINE = Pattern.compile(
            "(?im)^\\s*LINE\\s+(\\S+)\\s+([0-9]+(?:\\.[0-9]+)?)\\s+" + AMOUNT + "\\s*$");

    @Override
    public ExtractedInvoice extract(byte[] pdf) {
        String text;
        try (PDDocument doc = Loader.loadPDF(pdf)) {
            if (doc.isEncrypted()) {
                throw new ProcurementException(HttpStatus.UNPROCESSABLE_ENTITY, "Encrypted PDFs are not accepted");
            }
            text = new PDFTextStripper().getText(doc);
        } catch (IOException e) {
            throw new ProcurementException(HttpStatus.BAD_REQUEST, "File is not a readable PDF");
        }

        List<ExtractedInvoice.Line> lines = new ArrayList<>();
        Matcher m = LINE.matcher(text);
        while (m.find()) {
            lines.add(new ExtractedInvoice.Line(m.group(1), new BigDecimal(m.group(2)), amount(m.group(3))));
        }
        BigDecimal total = null;
        Matcher t = TOTAL.matcher(text);
        while (t.find()) {
            total = amount(t.group(1)); // last "Total" wins over earlier subtotals
        }
        return new ExtractedInvoice(first(INVOICE_NO, text), first(VENDOR, text), first(PO_REF, text),
                total, lines, "local-pdf-text");
    }

    private static String first(Pattern p, String text) {
        Matcher m = p.matcher(text);
        return m.find() ? m.group(1).trim() : null;
    }

    private static BigDecimal amount(String s) {
        return new BigDecimal(s.replace(",", ""));
    }
}
