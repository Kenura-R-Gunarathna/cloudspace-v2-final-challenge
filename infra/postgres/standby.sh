#!/bin/sh
# Entrypoint for the PostgreSQL STANDBY - local stand-in for the zone-redundant
# HA standby of Azure Database for PostgreSQL Flexible Server.
# First boot: clones the primary with pg_basebackup over TLS, using the
# replication slot created by the primary's init script. Afterwards it streams
# WAL continuously as a read-only hot standby (promote with
# `pg_ctl promote` to simulate a failover).
set -eu
. /opt/erp/common.sh
install_tls

PGDATA=${PGDATA:-/var/lib/postgresql/data}

# Replication password via ~/.pgpass so it never appears in primary_conninfo.
PGPASS_FILE=/var/lib/postgresql/.pgpass
printf 'postgres:5432:replication:replicator:%s\n' "$(cat /run/secrets/pg_replicator_password)" > "$PGPASS_FILE"
chown postgres:postgres "$PGPASS_FILE"
chmod 600 "$PGPASS_FILE"

if [ ! -s "$PGDATA/PG_VERSION" ]; then
  echo "standby: waiting for primary..."
  until pg_isready -q -h postgres -p 5432; do sleep 2; done
  mkdir -p "$PGDATA"
  chown postgres:postgres "$PGDATA"
  chmod 700 "$PGDATA"
  # Retries cover the primary's first boot, where init scripts (which create
  # the replicator role and slot) may still be running.
  until su-exec postgres pg_basebackup \
          -d "host=postgres port=5432 user=replicator sslmode=require application_name=standby_1" \
          -D "$PGDATA" -X stream -R -S standby_1 --checkpoint=fast; do
    echo "standby: base backup not possible yet, retrying in 3s"
    rm -rf "${PGDATA:?}"/*
    sleep 3
  done
  echo "standby: base backup complete"
fi

exec su-exec postgres postgres $(server_args)
