# Weather Data ETL & Streaming Pipeline

An end-to-end weather data pipeline orchestrated by Apache Airflow 2.9.2 that extracts current weather conditions from WeatherAPI, cleans and validates records with PySpark 3.5.0, and fans out in parallel to PostgreSQL 15 and Apache Kafka (KRaft mode), powering a live Streamlit dashboard.

## Architecture

```text
WeatherAPI (HTTPS)
       │
       ▼
┌──────────────────────┐
│   extract_weather    │  (/opt/airflow/data/<run_id>/raw_weather.json)
└──────────┬───────────┘
           │ XCom path
           ▼
┌──────────────────────┐
│  transform_weather   │  (PySpark 3.5.0 explicit schema & validation)
└────┬────────────┬────┘  (/opt/airflow/data/<run_id>/cleaned_weather.json)
     │            │
     ▼            ▼
┌──────────┐  ┌────────────────────┐
│ Postgres │  │  publish_to_kafka  │ ──► Kafka topic `weather.cleaned` (KRaft)
│ (load)   │  └────────────────────┘              │
└────┬─────┘                                      │
     │         ┌──────────────────────────────────┘
     ▼         ▼
┌──────────────────────────────┐
│ Streamlit Dashboard (:8501)  │  (initial history from Postgres + 5s live Kafka fragment)
└──────────────────────────────┘
```

## Tech Stack

- **Orchestration**: Apache Airflow 2.9.2 (`LocalExecutor`, Python 3.11)
- **Processing**: Apache Spark / PySpark 3.5.0
- **Streaming**: Apache Kafka 3.9.0 (KRaft single-broker, no ZooKeeper) + Kafka UI `v0.7.2`
- **Database**: PostgreSQL 15.10 (separate databases for Airflow metadata and weather data) + pgAdmin 4 `8.12`
- **Live Dashboard**: Streamlit 1.39.0 + Plotly 5.24.1 (`@st.fragment(run_every="5s")`)

## Prerequisites

