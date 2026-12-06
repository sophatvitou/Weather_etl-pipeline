"""PostgreSQL connection helper for the weather database."""
import os

import psycopg2


def get_connection():
    """Open a connection to the weather DB. Callers must close it (use contextlib.closing)."""
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "postgres"),
        port=int(os.getenv("DB_PORT", "5432")),
        dbname=os.environ["DB_NAME"],
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASS"],
        connect_timeout=10,
    )
