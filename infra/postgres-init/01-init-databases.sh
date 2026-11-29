#!/bin/bash
# Local docker-compose only: creates one database + one least-privilege owner
# role per service, using the per-service credentials passed in from .env
# (see docker-compose.yml). In Azure the same layout is provisioned on
# PostgreSQL Flexible Server and the passwords live in Key Vault.
set -euo pipefail

for svc in identity inventory sales master_data reporting procurement finance; do
  upper=$(echo "$svc" | tr '[:lower:]' '[:upper:]')
  user_var="${upper}_DB_USER"
  pass_var="${upper}_DB_PASSWORD"
  db_user="${!user_var:-${svc}_user}"
  db_pass="${!pass_var:?${pass_var} must be set}"

  # psql variables (:"name" / :'value') quote identifiers and literals safely.
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
       -v db_user="$db_user" -v db_pass="$db_pass" -v db_name="${svc}_db" <<-'EOSQL'
    CREATE USER :"db_user" WITH PASSWORD :'db_pass';
    CREATE DATABASE :"db_name" OWNER :"db_user";
    REVOKE ALL ON DATABASE :"db_name" FROM PUBLIC;
EOSQL
done
