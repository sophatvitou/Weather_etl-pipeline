#!/usr/bin/env bash
# Runs once, on first start of an empty Postgres volume (docker-entrypoint-initdb.d).
# Creates a dedicated role + database for Airflow metadata so it never shares the weather DB.
set -euo pipefail

: "${AIRFLOW_DB_NAME:?AIRFLOW_DB_NAME is required}"
: "${AIRFLOW_DB_USER:?AIRFLOW_DB_USER is required}"
: "${AIRFLOW_DB_PASS:?AIRFLOW_DB_PASS is required}"

# psql variables (:"ident" / :'literal') quote values safely instead of string-splicing SQL.
psql -v ON_ERROR_STOP=1 \
     --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
     -v af_db="$AIRFLOW_DB_NAME" -v af_user="$AIRFLOW_DB_USER" -v af_pass="$AIRFLOW_DB_PASS" <<'EOSQL'
CREATE ROLE :"af_user" LOGIN PASSWORD :'af_pass';
CREATE DATABASE :"af_db" OWNER :"af_user";
REVOKE ALL ON DATABASE :"af_db" FROM PUBLIC;
EOSQL

echo "Created Airflow metadata database '${AIRFLOW_DB_NAME}' owned by '${AIRFLOW_DB_USER}'."
