-- Runs once against the weather database (POSTGRES_DB) on first start of an empty volume.
-- Statements are idempotent so the file can also be re-applied manually:
--   docker compose exec -T postgres psql -U "$DB_USER" -d "$DB_NAME" < postgres/init/02-weather-schema.sql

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
    fetched_at        TIMESTAMP        NOT NULL,  -- WeatherAPI "last_updated" (city local time)
    fetched_at_utc    TIMESTAMPTZ      NOT NULL,  -- from "last_updated_epoch", unambiguous
    ingested_at       TIMESTAMPTZ      NOT NULL DEFAULT now(),
    CONSTRAINT weather_data_city_fetched_utc_key UNIQUE (city, fetched_at_utc)
);

CREATE INDEX IF NOT EXISTS weather_data_fetched_at_utc_idx ON weather_data (fetched_at_utc DESC);

-- Ledger of records already sent to Kafka, so re-runs never republish the same reading.
CREATE TABLE IF NOT EXISTS kafka_publish_log (
    city           VARCHAR(100) NOT NULL,
    fetched_at_utc TIMESTAMPTZ  NOT NULL,
    run_id         TEXT         NOT NULL,
    published_at   TIMESTAMPTZ  NOT NULL DEFAULT now(),
    PRIMARY KEY (city, fetched_at_utc)
);
