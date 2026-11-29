package com.erp.identity.web;

import com.erp.identity.service.AuthService;
import com.erp.identity.sso.SsoService;
import com.erp.identity.web.dto.SsoExchangeRequest;
import com.erp.identity.web.dto.AuthResponse;
import com.erp.identity.web.dto.LoginRequest;
import com.erp.identity.web.dto.RefreshRequest;
import com.erp.identity.web.dto.RegisterRequest;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/v1/auth")
public class AuthController {

    private final AuthService authService;
    private final SsoService ssoService;

    public AuthController(AuthService authService, SsoService ssoService) {
        this.authService = authService;
        this.ssoService = ssoService;
    }

    /** Exchange an Entra ID / Keycloak access token for an ERP token (SSO sign-in). */
    @PostMapping("/sso/exchange")
    public ResponseEntity<AuthResponse> ssoExchange(@Valid @RequestBody SsoExchangeRequest request) {
        return ResponseEntity.ok(ssoService.exchange(request.accessToken()));
    }

    @PostMapping("/register")
    public ResponseEntity<AuthResponse> register(@Valid @RequestBody RegisterRequest request) {
        return ResponseEntity.status(HttpStatus.CREATED).body(authService.register(request));
    }

    @PostMapping("/login")
    public ResponseEntity<AuthResponse> login(@Valid @RequestBody LoginRequest request) {
        return ResponseEntity.ok(authService.login(request));
    }

    @PostMapping("/refresh")
    public ResponseEntity<AuthResponse> refresh(@Valid @RequestBody RefreshRequest request) {
        return ResponseEntity.ok(authService.refresh(request.refreshToken()));
    }
}
