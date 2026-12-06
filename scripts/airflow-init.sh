#!/usr/bin/env bash
# One-shot Airflow bootstrap. Each step tolerates "already exists" on its own,
# while any other error stops the script with a non-zero exit (set -e).
set -euo pipefail

: "${AIRFLOW_ADMIN_USER:?AIRFLOW_ADMIN_USER is required}"
: "${AIRFLOW_ADMIN_PASSWORD:?AIRFLOW_ADMIN_PASSWORD is required}"
: "${AIRFLOW_ADMIN_EMAIL:?AIRFLOW_ADMIN_EMAIL is required}"

echo "[airflow-init] Migrating metadata database..."
airflow db migrate

# `airflow users create` exits 0 and prints "already exist" for an existing user, but we check
# explicitly so the intent is obvious and a real failure still propagates.
if airflow users list --output plain 2>/dev/null | awk 'NR>1 {print $2}' | grep -Fxq "$AIRFLOW_ADMIN_USER"; then
    echo "[airflow-init] Admin user '$AIRFLOW_ADMIN_USER' already exists - skipping."
else
    echo "[airflow-init] Creating admin user '$AIRFLOW_ADMIN_USER'..."
    airflow users create \
        --username "$AIRFLOW_ADMIN_USER" \
        --password "$AIRFLOW_ADMIN_PASSWORD" \
        --firstname Admin \
        --lastname User \
        --role Admin \
        --email "$AIRFLOW_ADMIN_EMAIL"
fi

# `connections add` exits non-zero if the connection exists, so check first.
if airflow connections get spark_default >/dev/null 2>&1; then
    echo "[airflow-init] Connection 'spark_default' already exists - skipping."
else
    echo "[airflow-init] Adding connection 'spark_default'..."
    airflow connections add spark_default \
        --conn-type spark \
        --conn-host local \
        --conn-extra '{"master": "local[*]"}'
fi

echo "[airflow-init] Done."
