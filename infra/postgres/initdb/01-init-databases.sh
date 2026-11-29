#!/bin/bash
# First-boot initialisation of the PRIMARY (local stand-in for Azure Database
# for PostgreSQL Flexible Server). Mirrors the Azure layout:
#   - one database + one least-privilege owner role per service (7)
#   - keycloak_db for the local identity provider
#   - a replication role + physical slot for the zone-redundant standby
# Passwords come from mounted secret files, never from environment variables.
set -euo pipefail

secret() { cat "/run/secrets/$1"; }

for svc in identity inventory sales master_data reporting procurement finance keycloak; do
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
       -v db_user="${svc}_user" -v db_pass="$(secret "pg_${svc}_password")" -v db_name="${svc}_db" <<-'EOSQL'
    CREATE USER :"db_user" WITH PASSWORD :'db_pass';
    CREATE DATABASE :"db_name" OWNER :"db_user";
    REVOKE ALL ON DATABASE :"db_name" FROM PUBLIC;
EOSQL
done

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
     -v rep_pass="$(secret pg_replicator_password)" <<-'EOSQL'
  CREATE ROLE replicator WITH REPLICATION LOGIN PASSWORD :'rep_pass';
  SELECT pg_create_physical_replication_slot('standby_1');
EOSQL
