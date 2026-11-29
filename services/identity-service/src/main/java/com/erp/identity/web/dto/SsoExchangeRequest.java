package com.erp.identity.web.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

/** Access token issued by the corporate IdP (Entra ID / Keycloak) for the ERP API audience. */
public record SsoExchangeRequest(@NotBlank @Size(max = 16384) String accessToken) {
}
