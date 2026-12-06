"""PostgreSQL helper for the Streamlit weather dashboard (read-only access)."""
from contextlib import closing
import logging
import os

import psycopg2
import psycopg2.extras

log = logging.getLogger("dashboard.db")

HISTORY_SQL = """
    SELECT city, country, temperature, feels_like, humidity, pressure,
           weather_condition, wind_speed, wind_direction, uv_index,
           fetched_at, fetched_at_utc, ingested_at
    FROM (
        SELECT city, country, temperature, feels_like, humidity, pressure,
               weather_condition, wind_speed, wind_direction, uv_index,
               fetched_at, fetched_at_utc, ingested_at,
               ROW_NUMBER() OVER (PARTITION BY city ORDER BY fetched_at_utc DESC) AS rn
        FROM weather_data
    ) ranked
    WHERE rn <= %s
    ORDER BY fetched_at_utc DESC
"""


def get_connection():
    """Open a read-only PostgreSQL connection using environment variables."""
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "postgres"),
        port=int(os.getenv("DB_PORT", "5432")),
        dbname=os.environ["DB_NAME"],
        user=os.environ["DASHBOARD_DB_USER"],
        password=os.environ["DASHBOARD_DB_PASS"],
        connect_timeout=3,
        options="-c timezone=UTC -c default_transaction_read_only=on",
        application_name="weather-dashboard",
    )


def fetch_recent_history(limit_per_city: int = 200) -> tuple[list[dict], str | None]:
    """Fetch the last `limit_per_city` rows per city from `weather_data`.

    Returns (rows, error_message). If Postgres is unreachable, returns ([], reason)
    so the UI can render a status badge without crashing.
    """
    try:
        with closing(get_connection()) as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(HISTORY_SQL, (limit_per_city,))
                rows = [dict(r) for r in cur.fetchall()]
        return rows, None
    except Exception as exc:
        log.warning("Postgres history query failed: %s", exc)
        return [], f"{type(exc).__name__}: unable to reach PostgreSQL"
