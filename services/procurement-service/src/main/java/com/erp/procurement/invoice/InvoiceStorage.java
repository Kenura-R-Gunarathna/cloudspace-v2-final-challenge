package com.erp.procurement.invoice;

import com.azure.core.util.BinaryData;
import com.azure.identity.DefaultAzureCredentialBuilder;
import com.azure.storage.blob.BlobContainerClient;
import com.azure.storage.blob.BlobServiceClientBuilder;
import com.azure.storage.blob.models.BlobHttpHeaders;
import com.azure.storage.blob.options.BlobParallelUploadOptions;

/**
 * Private Blob container for invoice PDFs. Local: Azurite via connection string.
 * Azure: account URL + Managed Identity ("Storage Blob Data Contributor"),
 * reached over a Private Endpoint with public network access disabled.
 */
public class InvoiceStorage {

    private final BlobContainerClient container;

    public InvoiceStorage(String connectionString, String accountUrl, String containerName) {
        BlobServiceClientBuilder builder = new BlobServiceClientBuilder();
        if (connectionString != null && !connectionString.isBlank()) {
            builder.connectionString(connectionString);
        } else {
            builder.endpoint(accountUrl).credential(new DefaultAzureCredentialBuilder().build());
        }
        this.container = builder.buildClient().getBlobContainerClient(containerName);
    }

    public void put(String blobName, byte[] content) {
        if (!container.exists()) {
            container.create(); // private by default: no anonymous access level is set
        }
        container.getBlobClient(blobName).uploadWithResponse(
                new BlobParallelUploadOptions(BinaryData.fromBytes(content))
                        .setHeaders(new BlobHttpHeaders().setContentType("application/pdf")),
                null, null);
    }

    public byte[] get(String blobName) {
        return container.getBlobClient(blobName).downloadContent().toBytes();
    }
}
