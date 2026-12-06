"""Publish cleaned records to Kafka (topic `weather.cleaned`), once per (city, fetched_at)."""
import json
import logging
import os
from contextlib import closing
from datetime import datetime, timezone

from airflow.exceptions import AirflowFailException
from psycopg2.extras import execute_values

from weather_etl.db import get_connection
from weather_etl.storage import read_json
from weather_etl.transform import OUTPUT_COLUMNS

log = logging.getLogger(__name__)

# Claim records in the publish ledger. A record is skipped if it was already published
# (ledger conflict) or was inserted into weather_data by an *earlier* run. Rows inserted by
# this run's own load task (running in parallel) have ingested_at >= run start, so they
# are still published.
CLAIM_SQL = """
    INSERT INTO kafka_publish_log (city, fetched_at_utc, run_id)
    SELECT v.city, v.fetched_at_utc, v.run_id
    FROM (VALUES %s) AS v(city, fetched_at_utc, run_id, run_started_at)
    WHERE NOT EXISTS (
        SELECT 1 FROM weather_data w
        WHERE w.city = v.city
          AND w.fetched_at_utc = v.fetched_at_utc
          AND w.ingested_at < v.run_started_at
    )
    ON CONFLICT (city, fetched_at_utc) DO NOTHING
    RETURNING city, fetched_at_utc
"""
CLAIM_TEMPLATE = "(%s, %s::timestamptz, %s, %s::timestamptz)"


def _producer_config() -> dict:
    return {
        "bootstrap.servers": os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092"),
        "client.id": "airflow-weather-publisher",
        # Idempotent producer: broker de-duplicates internal retries; requires acks=all.
        "enable.idempotence": True,
        "acks": "all",
        "linger.ms": 10,
        # Give up (and fail the task) if a message can't be delivered within 30s.
        "message.timeout.ms": 30000,
    }


def publish_to_kafka(cleaned_path: str, run_id: str, run_started_at: str) -> int:
    """Publish new records from `cleaned_path`; returns the number of messages delivered."""
    from confluent_kafka import KafkaException, Producer  # lazy import: keeps DAG parsing fast

    topic = os.getenv("KAFKA_TOPIC", "weather.cleaned")
    rows = read_json(cleaned_path)
    if not rows:
        raise AirflowFailException(f"Cleaned dataset is empty: {cleaned_path}")

    with closing(get_connection()) as conn:
        # One transaction: if any delivery fails we roll back the claims so a retry republishes.
        with conn, conn.cursor() as cur:
            claimed = execute_values(
                cur, CLAIM_SQL,
                [(r["city"], r["fetched_at_utc"], run_id, run_started_at) for r in rows],
                template=CLAIM_TEMPLATE, fetch=True,
            )
            claimed_keys = {(city, ts) for city, ts in claimed}
            to_send = [
                r for r in rows
                if (r["city"], datetime.fromisoformat(r["fetched_at_utc"].replace("Z", "+00:00"))) in claimed_keys
            ]
            skipped = len(rows) - len(to_send)
            if not to_send:
                log.info("Nothing new to publish (%d record(s) already published or loaded earlier)", skipped)
                return 0

            errors: list[str] = []

            def on_delivery(err, msg):
                if err is not None:
                    errors.append(f"{msg.key()!r}: {err}")
                else:
                    log.info("Delivered %s to %s[%d]@%d", msg.key().decode(), msg.topic(),
                             msg.partition(), msg.offset())

            producer = Producer(_producer_config())
            ingested_at = datetime.now(timezone.utc).isoformat()
            try:
                for r in to_send:
                    value = {c: r[c] for c in OUTPUT_COLUMNS}
                    value["ingested_at"] = ingested_at
                    producer.produce(
                        topic,
                        key=r["city"].encode("utf-8"),  # key=city keeps each city's readings ordered
                        value=json.dumps(value).encode("utf-8"),
                        on_delivery=on_delivery,
                    )
                    producer.poll(0)
                remaining = producer.flush(30)
            except (KafkaException, BufferError) as exc:
                raise RuntimeError(f"Kafka produce failed: {exc}") from exc

            if remaining or errors:
                # Raising inside `with conn` rolls back the ledger claims.
                raise RuntimeError(
                    f"Kafka delivery failed: {len(errors)} error(s), {remaining} undelivered. "
                    + "; ".join(errors[:5])
                )

    log.info("Published %d record(s) to %s; skipped %d duplicate(s)", len(to_send), topic, skipped)
    return len(to_send)
