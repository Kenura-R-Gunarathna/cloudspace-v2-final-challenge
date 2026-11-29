package com.erp.procurement.invoice;

import com.azure.core.credential.TokenCredential;
import com.azure.core.credential.TokenRequestContext;
import com.azure.identity.DefaultAzureCredentialBuilder;
import com.erp.procurement.service.ProcurementException;
import com.fasterxml.jackson.databind.JsonNode;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;

import java.math.BigDecimal;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.function.Consumer;

/**
 * Azure AI Document Intelligence, prebuilt-invoice model (REST, v4.0 GA).
 * Auth: API key (Key Vault secret) when configured, otherwise the service's
 * Managed Identity ("Cognitive Services User" role) - no key at all in Azure.
 * Called only over the resource's Private Endpoint (public access disabled).
 */
public class DocumentIntelligenceInvoiceExtractor implements InvoiceExtractor {

    private static final Duration TIMEOUT = Duration.ofSeconds(60);

    private final RestClient http;
    private final String analyzeUrl;
    private final String apiKey;
    private final TokenCredential credential;

    public DocumentIntelligenceInvoiceExtractor(String endpoint, String apiKey, String apiVersion) {
        this.http = RestClient.create();
        this.analyzeUrl = endpoint.replaceAll("/+$", "")
                + "/documentintelligence/documentModels/prebuilt-invoice:analyze?api-version=" + apiVersion;
        this.apiKey = apiKey;
        this.credential = (apiKey == null || apiKey.isBlank()) ? new DefaultAzureCredentialBuilder().build() : null;
    }

    @Override
    public ExtractedInvoice extract(byte[] pdf) {
        try {
            ResponseEntity<Void> accepted = http.post().uri(analyzeUrl)
                    .headers(auth())
                    .contentType(MediaType.APPLICATION_PDF)
                    .body(pdf)
                    .retrieve()
                    .toBodilessEntity();
            String operation = accepted.getHeaders().getFirst("Operation-Location");
            if (operation == null) {
                throw new ProcurementException(HttpStatus.BAD_GATEWAY, "Document Intelligence returned no operation");
            }
            Instant deadline = Instant.now().plus(TIMEOUT);
            while (Instant.now().isBefore(deadline)) {
                Thread.sleep(1000);
                JsonNode result = http.get().uri(operation).headers(auth()).retrieve().body(JsonNode.class);
                String status = result == null ? "" : result.path("status").asText();
                if ("succeeded".equals(status)) {
                    return parse(result.path("analyzeResult").path("documents").path(0).path("fields"));
                }
                if ("failed".equals(status)) {
                    throw new ProcurementException(HttpStatus.UNPROCESSABLE_ENTITY, "Document Intelligence could not analyse the invoice");
                }
            }
            throw new ProcurementException(HttpStatus.GATEWAY_TIMEOUT, "Document Intelligence analysis timed out");
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new ProcurementException(HttpStatus.SERVICE_UNAVAILABLE, "Interrupted while analysing invoice");
        } catch (RestClientException e) {
            throw new ProcurementException(HttpStatus.BAD_GATEWAY, "Document Intelligence call failed");
        }
    }

    private Consumer<HttpHeaders> auth() {
        return h -> {
            if (credential == null) {
                h.set("Ocp-Apim-Subscription-Key", apiKey);
            } else {
                h.setBearerAuth(credential.getTokenSync(new TokenRequestContext()
                        .addScopes("https://cognitiveservices.azure.com/.default")).getToken());
            }
        };
    }

    private static ExtractedInvoice parse(JsonNode f) {
        List<ExtractedInvoice.Line> lines = new ArrayList<>();
        for (JsonNode item : f.path("Items").path("valueArray")) {
            JsonNode o = item.path("valueObject");
            lines.add(new ExtractedInvoice.Line(
                    text(o.path("ProductCode")),
                    number(o.path("Quantity").path("valueNumber")),
                    number(o.path("UnitPrice").path("valueCurrency").path("amount"))));
        }
        return new ExtractedInvoice(text(f.path("InvoiceId")), text(f.path("VendorName")),
                text(f.path("PurchaseOrder")), number(f.path("InvoiceTotal").path("valueCurrency").path("amount")),
                lines, "azure-document-intelligence");
    }

    private static String text(JsonNode field) {
        String v = field.path("valueString").asText(null);
        return v != null ? v : field.path("content").asText(null);
    }

    private static BigDecimal number(JsonNode n) {
        return n.isNumber() ? n.decimalValue() : null;
    }
}
