"""Extract: fetch current conditions for each configured location from WeatherAPI."""
import logging
import os

import requests
from airflow.exceptions import AirflowException, AirflowFailException

from weather_etl.storage import RAW_FILENAME, prune_old_runs, run_dir, write_json

log = logging.getLogger(__name__)

API_URL = "https://api.weatherapi.com/v1/current.json"


def _redact(text: str, secret: str) -> str:
    # requests embeds the full URL (including ?key=...) in its exception messages.
    return text.replace(secret, "***") if secret else text


def _api_error(resp: requests.Response) -> str:
    """Extract WeatherAPI's error message ({"error": {"code", "message"}}) if present."""
    try:
        err = resp.json().get("error", {})
        return f"code {err.get('code')}: {err.get('message')}"
    except ValueError:
        return resp.reason or "unknown error"


def _to_record(data: dict) -> dict:
    loc, cur = data["location"], data["current"]
    return {
        "city": loc["name"],
        "country": loc["country"],
        "temperature": cur["temp_c"],
        "feels_like": cur["feelslike_c"],
        "humidity": cur["humidity"],
        "pressure": cur["pressure_mb"],
        "weather_condition": cur["condition"]["text"],
        "wind_speed": cur["wind_kph"],
        "wind_direction": cur["wind_dir"],
        "uv_index": cur["uv"],
        "fetched_at": cur["last_updated"],              # local time, e.g. "2024-01-01 12:45"
        "fetched_at_epoch": cur["last_updated_epoch"],  # unix seconds (UTC)
    }


def extract_weather_data(**context) -> str:
    """Fetch every location, write raw JSON to the run folder and return its path (XCom)."""
    try:
        api_key = os.environ["WEATHER_API_KEY"].strip()
    except KeyError:
        raise AirflowFailException("WEATHER_API_KEY environment variable is not set") from None
    if not api_key:
        raise AirflowFailException("WEATHER_API_KEY environment variable is empty")

    locations = [x.strip() for x in os.getenv("WEATHER_LOCATION", "Phnom Penh").split(",") if x.strip()]
    out_dir = run_dir(context["run_id"])
    prune_old_runs(exclude=out_dir)

    results, failures = [], []
    with requests.Session() as session:
        for location in locations:
            try:
                resp = session.get(
                    API_URL,
                    params={"key": api_key, "q": location, "aqi": "no"},
                    timeout=(5, 15),
                )
            except requests.RequestException as exc:
                failures.append(f"{location}: {_redact(str(exc), api_key)}")
                continue

            # Auth problems won't fix themselves: AirflowFailException skips remaining retries.
            if resp.status_code in (401, 403):
                raise AirflowFailException(
                    f"WeatherAPI rejected the API key (HTTP {resp.status_code}, {_api_error(resp)}). "
                    "Check WEATHER_API_KEY; not retrying."
                )
            if resp.status_code != 200:
                failures.append(f"{location}: HTTP {resp.status_code} ({_api_error(resp)})")
                continue

            try:
                record = _to_record(resp.json())
            except (ValueError, KeyError, TypeError) as exc:
                failures.append(f"{location}: unexpected response shape ({exc!r})")
                continue

            log.info("OK %s: %.1f C (last_updated %s)", record["city"], record["temperature"], record["fetched_at"])
            results.append(record)

    log.info("Fetched %d of %d location(s)", len(results), len(locations))
    if failures:
        # Fail loudly instead of silently loading a partial dataset; Airflow retries transient errors.
        raise AirflowException(
            f"{len(failures)} of {len(locations)} location(s) failed: " + "; ".join(failures)
        )

    out_path = out_dir / RAW_FILENAME
    write_json(out_path, results)
    log.info("Saved raw data to %s", out_path)
    return str(out_path)
