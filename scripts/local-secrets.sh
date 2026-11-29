#!/usr/bin/env bash
# Generates every secret the local stack needs into ./secrets (gitignored).
# Local stand-in for Azure Key Vault: compose mounts these files read-only at
# /run/secrets/<NAME> and Spring reads them via `configtree:` - the same way an
# Azure Container Apps secret volume (Key Vault reference + Managed Identity)
# is consumed in production. Nothing secret is ever put in .env or in a
# container's environment variables.
#
# Idempotent: existing files are kept. Delete ./secrets (and wipe the volumes
# with `podman-compose down -v`) to rotate everything.
set -euo pipefail

cd "$(dirname "$0")/.."
DIR=secrets
mkdir -p "$DIR"
chmod 700 "$DIR"

rand() { openssl rand -base64 48 | tr -dc 'A-Za-z0-9' | head -c "${1:-32}"; }

put() { # put <name> <value>  - write once, no trailing newline, mode 600
  local f="$DIR/$1"
  if [[ ! -s "$f" ]]; then
    printf '%s' "$2" > "$f"
    echo "  created secrets/$1"
  fi
  chmod 600 "$f"
}

echo "Generating local secrets in ./$DIR"

# --- application -------------------------------------------------------------
put jwt_secret "$(rand 64)"                       # HS256 signing key (>= 256 bit)

# --- PostgreSQL (primary + standby) --------------------------------------------
put pg_admin_password "$(rand)"
put pg_replicator_password "$(rand)"
for svc in identity inventory sales master_data reporting procurement finance keycloak; do
  put "pg_${svc}_password" "$(rand)"
done
if [[ ! -s "$DIR/pg_tls_key" ]]; then
  openssl req -x509 -newkey rsa:2048 -nodes -days 825 -subj "/CN=postgres" \
    -keyout "$DIR/pg_tls_key" -out "$DIR/pg_tls_crt" 2>/dev/null
  chmod 600 "$DIR/pg_tls_key" "$DIR/pg_tls_crt"
  echo "  created secrets/pg_tls_crt + pg_tls_key (self-signed)"
fi

# --- Redis ----------------------------------------------------------------------
put redis_password "$(rand)"
if [[ ! -s "$DIR/redis_conf" ]]; then
  printf 'requirepass %s\nmaxmemory 64mb\nmaxmemory-policy allkeys-lru\n' "$(cat "$DIR/redis_password")" > "$DIR/redis_conf"
  chmod 600 "$DIR/redis_conf"
  echo "  created secrets/redis_conf"
fi

# --- Kafka SASL/PLAIN (Azure: Event Hubs SASL_SSL with the same client config keys) ---
put kafka_broker_password "$(rand)"
put kafka_erp_password "$(rand)"
if [[ ! -s "$DIR/kafka_server_jaas" ]]; then
  cat > "$DIR/kafka_server_jaas" <<EOF
KafkaServer {
  org.apache.kafka.common.security.plain.PlainLoginModule required
  username="broker"
  password="$(cat "$DIR/kafka_broker_password")"
  user_broker="$(cat "$DIR/kafka_broker_password")"
  user_erp="$(cat "$DIR/kafka_erp_password")";
};
EOF
  chmod 600 "$DIR/kafka_server_jaas"
  echo "  created secrets/kafka_server_jaas"
fi
put kafka_client_jaas "org.apache.kafka.common.security.plain.PlainLoginModule required username=\"erp\" password=\"$(cat "$DIR/kafka_erp_password")\";"

# --- Blob storage (Azurite). Azure: account URL + Managed Identity, no key at all ---
# Azurite's documented development account key (public, emulator-only).
put storage_connection_string "DefaultEndpointsProtocol=http;AccountName=devstoreaccount1;AccountKey=Eby8vdM02xNOcqFlqUwJPLlmEtlCDXJ1OUzFT50uSRZ6IFsuFq2UVErCz4I6tq/K1SZFPTOtr/KBHBeksoGMGw==;BlobEndpoint=http://azurite:10000/devstoreaccount1;"

# --- Identity provider (Keycloak = local stand-in for Microsoft Entra ID) -----------
put keycloak_admin_password "$(rand)"

# --- Observability UI -----------------------------------------------------------------
put grafana_admin_password "$(rand 24)"

echo "Done. Files are mode 600 in ./$DIR (gitignored)."
