package com.erp.gateway.filter;

import com.erp.gateway.config.AppProperties;
import com.erp.gateway.config.GatewayJwtService;
import io.jsonwebtoken.Claims;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.cloud.gateway.filter.GatewayFilterChain;
import org.springframework.cloud.gateway.filter.GlobalFilter;
import org.springframework.core.Ordered;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.server.reactive.ServerHttpRequest;
import org.springframework.http.server.reactive.ServerHttpResponse;
import org.springframework.stereotype.Component;
import org.springframework.web.server.ServerWebExchange;
import reactor.core.publisher.Mono;

import java.nio.charset.StandardCharsets;
import java.util.List;

/**
 * Verifies the caller's JWT and, on success, replaces any X-Tenant-Id /
 * X-User-Id / X-Roles headers the caller sent (never trust those from
 * outside) with values derived from the verified token before forwarding
 * downstream. Downstream services trust those headers implicitly - this
 * filter is the trust boundary for the whole cluster.
 */
@Component
public class JwtAuthenticationFilter implements GlobalFilter, Ordered {

    private static final Logger log = LoggerFactory.getLogger(JwtAuthenticationFilter.class);
    private static final List<String> IDENTITY_HEADERS = List.of("X-Tenant-Id", "X-User-Id", "X-Roles");

    private final GatewayJwtService jwtService;
    private final AppProperties properties;

    public JwtAuthenticationFilter(GatewayJwtService jwtService, AppProperties properties) {
        this.jwtService = jwtService;
        this.properties = properties;
    }

    @Override
    public int getOrder() {
        return -100;
    }

    @Override
    public Mono<Void> filter(ServerWebExchange exchange, GatewayFilterChain chain) {
        String path = exchange.getRequest().getURI().getPath();
        if (isPublic(path)) {
            // Public routes carry no verified identity, so drop any identity
            // headers the caller supplied instead of forwarding them.
            ServerHttpRequest stripped = exchange.getRequest().mutate()
                    .headers(headers -> IDENTITY_HEADERS.forEach(headers::remove))
                    .build();
            return chain.filter(exchange.mutate().request(stripped).build());
        }

        String authHeader = exchange.getRequest().getHeaders().getFirst(HttpHeaders.AUTHORIZATION);
        if (authHeader == null || !authHeader.startsWith("Bearer ")) {
            return unauthorized(exchange, "Missing bearer token");
        }

        String token = authHeader.substring(7);
        Claims claims;
        try {
            claims = jwtService.parseAndValidate(token);
        } catch (Exception e) {
            log.debug("JWT validation failed: {}", e.getMessage());
            return unauthorized(exchange, "Invalid or expired token");
        }

        String userId = claims.get("uid", String.class);
        String tenantId = claims.get("tid", String.class);
        @SuppressWarnings("unchecked")
        List<String> roles = claims.get("roles", List.class);
        String rolesHeader = roles == null ? "" : String.join(",", roles);

        ServerHttpRequest mutatedRequest = exchange.getRequest().mutate()
                .headers(headers -> {
                    IDENTITY_HEADERS.forEach(headers::remove);
                    headers.set("X-Tenant-Id", tenantId);
                    headers.set("X-User-Id", userId);
                    headers.set("X-Roles", rolesHeader);
                })
                .build();

        return chain.filter(exchange.mutate().request(mutatedRequest).build());
    }

    private boolean isPublic(String path) {
        return properties.getPublicPaths().stream().anyMatch(path::startsWith);
    }

    private Mono<Void> unauthorized(ServerWebExchange exchange, String message) {
        ServerHttpResponse response = exchange.getResponse();
        response.setStatusCode(HttpStatus.UNAUTHORIZED);
        response.getHeaders().add(HttpHeaders.CONTENT_TYPE, "application/json");
        byte[] bytes = ("{\"error\":\"Unauthorized\",\"message\":\"" + message + "\"}").getBytes(StandardCharsets.UTF_8);
        return response.writeWith(Mono.just(response.bufferFactory().wrap(bytes)));
    }
}
