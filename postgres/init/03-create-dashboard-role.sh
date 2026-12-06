#!/usr/bin/env bash
# Runs once, on first start of an empty Postgres volume (docker-entrypoint-initdb.d).
# Creates a dedicated read-only role for the Streamlit dashboard with SELECT-only grants.
set -euo pipefail

: "${DASHBOARD_DB_USER:?DASHBOARD_DB_USER is required}"
: "${DASHBOARD_DB_PASS:?DASHBOARD_DB_PASS is required}"

psql -v ON_ERROR_STOP=1 \
     --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
     -v db_name="$POSTGRES_DB" -v ro_user="$DASHBOARD_DB_USER" -v ro_pass="$DASHBOARD_DB_PASS" <<'EOSQL'
CREATE ROLE :"ro_user" LOGIN PASSWORD :'ro_pass';
REVOKE ALL ON DATABASE :"db_name" FROM :"ro_user";
GRANT CONNECT ON DATABASE :"db_name" TO :"ro_user";
GRANT USAGE ON SCHEMA public TO :"ro_user";
GRANT SELECT ON TABLE weather_data TO :"ro_user";
EOSQL

echo "Created read-only dashboard role '${DASHBOARD_DB_USER}' on database '${POSTGRES_DB}'."
