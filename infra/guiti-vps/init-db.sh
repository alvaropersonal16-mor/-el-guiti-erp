#!/bin/sh
# Container initialization only, on an EMPTY PostgreSQL volume.
set -eu
ODOO_DB_PASSWORD="$(cat /run/secrets/odoo_db_password)"
export ODOO_DB_PASSWORD
psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --set=ON_ERROR_STOP=1 <<'SQL'
\getenv app_password ODOO_DB_PASSWORD
CREATE ROLE odoo LOGIN PASSWORD :'app_password' NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE DATABASE guiti_spike_f1 OWNER odoo;
REVOKE ALL ON DATABASE guiti_spike_f1 FROM PUBLIC;
SQL
unset ODOO_DB_PASSWORD
