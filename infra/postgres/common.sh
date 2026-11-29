# Shared helpers for primary.sh / standby.sh (sourced, POSIX sh).
TLS_DIR=/var/lib/postgresql/tls

install_tls() {
  mkdir -p "$TLS_DIR"
  cp /run/secrets/pg_tls_crt "$TLS_DIR/server.crt"
  cp /run/secrets/pg_tls_key "$TLS_DIR/server.key"
  chown -R postgres:postgres "$TLS_DIR"
  chmod 600 "$TLS_DIR/server.key"
}

# Settings shared by primary and standby (a standby must allow at least as
# many connections as its primary).
server_args() {
  echo "-c ssl=on" \
       "-c ssl_cert_file=$TLS_DIR/server.crt" \
       "-c ssl_key_file=$TLS_DIR/server.key" \
       "-c ssl_min_protocol_version=TLSv1.2" \
       "-c hba_file=/opt/erp/pg_hba.conf" \
       "-c password_encryption=scram-sha-256" \
       "-c max_connections=120" \
       "-c shared_buffers=64MB" \
       "-c hot_standby=on"
}
