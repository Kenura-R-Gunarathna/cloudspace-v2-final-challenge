package com.erp.identity.domain;

import jakarta.persistence.*;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;

import java.time.Instant;
import java.util.Arrays;
import java.util.List;
import java.util.UUID;

@Entity
@Table(name = "users")
@Getter
@Setter
@NoArgsConstructor
public class User {

    @Id
    @GeneratedValue
    private UUID id;

    @Column(name = "tenant_id", nullable = false)
    private UUID tenantId;

    @Column(nullable = false)
    private String username;

    @Column(nullable = false)
    private String email;

    @Column(name = "password_hash", nullable = false)
    private String passwordHash;

    @Column(nullable = false)
    private String roles;

    @Column(nullable = false)
    private boolean enabled = true;

    /** LOCAL (username + password) or SSO (corporate identity provider). */
    @Column(name = "auth_provider", nullable = false, length = 20)
    private String authProvider = AUTH_LOCAL;

    /** Immutable IdP subject ("sub"/"oid") an SSO account is bound to. */
    @Column(name = "external_subject")
    private String externalSubject;

    public static final String AUTH_LOCAL = "LOCAL";
    public static final String AUTH_SSO = "SSO";

    @Column(name = "created_at", nullable = false, updatable = false)
    private Instant createdAt;

    @Column(name = "updated_at", nullable = false)
    private Instant updatedAt;

    @PrePersist
    void onCreate() {
        Instant now = Instant.now();
        this.createdAt = now;
        this.updatedAt = now;
    }

    @PreUpdate
    void onUpdate() {
        this.updatedAt = Instant.now();
    }

    public List<String> roleList() {
        return Arrays.asList(roles.split(","));
    }
}
