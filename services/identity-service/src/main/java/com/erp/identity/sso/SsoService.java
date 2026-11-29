package com.erp.identity.sso;

import com.erp.identity.domain.Tenant;
import com.erp.identity.domain.User;
import com.erp.identity.repository.UserRepository;
import com.erp.identity.service.AuthException;
import com.erp.identity.service.AuthService;
import com.erp.identity.web.dto.AuthResponse;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.security.oauth2.core.DelegatingOAuth2TokenValidator;
import org.springframework.security.oauth2.core.OAuth2Error;
import org.springframework.security.oauth2.core.OAuth2TokenValidator;
import org.springframework.security.oauth2.core.OAuth2TokenValidatorResult;
import org.springframework.security.oauth2.jose.jws.SignatureAlgorithm;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.security.oauth2.jwt.JwtException;
import org.springframework.security.oauth2.jwt.JwtValidators;
import org.springframework.security.oauth2.jwt.NimbusJwtDecoder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.security.SecureRandom;
import java.util.Base64;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

/**
 * Exchanges a corporate IdP access token (Entra ID / Keycloak) for an ERP token.
 * <ol>
 *   <li>Verifies signature (IdP JWKS, RS256), issuer, audience and expiry.</li>
 *   <li>Maps IdP app roles to ERP roles; a user with no mapped role is refused.</li>
 *   <li>Just-in-time provisions the ERP account, bound to the immutable IdP
 *       subject so a same-named local account can never be taken over.</li>
 * </ol>
 */
@Service
public class SsoService {

    private static final Logger log = LoggerFactory.getLogger(SsoService.class);

    private final SsoProperties props;
    private final UserRepository userRepository;
    private final AuthService authService;
    private final PasswordEncoder passwordEncoder;
    private final SecureRandom random = new SecureRandom();
    private volatile JwtDecoder decoder;

    public SsoService(SsoProperties props, UserRepository userRepository, AuthService authService,
                      PasswordEncoder passwordEncoder) {
        this.props = props;
        this.userRepository = userRepository;
        this.authService = authService;
        this.passwordEncoder = passwordEncoder;
    }

    @Transactional
    public AuthResponse exchange(String idpAccessToken) {
        if (!props.isEnabled()) {
            throw new AuthException(HttpStatus.NOT_FOUND, "Single sign-on is not enabled");
        }
        Jwt jwt;
        try {
            jwt = decoder().decode(idpAccessToken);
        } catch (JwtException e) {
            log.debug("Rejected IdP token: {}", e.getMessage());
            throw new AuthException(HttpStatus.UNAUTHORIZED, "Invalid identity provider token");
        }

        List<String> erpRoles = mapRoles(jwt);
        if (erpRoles.isEmpty()) {
            throw new AuthException(HttpStatus.FORBIDDEN, "No ERP role assigned to this account in the identity provider");
        }

        String subject = jwt.getSubject();
        String username = firstNonBlank(jwt.getClaimAsString("preferred_username"), jwt.getClaimAsString("upn"), subject);
        String email = firstNonBlank(jwt.getClaimAsString("email"), username.contains("@") ? username : null,
                subject + "@sso.invalid");

        Tenant tenant = authService.resolveTenant(props.getTenantSlug());
        User user = userRepository
                .findByTenantIdAndAuthProviderAndExternalSubject(tenant.getId(), User.AUTH_SSO, subject)
                .orElseGet(() -> provision(tenant, subject, username, email));

        if (!user.isEnabled()) {
            throw new AuthException(HttpStatus.FORBIDDEN, "Account disabled");
        }
        // The IdP is authoritative for roles: re-sync on every sign-in.
        user.setRoles(String.join(",", erpRoles));
        userRepository.save(user);
        return authService.issueTokensFor(user);
    }

    private User provision(Tenant tenant, String subject, String username, String email) {
        if (userRepository.existsByTenantIdAndUsername(tenant.getId(), username)
                || userRepository.existsByTenantIdAndEmail(tenant.getId(), email)) {
            throw new AuthException(HttpStatus.CONFLICT,
                    "A local account already uses this username or email; ask an administrator to link it");
        }
        User user = new User();
        user.setTenantId(tenant.getId());
        user.setUsername(username);
        user.setEmail(email);
        user.setAuthProvider(User.AUTH_SSO);
        user.setExternalSubject(subject);
        // Unusable random password: SSO accounts can only sign in through the IdP.
        byte[] bytes = new byte[32];
        random.nextBytes(bytes);
        user.setPasswordHash(passwordEncoder.encode(Base64.getEncoder().encodeToString(bytes)));
        user.setRoles("ROLE_USER");
        user.setEnabled(true);
        log.info("Provisioned SSO account '{}' (tenant {})", username, tenant.getSlug());
        return user;
    }

    private List<String> mapRoles(Jwt jwt) {
        List<String> idpRoles = jwt.getClaimAsStringList("roles");
        Set<String> mapped = new LinkedHashSet<>();
        if (idpRoles != null) {
            for (String role : idpRoles) {
                String erpRole = props.getRoleMapping().get(role);
                if (erpRole != null) {
                    mapped.add(erpRole);
                }
            }
        }
        return List.copyOf(mapped);
    }

    private JwtDecoder decoder() {
        JwtDecoder d = decoder;
        if (d == null) {
            synchronized (this) {
                if (decoder == null) {
                    NimbusJwtDecoder nimbus = NimbusJwtDecoder.withJwkSetUri(props.getJwkSetUri())
                            .jwsAlgorithm(SignatureAlgorithm.RS256)
                            .build();
                    OAuth2TokenValidator<Jwt> audience = token ->
                            token.getAudience() != null && token.getAudience().contains(props.getAudience())
                                    ? OAuth2TokenValidatorResult.success()
                                    : OAuth2TokenValidatorResult.failure(
                                            new OAuth2Error("invalid_token", "Token audience is not the ERP API", null));
                    nimbus.setJwtValidator(new DelegatingOAuth2TokenValidator<>(
                            JwtValidators.createDefaultWithIssuer(props.getIssuerUri()), audience));
                    decoder = nimbus;
                }
                d = decoder;
            }
        }
        return d;
    }

    private static String firstNonBlank(String... values) {
        for (String v : values) {
            if (v != null && !v.isBlank()) {
                return v;
            }
        }
        return null;
    }
}
