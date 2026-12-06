"""Per-run handoff storage on the shared data volume (/opt/airflow/data/<run_id>/)."""
import json
import logging
import os
import re
import shutil
import time
from pathlib import Path

log = logging.getLogger(__name__)

DATA_DIR = Path(os.getenv("WEATHER_DATA_DIR", "/opt/airflow/data"))
RAW_FILENAME = "raw_weather.json"
CLEANED_FILENAME = "cleaned_weather.json"


def run_dir(run_id: str) -> Path:
    """Return (and create) the folder for one DAG run.

    run_ids look like "manual__2024-01-01T00:00:00+00:00"; characters such as ':' and '+'
    are replaced so the folder name is portable and can't escape DATA_DIR.
    """
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", run_id)
    path = DATA_DIR / safe
    path.mkdir(parents=True, exist_ok=True)
    return path


def write_json(path: str | Path, rows: list) -> None:
    # Write to a temp file then rename, so a crashed task never leaves a half-written file.
    path = Path(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def read_json(path: str | Path) -> list:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def prune_old_runs(keep_days: int | None = None, exclude: Path | None = None) -> int:
    """Delete run folders older than DATA_RETENTION_DAYS. Returns the number removed."""
    if keep_days is None:
        keep_days = int(os.getenv("DATA_RETENTION_DAYS", "7"))
    if not DATA_DIR.exists():
        return 0
    cutoff = time.time() - keep_days * 86400
    removed = 0
    for child in DATA_DIR.iterdir():
        if not child.is_dir() or (exclude is not None and child.resolve() == exclude.resolve()):
            continue
        if child.stat().st_mtime < cutoff:
            shutil.rmtree(child, ignore_errors=True)
            removed += 1
    if removed:
        log.info("Pruned %d run folder(s) older than %d day(s)", removed, keep_days)
    return removed
