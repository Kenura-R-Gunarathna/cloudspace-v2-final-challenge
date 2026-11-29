package com.erp.gateway.config;

import org.springframework.cloud.gateway.filter.ratelimit.KeyResolver;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.server.reactive.ServerHttpRequest;
import reactor.core.publisher.Mono;

import java.net.InetSocketAddress;

/**
 * Rate-limits per authenticated user, so one noisy user cannot exhaust the
 * token bucket for everyone else. Unauthenticated routes (login, refresh)
 * fall back to the client IP for credential-stuffing protection.
 *
 * X-User-Id is safe to key on because JwtAuthenticationFilter (order -100)
 * runs first and either sets it from a verified token or strips it.
 * X-Forwarded-For is deliberately NOT used: its first entry is client-controlled.
 */
@Configuration
public class RateLimiterConfig {

    @Bean
    public KeyResolver userKeyResolver(AppProperties properties) {
        String clientIpHeader = properties.getClientIpHeader();
        return exchange -> {
            ServerHttpRequest request = exchange.getRequest();
            String userId = request.getHeaders().getFirst("X-User-Id");
            if (userId != null && !userId.isBlank()) {
                return Mono.just("user:" + userId);
            }
            if (clientIpHeader != null && !clientIpHeader.isBlank()) {
                String edgeIp = request.getHeaders().getFirst(clientIpHeader);
                if (edgeIp != null && !edgeIp.isBlank()) {
                    return Mono.just("ip:" + edgeIp.trim());
                }
            }
            InetSocketAddress remote = request.getRemoteAddress();
            return Mono.just("ip:" + (remote != null && remote.getAddress() != null
                    ? remote.getAddress().getHostAddress()
                    : "unknown"));
        };
    }
}
