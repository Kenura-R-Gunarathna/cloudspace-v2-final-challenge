package com.erp.identity.sso;

import org.springframework.boot.context.properties.ConfigurationProperties;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Corporate identity provider settings (app.sso.*). The same code serves
 * Microsoft Entra ID in Azure and Keycloak locally - only these values change:
 * <pre>
 *   Entra ID: issuer-uri  = https://login.microsoftonline.com/{tenant-id}/v2.0
 *             jwk-set-uri = https://login.microsoftonline.com/{tenant-id}/discovery/v2.0/keys
 *             audience    = the API app registration's Application ID URI / client id
 * </pre>
 */
@ConfigurationProperties(prefix = "app.sso")
public class SsoProperties {

    private boolean enabled;
    private String issuerUri;
    private String jwkSetUri;
    private String audience;
    private String tenantSlug = "default";
    private Map<String, String> roleMapping = new LinkedHashMap<>();

    public boolean isEnabled() { return enabled; }
    public void setEnabled(boolean enabled) { this.enabled = enabled; }
    public String getIssuerUri() { return issuerUri; }
    public void setIssuerUri(String issuerUri) { this.issuerUri = issuerUri; }
    public String getJwkSetUri() { return jwkSetUri; }
    public void setJwkSetUri(String jwkSetUri) { this.jwkSetUri = jwkSetUri; }
    public String getAudience() { return audience; }
    public void setAudience(String audience) { this.audience = audience; }
    public String getTenantSlug() { return tenantSlug; }
    public void setTenantSlug(String tenantSlug) { this.tenantSlug = tenantSlug; }
    public Map<String, String> getRoleMapping() { return roleMapping; }
    public void setRoleMapping(Map<String, String> roleMapping) { this.roleMapping = roleMapping; }
}
