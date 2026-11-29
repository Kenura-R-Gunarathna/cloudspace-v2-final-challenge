#!/bin/sh
set -e

# Regenerate env-config.js from container env vars so the same built image can
# be repointed without a rebuild.
#   API_BASE_URL unset -> http://localhost:18080 (gateway published directly)
#   API_BASE_URL ""    -> same origin: /api/... on the host that served the page
#                         (behind the edge / Azure Front Door)
#   SSO_*              -> OIDC sign-in (Entra ID in Azure, Keycloak locally);
#                         SSO_AUTHORITY empty hides the SSO button.
json_escape() { printf '%s' "$1" | sed 's/\\/\\\\/g; s/"/\\"/g'; }

cat > /usr/share/nginx/html/env-config.js <<JS
window.__API_BASE_URL__ = "$(json_escape "${API_BASE_URL-http://localhost:18080}")";
window.__SSO__ = {
  authority: "$(json_escape "${SSO_AUTHORITY:-}")",
  clientId: "$(json_escape "${SSO_CLIENT_ID:-}")",
  scope: "$(json_escape "${SSO_SCOPE:-openid profile email}")",
  label: "$(json_escape "${SSO_LABEL:-Sign in with SSO}")"
};
JS

exec nginx -g "daemon off;"