- Docker & Docker Compose v2 (`docker compose`)
- 4 GB+ RAM allocated to Docker (for Spark, Kafka, and Airflow)
- A free API key from [WeatherAPI](https://www.weatherapi.com/)

## Quick Start

### 1. Configure Environment

Copy `.env.example` to `.env` and fill in your secret values (`WEATHER_API_KEY`, database passwords, Airflow and pgAdmin credentials):

```bash
cp .env.example .env
```

Generate the required keys for `.env`:

```bash
# Generate AIRFLOW__CORE__FERNET_KEY
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

# Generate AIRFLOW_SECRET_KEY
python -c "import secrets; print(secrets.token_hex(32))"
```

### 2. Build and Start All Services

```bash
docker compose up -d --build
```

The `weather_etl_pipeline` DAG is unpaused automatically on startup (`AIRFLOW__CORE__DAGS_ARE_PAUSED_AT_CREATION=false`) and runs on `WEATHER_SCHEDULE` (default `*/15 * * * *`).

> **Cadence Note:** The Streamlit dashboard refreshes its live view every **5 seconds** (`@st.fragment(run_every="5s")`), while WeatherAPI refreshes its underlying current weather observations roughly every **15 minutes**. New points therefore appear on the dashboard at that ~15-minute cadence (or immediately when a new city/observation is ingested).

### 3. Services & Ports

| Service | Host Address / URL | Purpose / Credentials |
|---|---|---|
| **Streamlit Dashboard** | http://localhost:8501 | Live metrics, Plotly charts, and recent readings table |
| **Airflow Webserver** | http://localhost:8080 | DAG orchestration (`AIRFLOW_ADMIN_USER` / `AIRFLOW_ADMIN_PASSWORD` from `.env`) |
| **Kafka UI** | http://localhost:8081 | Inspect broker, partitions, and `weather.cleaned` messages |
| **pgAdmin 4** | http://localhost:5050 | Database UI (`PGADMIN_DEFAULT_EMAIL` / `PGADMIN_DEFAULT_PASSWORD` from `.env`) |
| **Kafka Broker (External)** | `127.0.0.1:29092` | Host-accessible Kafka bootstrap listener (`kafka:9092` inside Docker network) |
| **PostgreSQL** | `127.0.0.1:${DB_HOST_PORT:-5432}` | Host-accessible Postgres port (`postgres:5432` inside Docker network) |

### 4. Trigger the DAG Manually

```bash
docker compose exec airflow-scheduler airflow dags trigger weather_etl_pipeline
```

Or open http://localhost:8080, select `weather_etl_pipeline`, and click **Trigger DAG**.

## Environment Variables

All configuration is read from `.env` (see [`.env.example`](.env.example)):

| Variable | Required | Default | Description |
|---|---|---|---|
| `DB_NAME` | Yes | `weather_db` | Weather database name |
| `DB_USER` | Yes | `weather` | Weather database user |
| `DB_PASS` | Yes | — | Weather database password |
| `DB_HOST_PORT` | No | `5432` | Host port bound to `127.0.0.1` for PostgreSQL (in-container port is always `5432`) |
| `AIRFLOW_DB_NAME` | Yes | `airflow` | Dedicated Airflow metadata database created by `postgres/init/01-create-airflow-db.sh` |
| `AIRFLOW_DB_USER` | Yes | `airflow` | Dedicated Airflow metadata database role |
| `AIRFLOW_DB_PASS` | Yes | — | Dedicated Airflow metadata database password |
| `AIRFLOW__CORE__FERNET_KEY` | Yes | — | Fernet key used to encrypt Airflow connections and variables |
| `AIRFLOW_SECRET_KEY` | Yes | — | Fixed Flask secret key for Airflow webserver sessions |
| `AIRFLOW_ADMIN_USER` | Yes | — | Initial Airflow admin username |
| `AIRFLOW_ADMIN_PASSWORD` | Yes | — | Initial Airflow admin password |
| `AIRFLOW_ADMIN_EMAIL` | Yes | — | Initial Airflow admin email |
| `PGADMIN_DEFAULT_EMAIL` | Yes | — | pgAdmin login email |
| `PGADMIN_DEFAULT_PASSWORD` | Yes | — | pgAdmin login password |
| `WEATHER_API_KEY` | Yes (at runtime) | — | WeatherAPI key (`extract_weather` fails immediately without retrying if unset or 401/403) |
| `WEATHER_LOCATION` | No | `Phnom Penh` | Comma-separated list of cities or coordinates to fetch |
| `WEATHER_SCHEDULE` | No | `*/15 * * * *` | Cron schedule for `weather_etl_pipeline` |
| `DATA_RETENTION_DAYS` | No | `7` | Retention in days for per-run folders under `/opt/airflow/data/<run_id>` |
| `SPARK_DRIVER_MEMORY` | No | `1g` | Spark driver memory (`local[*]` mode) |
| `SPARK_EXECUTOR_MEMORY` | No | `1g` | Spark executor memory |
| `KAFKA_TOPIC` | No | `weather.cleaned` | Kafka topic created by `kafka-init` and used by producer & dashboard |

## Pipeline & Database Schema

The schema is initialized automatically by [`postgres/init/02-weather-schema.sql`](postgres/init/02-weather-schema.sql):

```sql
CREATE TABLE IF NOT EXISTS weather_data (
    id                SERIAL PRIMARY KEY,
    city              VARCHAR(100)     NOT NULL,
    country           VARCHAR(100),
    temperature       DOUBLE PRECISION,
    feels_like        DOUBLE PRECISION,
    humidity          INT,
    pressure          DOUBLE PRECISION,
    weather_condition VARCHAR(100),
    wind_speed        DOUBLE PRECISION,
    wind_direction    VARCHAR(10),
    uv_index          DOUBLE PRECISION,
    fetched_at        TIMESTAMP        NOT NULL,
    fetched_at_utc    TIMESTAMPTZ      NOT NULL,
    ingested_at       TIMESTAMPTZ      NOT NULL DEFAULT now(),
    CONSTRAINT weather_data_city_fetched_utc_key UNIQUE (city, fetched_at_utc)
);
```

- **Idempotency**: `load_to_postgres` uses `INSERT ... ON CONFLICT (city, fetched_at_utc) DO NOTHING`, and `publish_to_kafka` records published `(city, fetched_at_utc)` pairs in `kafka_publish_log` so re-running the DAG with unchanged upstream observations neither duplicates database rows nor republishes duplicate Kafka messages.
- **Dashboard DB Access**: The Streamlit dashboard connects with `default_transaction_read_only=on`; creating a separate `SELECT`-only Postgres role is an optional future hardening step.

## Useful Commands

```bash
# Validate compose configuration
docker compose config --quiet

# Check container status and health
docker compose ps

# Follow scheduler or dashboard logs
docker compose logs -f airflow-scheduler
docker compose logs -f dashboard

# Query recent weather records in PostgreSQL
docker compose exec postgres psql -U weather -d weather_db \
  -c "SELECT city, temperature, humidity, fetched_at, fetched_at_utc, ingested_at FROM weather_data ORDER BY fetched_at_utc DESC LIMIT 10;"
```

## Troubleshooting

| Symptom | Cause & Resolution |
|---|---|
| `required variable ... is missing a value` on `docker compose` | Copy `.env.example` to `.env` and populate all `<REQUIRED-...>` variables. |
| `extract_weather` fails immediately without retrying | `WEATHER_API_KEY` is missing/empty or returned HTTP `401`/`403`. Set a valid key in `.env` and recreate Airflow services (`docker compose up -d airflow-scheduler airflow-webserver`). |
| `postgres` init scripts did not run after changing `.env` | Scripts in `/docker-entrypoint-initdb.d` only run when the `pgdata` volume is initialized for the first time. Run `docker compose down -v` if you want to recreate the database volume from scratch. |
| Dashboard shows `Kafka: Disconnected` warning | Check `docker compose ps kafka kafka-init` and `docker compose logs kafka`. The dashboard continues rendering historical data from PostgreSQL and automatically reconnects with exponential backoff when the broker is healthy. |
| Spark task runs out of memory | Lower `SPARK_DRIVER_MEMORY` / `SPARK_EXECUTOR_MEMORY` in `.env` (e.g., `512m`) or increase Docker Desktop's memory limit. |
