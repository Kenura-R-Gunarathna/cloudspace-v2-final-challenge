#!/bin/sh
# Entrypoint for the PostgreSQL primary: installs the TLS key pair with the
# ownership/permissions PostgreSQL requires, then hands over to the official
# image entrypoint with TLS-only access, replication and small-memory settings.
set -eu
. /opt/erp/common.sh
install_tls

exec docker-entrypoint.sh postgres $(server_args) \
  -c wal_level=replica \
  -c max_wal_senders=5 \
  -c max_replication_slots=5 \
  -c wal_keep_size=256MB
