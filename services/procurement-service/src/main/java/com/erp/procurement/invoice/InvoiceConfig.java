package com.erp.procurement.invoice;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Lazy;

@Configuration
public class InvoiceConfig {

    private static final Logger log = LoggerFactory.getLogger(InvoiceConfig.class);

    @Bean
    @Lazy
    InvoiceStorage invoiceStorage(@Value("${app.storage.connection-string:}") String connectionString,
                                  @Value("${app.storage.account-url:}") String accountUrl,
                                  @Value("${app.storage.invoice-container:invoices}") String container) {
        return new InvoiceStorage(connectionString, accountUrl, container);
    }

    @Bean
    InvoiceExtractor invoiceExtractor(@Value("${app.docint.endpoint:}") String endpoint,
                                      @Value("${app.docint.key:}") String key,
                                      @Value("${app.docint.api-version:2024-11-30}") String apiVersion) {
        if (endpoint == null || endpoint.isBlank()) {
            log.info("Invoice extraction: local PDF text extractor (no Document Intelligence endpoint configured)");
            return new PdfTextInvoiceExtractor();
        }
        log.info("Invoice extraction: Azure AI Document Intelligence at {}", endpoint);
        return new DocumentIntelligenceInvoiceExtractor(endpoint, key, apiVersion);
    }
}
