"""Load: insert cleaned records into PostgreSQL (idempotent)."""
import logging
from contextlib import closing

from airflow.exceptions import AirflowFailException
from psycopg2.extras import execute_values

from weather_etl.db import get_connection
from weather_etl.storage import read_json
from weather_etl.transform import OUTPUT_COLUMNS

log = logging.getLogger(__name__)

# The table itself is created by postgres/init/02-weather-schema.sql, not here.
# ON CONFLICT makes re-runs with the same source data a no-op instead of a duplicate.
INSERT_SQL = f"""
    INSERT INTO weather_data ({", ".join(OUTPUT_COLUMNS)})
    VALUES %s
    ON CONFLICT (city, fetched_at_utc) DO NOTHING
    RETURNING id
"""


def load_to_db(cleaned_path: str) -> int:
    """Insert rows from `cleaned_path`; returns the number of newly inserted rows."""
    rows = read_json(cleaned_path)
    if not rows:
        # An empty dataset means something upstream is wrong; don't report success.
        raise AirflowFailException(f"Cleaned dataset is empty: {cleaned_path}")

    values = [tuple(row[c] for c in OUTPUT_COLUMNS) for row in rows]

    # closing() guarantees the connection is closed; `with conn` commits or rolls back.
    with closing(get_connection()) as conn:
        with conn, conn.cursor() as cur:
            inserted = execute_values(cur, INSERT_SQL, values, fetch=True)

    log.info("Inserted %d new row(s) into weather_data; %d already existed",
             len(inserted), len(rows) - len(inserted))
    return len(inserted)
