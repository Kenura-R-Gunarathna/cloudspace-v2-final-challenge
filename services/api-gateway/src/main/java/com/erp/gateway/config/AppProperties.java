package com.erp.gateway.config;

import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.stereotype.Component;

import java.util.ArrayList;
import java.util.List;

@Component
@ConfigurationProperties(prefix = "app")
public class AppProperties {

    private List<String> publicPaths = new ArrayList<>();

    /**
     * Header carrying the real client IP, set by a trusted edge that overwrites
     * any client-supplied value (Azure Front Door: X-Azure-ClientIP). Blank means
     * "use the TCP peer address". Only set this when the gateway is reachable
     * exclusively through that edge, otherwise callers could spoof it.
     */
    private String clientIpHeader = "";

    public List<String> getPublicPaths() {
        return publicPaths;
    }

    public void setPublicPaths(List<String> publicPaths) {
        this.publicPaths = publicPaths;
    }

    public String getClientIpHeader() {
        return clientIpHeader;
    }

    public void setClientIpHeader(String clientIpHeader) {
        this.clientIpHeader = clientIpHeader;
    }
}
