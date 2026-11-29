// Single sign-on with the corporate identity provider (Microsoft Entra ID in
// Azure, Keycloak locally) using OpenID Connect Authorization Code + PKCE (S256).
// No client secret exists in the browser. Endpoints come from OIDC discovery, so
// the same code works for both providers; config is injected at container start
// (window.__SSO__, see docker-entrypoint.sh).

const PENDING_KEY = "erp.sso.pending";

export function ssoConfig() {
  const cfg = window.__SSO__;
  return cfg && cfg.authority && cfg.clientId ? cfg : null;
}

function base64Url(bytes) {
  let s = "";
  for (const b of bytes) s += String.fromCharCode(b);
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function randomString(byteLength = 32) {
  return base64Url(crypto.getRandomValues(new Uint8Array(byteLength)));
}

async function discover(authority) {
  const res = await fetch(`${authority.replace(/\/+$/, "")}/.well-known/openid-configuration`);
  if (!res.ok) throw new Error("Identity provider is unavailable");
  return res.json();
}

function redirectUri() {
  return `${window.location.origin}/`;
}

/** Redirects the browser to the identity provider's sign-in page. */
export async function startSsoLogin() {
  const cfg = ssoConfig();
  if (!cfg) throw new Error("Single sign-on is not configured");
  const meta = await discover(cfg.authority);
  const verifier = randomString(48);
  const challenge = base64Url(
    new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier)))
  );
  const state = randomString(16);
  const nonce = randomString(16);
  sessionStorage.setItem(
    PENDING_KEY,
    JSON.stringify({ verifier, state, tokenEndpoint: meta.token_endpoint })
  );
  const params = new URLSearchParams({
    client_id: cfg.clientId,
    response_type: "code",
    redirect_uri: redirectUri(),
    scope: cfg.scope || "openid profile email",
    state,
    nonce,
    code_challenge: challenge,
    code_challenge_method: "S256",
  });
  window.location.assign(`${meta.authorization_endpoint}?${params}`);
}

/** True when the current URL is the identity provider redirecting back to us. */
export function isSsoCallback() {
  const q = new URLSearchParams(window.location.search);
  return (q.has("code") || q.has("error")) && q.has("state") && !!sessionStorage.getItem(PENDING_KEY);
}

/** Completes the redirect: verifies state, redeems the code, returns the IdP access token. */
export async function completeSsoLogin() {
  const q = new URLSearchParams(window.location.search);
  const pending = JSON.parse(sessionStorage.getItem(PENDING_KEY) || "null");
  sessionStorage.removeItem(PENDING_KEY);
  window.history.replaceState({}, document.title, window.location.pathname); // drop code from the URL

  if (!pending || q.get("state") !== pending.state) throw new Error("Sign-in response did not match this browser session");
  if (q.has("error")) throw new Error(q.get("error_description") || q.get("error"));

  const res = await fetch(pending.tokenEndpoint, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      grant_type: "authorization_code",
      client_id: ssoConfig().clientId,
      code: q.get("code"),
      redirect_uri: redirectUri(),
      code_verifier: pending.verifier,
    }),
  });
  if (!res.ok) throw new Error("Could not complete sign-in with the identity provider");
  const tokens = await res.json();
  return tokens.access_token;
}
