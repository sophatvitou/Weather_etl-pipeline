"""Presentation helpers, CSS styling, inline SVG icons, and HTML/Plotly builders for Weather Live."""
from __future__ import annotations

from datetime import datetime, timezone
import html
import math
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

FONT_STACK = "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"

COMPASS_MAP: dict[str, tuple[str, str]] = {
    "N": ("↓", "From North"),
    "NNE": ("↙", "From North-Northeast"),
    "NE": ("↙", "From Northeast"),
    "ENE": ("↙", "From East-Northeast"),
    "E": ("←", "From East"),
    "ESE": ("↖", "From East-Southeast"),
    "SE": ("↖", "From Southeast"),
    "SSE": ("↖", "From South-Southeast"),
    "S": ("↑", "From South"),
    "SSW": ("↗", "From South-Southwest"),
    "SW": ("↗", "From Southwest"),
    "WSW": ("↗", "From West-Southwest"),
    "W": ("→", "From West"),
    "WNW": ("↘", "From West-Northwest"),
    "NW": ("↘", "From Northwest"),
    "NNW": ("↘", "From North-Northwest"),
}

# Consistent 24x24 stroke-based inline SVG icon set for detail tiles (no external images/fonts)
TILE_SVGS: dict[str, str] = {
    "humidity": (
        '<svg class="wl-tile-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" role="img" aria-label="Humidity">'
        '<path d="M12 2.69l5.66 5.66a8 8 0 1 1-11.31 0z"/></svg>'
    ),
    "wind": (
        '<svg class="wl-tile-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" role="img" aria-label="Wind">'
        '<path d="M17.7 7.7a2.5 2.5 0 1 1 1.8 4.3H2"/>'
        '<path d="M9.6 4.6A2 2 0 1 1 11 8H2"/>'
        '<path d="M12.6 19.4A2 2 0 1 0 14 16H2"/></svg>'
    ),
    "uv": (
        '<svg class="wl-tile-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" role="img" aria-label="UV Index">'
        '<circle cx="12" cy="12" r="4"/>'
        '<path d="M12 2v2"/><path d="M12 20v2"/>'
        '<path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/>'
        '<path d="M2 12h2"/><path d="M20 12h2"/>'
        '<path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/></svg>'
    ),
    "pressure": (
        '<svg class="wl-tile-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" role="img" aria-label="Atmospheric pressure">'
        '<path d="m12 14 4-4"/>'
        '<path d="M3.34 19a10 10 0 1 1 17.32 0"/></svg>'
    ),
    "precip": (
        '<svg class="wl-tile-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" role="img" aria-label="Precipitation">'
        '<path d="M4 14.899A7 7 0 1 1 15.71 8h1.79a4.5 4.5 0 0 1 2.5 8.242"/>'
        '<path d="M16 14v6"/><path d="M8 14v6"/><path d="M12 16v6"/></svg>'
    ),
    "dew_point": (
        '<svg class="wl-tile-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" role="img" aria-label="Dew point">'
        '<path d="M10 14.76V3.5a2.5 2.5 0 0 0-5 0v11.26a4.5 4.5 0 1 0 5 0z"/>'
        '<path d="M18 10l2.4 2.4a3.4 3.4 0 1 1-4.8 0z"/></svg>'
    ),
}

SMALL_DROPLET_SVG = (
    '<svg class="wl-inline-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M12 2.69l5.66 5.66a8 8 0 1 1-11.31 0z"/></svg>'
)

GLOBAL_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

:root {
  --wl-space-1: 8px;
  --wl-space-2: 16px;
  --wl-space-3: 24px;
  --wl-space-4: 32px;
  --wl-control-h: 38px;
  --wl-radius: 20px;
  --wl-radius-sm: 12px;
  --wl-font: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
  --wl-card-bg: var(--secondary-background-color, #f8fafc);
  --wl-page-bg: var(--background-color, #ffffff);
  --wl-text: var(--text-color, #0f172a);
  --wl-muted: #526071;
  --wl-muted: color-mix(in srgb, var(--text-color, #0f172a) 70%, var(--background-color, #ffffff));
  --wl-border: rgba(148, 163, 184, 0.24);
  --wl-shadow: 0 8px 24px rgba(15, 23, 42, 0.06), 0 1px 3px rgba(15, 23, 42, 0.04);
  --wl-hero-shadow: 0 16px 36px rgba(15, 23, 42, 0.18);
}

/* Hide Streamlit chrome */
[data-testid="stDeployButton"],
.stDeployButton,
[data-testid="stToolbar"],
#MainMenu,
footer,
[data-testid="stDecoration"],
[data-testid="collapsedControl"],
section[data-testid="stSidebar"] {
  display: none !important;
}

header[data-testid="stHeader"] {
  background: transparent !important;
  height: 0 !important;
  min-height: 0 !important;
  pointer-events: none !important;
}

.stApp {
  font-family: var(--wl-font);
  overflow-x: hidden;
}

.block-container {
  max-width: 1100px !important;
  margin: 0 auto !important;
  padding-top: 1.1rem !important;
  padding-bottom: 2.5rem !important;
  padding-left: 1.25rem !important;
  padding-right: 1.25rem !important;
  box-sizing: border-box;
}

@keyframes wlFadeIn {
  from { opacity: 0; transform: translateY(6px); }
  to { opacity: 1; transform: translateY(0); }
}

.wl-fade-once {
  animation: wlFadeIn 0.42s ease-out both;
}

/* Compact app brand above tidy control bar */
.wl-app-header {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 1.25rem;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: var(--wl-text);
  margin: 0 0 8px 0;
}

/* Unified 38px height & baseline across top-row controls */
div[data-testid="stHorizontalBlock"] {
  align-items: center !important;
}

div[data-testid="stSelectbox"],
div[data-testid="stRadio"] {
  margin-bottom: 0 !important;
}

div[data-testid="stSelectbox"] > div > div {
  min-height: var(--wl-control-h) !important;
  height: var(--wl-control-h) !important;
  border-radius: 12px !important;
  border-color: var(--wl-border) !important;
  display: flex !important;
  align-items: center !important;
  box-sizing: border-box !important;
}

div[data-testid="stRadio"] > div[role="radiogroup"] {
  display: inline-flex !important;
  align-items: center !important;
  flex-wrap: nowrap !important;
  gap: 3px !important;
  height: var(--wl-control-h) !important;
  min-height: var(--wl-control-h) !important;
  box-sizing: border-box !important;
  background: var(--wl-card-bg);
  border: 1px solid var(--wl-border);
  border-radius: 12px;
  padding: 3px 4px;
}

div[data-testid="stRadio"] > div[role="radiogroup"] > label {
  margin: 0 !important;
  height: 30px !important;
  padding: 0 11px !important;
  border-radius: 9px !important;
  display: inline-flex !important;
  align-items: center !important;
  justify-content: center !important;
  cursor: pointer;
  transition: background 0.15s ease;
}

div[data-testid="stRadio"] > div[role="radiogroup"] > label > div:first-child {
  display: none !important;
}

div[data-testid="stRadio"] > div[role="radiogroup"] > label p {
  font-size: 0.85rem !important;
  line-height: 1 !important;
  margin: 0 !important;
}

div[data-testid="stRadio"] > div[role="radiogroup"] > label:has(input:checked) {
  background: #2563eb !important;
}

div[data-testid="stRadio"] > div[role="radiogroup"] > label:has(input:checked) p {
  color: #ffffff !important;
  font-weight: 600 !important;
}

/* Status pill + Updated X min ago aligned on the right of the control row */
.wl-status-wrap {
  min-height: var(--wl-control-h);
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
  flex-wrap: wrap;
  box-sizing: border-box;
}

.wl-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 30px;
  padding: 0 12px;
  border-radius: 999px;
  font-size: 0.82rem;
  font-weight: 600;
  line-height: 1;
  white-space: nowrap;
  box-sizing: border-box;
}

.wl-pill-live {
  background: rgba(22, 163, 74, 0.14);
  color: #15803d;
  border: 1px solid rgba(22, 163, 74, 0.30);
}

@media (prefers-color-scheme: dark) {
  .wl-pill-live {
    background: rgba(34, 197, 94, 0.18);
    color: #4ade80;
    border: 1px solid rgba(74, 222, 128, 0.32);
  }
}

.wl-pill-offline {
  background: rgba(100, 116, 139, 0.15);
  color: var(--wl-muted);
  border: 1px solid rgba(100, 116, 139, 0.28);
}

.wl-updated-text {
  font-size: 0.83rem;
  color: var(--wl-muted);
  font-weight: 500;
  line-height: 1.2;
  white-space: nowrap;
}

/* Hero Card */
.wl-hero {
  border-radius: var(--wl-radius);
  padding: var(--wl-space-4);
  color: #ffffff !important;
  box-shadow: var(--wl-hero-shadow);
  margin-top: var(--wl-space-2);
  margin-bottom: var(--wl-space-3);
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--wl-space-3);
  position: relative;
  overflow: hidden;
  box-sizing: border-box;
}

.wl-hero-left {
  flex: 1 1 auto;
  min-width: 0;
}

.wl-hero-right {
  flex: 0 0 auto;
  text-align: right;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  justify-content: center;
  align-self: center;
}

.wl-hero-hl {
  font-size: 1.15rem;
  font-weight: 600;
  letter-spacing: -0.01em;
  color: #ffffff;
  padding: 8px 16px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.14);
  backdrop-filter: blur(6px);
  white-space: nowrap;
}

.wl-hero-location {
  font-size: 1.55rem;
  font-weight: 700;
  letter-spacing: -0.02em;
  line-height: 1.2;
  color: #ffffff;
  margin: 0 0 4px 0;
}

.wl-hero-datetime {
  font-size: 0.92rem;
  font-weight: 500;
  color: rgba(255, 255, 255, 0.90);
  margin: 0 0 var(--wl-space-2) 0;
}

.wl-hero-main-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 14px 18px;
  margin-bottom: 4px;
}

.wl-hero-temp-group {
  display: inline-flex;
  align-items: center;
  gap: 12px;
}

.wl-hero-icon {
  font-size: 3.9rem;
  line-height: 1;
  filter: drop-shadow(0 4px 10px rgba(0, 0, 0, 0.18));
}

.wl-hero-temp {
  font-size: 4.35rem;
  font-weight: 700;
  letter-spacing: -0.04em;
  line-height: 1;
  color: #ffffff;
}

.wl-hero-cond-stack {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  justify-content: center;
  text-align: left;
  gap: 3px;
  min-width: 0;
}

.wl-hero-condition {
  font-size: 1.3rem;
  font-weight: 600;
  color: #ffffff;
  line-height: 1.25;
  word-break: break-word;
}

.wl-hero-feels {
  font-size: 0.96rem;
  font-weight: 500;
  color: rgba(255, 255, 255, 0.92);
  line-height: 1.25;
}

.wl-hero-summary {
  margin-top: var(--wl-space-2);
  display: inline-block;
  padding: 6px 14px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.16);
  backdrop-filter: blur(6px);
  font-size: 0.9rem;
  font-weight: 500;
  color: #ffffff;
  max-width: 100%;
  box-sizing: border-box;
}

/* Section Headings */
.wl-section-title {
  font-size: 1.08rem;
  font-weight: 700;
  letter-spacing: -0.01em;
  color: var(--wl-text);
  margin: var(--wl-space-3) 0 var(--wl-space-2) 0;
}

/* Details Grid */
.wl-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(185px, 1fr));
  gap: var(--wl-space-2);
  margin-bottom: var(--wl-space-3);
}

.wl-tile {
  background: var(--wl-card-bg);
  border: 1px solid var(--wl-border);
  border-radius: var(--wl-radius);
  padding: 18px 20px;
  box-shadow: var(--wl-shadow);
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  min-width: 0;
  box-sizing: border-box;
}

.wl-tile-header {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 0.8rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--wl-muted);
  margin-bottom: 10px;
}

.wl-tile-svg {
  width: 17px;
  height: 17px;
  flex-shrink: 0;
  color: #2563eb;
}

@media (prefers-color-scheme: dark) {
  .wl-tile-svg {
    color: #60a5fa;
  }
}

.wl-inline-svg {
  width: 14px;
  height: 14px;
  vertical-align: -2px;
  margin-right: 3px;
  color: #0ea5e9;
}

.wl-tile-value {
  font-size: 1.75rem;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: var(--wl-text);
  line-height: 1.15;
  margin-bottom: 6px;
}

.wl-tile-sub {
  font-size: 0.86rem;
  font-weight: 500;
  color: var(--wl-muted);
  line-height: 1.35;
}

.wl-tile-tip {
  font-size: 0.79rem;
  font-weight: 400;
  color: var(--wl-muted);
  margin-top: 2px;
  line-height: 1.3;
}

.wl-wind-dir {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  cursor: help;
  border-bottom: 1px dotted var(--wl-border);
}

/* UV Scale Bar */
.wl-uv-track {
  position: relative;
  width: 100%;
  height: 6px;
  border-radius: 999px;
  background: linear-gradient(90deg, #22c55e 0%, #eab308 30%, #f97316 55%, #ef4444 80%, #a855f7 100%);
  margin: 8px 0 6px 0;
}

.wl-uv-dot {
  position: absolute;
  top: 50%;
  width: 12px;
  height: 12px;
  border-radius: 50%;
  background: #ffffff;
  border: 2px solid #0f172a;
  transform: translate(-50%, -50%);
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.3);
}

/* Cards: Trend Placeholder, Empty / Error states, Recent Readings */
.wl-card {
  background: var(--wl-card-bg);
  border: 1px solid var(--wl-border);
  border-radius: var(--wl-radius);
  padding: var(--wl-space-3);
  box-shadow: var(--wl-shadow);
  margin-bottom: var(--wl-space-3);
  box-sizing: border-box;
}

.wl-placeholder {
  text-align: center;
  padding: var(--wl-space-4) var(--wl-space-3);
}

.wl-placeholder-icon {
  font-size: 2.1rem;
  margin-bottom: var(--wl-space-1);
}

.wl-placeholder-title {
  font-size: 1.02rem;
  font-weight: 600;
  color: var(--wl-text);
  margin-bottom: 4px;
}

.wl-placeholder-sub {
  font-size: 0.9rem;
  color: var(--wl-muted);
  max-width: 520px;
  margin: 0 auto;
  line-height: 1.45;
}

.wl-error-card {
  border-left: 4px solid #dc2626;
}

/* Recent Readings List */
.wl-readings-list {
  display: flex;
  flex-direction: column;
}

.wl-reading-row {
  display: grid;
  grid-template-columns: minmax(110px, 1.2fr) minmax(130px, 1.8fr) auto auto;
  align-items: center;
  gap: var(--wl-space-2);
  padding: 12px 4px;
  border-bottom: 1px solid var(--wl-border);
  box-sizing: border-box;
}

.wl-reading-row:last-child {
  border-bottom: none;
  padding-bottom: 2px;
}

.wl-reading-row:first-child {
  padding-top: 2px;
}

.wl-reading-time {
  font-size: 0.9rem;
  font-weight: 600;
  color: var(--wl-text);
}

.wl-reading-date {
  font-size: 0.78rem;
  color: var(--wl-muted);
  font-weight: 400;
}

.wl-reading-cond {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 0.92rem;
  color: var(--wl-text);
  min-width: 0;
}

.wl-reading-cond-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.wl-reading-hum {
  font-size: 0.86rem;
  color: var(--wl-muted);
  font-weight: 500;
  white-space: nowrap;
}

.wl-reading-temp {
  font-size: 1.02rem;
  font-weight: 700;
  color: var(--wl-text);
  text-align: right;
  white-space: nowrap;
}

/* Tabs container styling */
div[data-testid="stTabs"] {
  background: var(--wl-card-bg);
  border: 1px solid var(--wl-border);
  border-radius: var(--wl-radius);
  padding: 12px 20px 16px 20px;
  box-shadow: var(--wl-shadow);
  margin-bottom: var(--wl-space-3);
  box-sizing: border-box;
}

div[data-testid="stTabs"] button[data-baseweb="tab"] {
  font-family: var(--wl-font) !important;
  font-weight: 600 !important;
}

/* Footer */
.wl-footer {
  text-align: center;
  font-size: 0.82rem;
  color: var(--wl-muted);
  padding: var(--wl-space-2) 0 var(--wl-space-1) 0;
}

/* Mobile responsiveness down to 390px */
@media (max-width: 768px) {
  .wl-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 12px;
  }

  .wl-status-wrap {
    justify-content: flex-start;
  }
}

@media (max-width: 640px) {
  .block-container {
    padding-left: 0.85rem !important;
    padding-right: 0.85rem !important;
    padding-top: 0.75rem !important;
  }

  .wl-status-wrap {
    min-height: auto;
    padding-top: 2px;
  }

  .wl-updated-text {
    white-space: normal;
  }

  .wl-hero {
    flex-direction: column;
    align-items: flex-start;
    padding: 20px 18px;
    gap: 12px;
  }

  .wl-hero-right {
    text-align: left;
    align-items: flex-start;
    align-self: flex-start;
  }

  .wl-hero-hl {
    font-size: 0.98rem;
    padding: 6px 12px;
  }

  .wl-hero-temp {
    font-size: 3.35rem;
  }

  .wl-hero-icon {
    font-size: 3.0rem;
  }

  .wl-hero-location {
    font-size: 1.32rem;
  }

  .wl-hero-condition {
    font-size: 1.15rem;
  }

  .wl-tile {
    padding: 14px 14px;
  }

  .wl-tile-value {
    font-size: 1.38rem;
  }

  div[data-testid="stTabs"] {
    padding: 10px 12px 14px 12px;
  }

  .wl-reading-row {
    grid-template-columns: 1fr auto;
    row-gap: 4px;
  }

  .wl-reading-cond {
    grid-column: 1 / 2;
    font-size: 0.85rem;
  }

  .wl-reading-hum {
    grid-column: 2 / 3;
    text-align: right;
  }
}
</style>
"""


def _esc(value: Any) -> str:
    """Escape dynamic text safely before inserting into HTML."""
    if value is None:
        return ""
    return html.escape(str(value), quote=True)


def inject_global_css() -> None:
    """Inject global stylesheet once per page load."""
    st.markdown(GLOBAL_CSS, unsafe_allow_html=True)


def is_daytime(local_dt: datetime | pd.Timestamp | None) -> bool:
    """Return True if local city time is between 06:00 and 18:00 (inclusive of 18:00:00)."""
    if local_dt is None or pd.isna(local_dt):
        return True
    hour = int(local_dt.hour)
    minute = int(local_dt.minute)
    if hour < 6:
        return False
    if hour > 18 or (hour == 18 and minute > 0):
        return False
    return True


def resolve_weather_theme(condition: str | None, is_day: bool = True) -> dict[str, str]:
    """Map weather condition text + day/night flag to hero gradient, icon, and category."""
    text = (condition or "").strip().lower()

    if any(k in text for k in ("thunder", "storm", "lightning")):
        category = "thunder"
        icon = "⛈️"
        label = "Thunderstorm"
        gradient = "linear-gradient(135deg, #1e1b4b 0%, #312e81 55%, #334155 100%)"
    elif any(k in text for k in ("rain", "drizzle", "shower", "sleet", "downpour")):
        category = "rain"
        icon = "🌦️" if (is_day and "shower" in text) else "🌧️"
        label = "Rain"
        gradient = (
            "linear-gradient(135deg, #1e293b 0%, #312e81 55%, #334155 100%)"
            if is_day
            else "linear-gradient(135deg, #0f172a 0%, #1e1b4b 60%, #312e81 100%)"
        )
    elif any(k in text for k in ("fog", "mist", "haze", "smoke")):
        category = "fog"
        icon = "🌫️"
        label = "Fog or mist"
        gradient = (
            "linear-gradient(135deg, #334155 0%, #475569 55%, #3b556e 100%)"
            if is_day
            else "linear-gradient(135deg, #131842 0%, #262a56 55%, #334155 100%)"
        )
    elif any(k in text for k in ("cloud", "overcast")):
        category = "cloudy"
        icon = "⛅" if (is_day and "partly" in text) else "☁️"
        label = "Partly cloudy" if "partly" in text else "Cloudy"
        gradient = (
            "linear-gradient(135deg, #355c7d 0%, #4a6fa5 52%, #52616b 100%)"
            if is_day
            else "linear-gradient(135deg, #0f1035 0%, #1e1b4b 52%, #3b1d5e 100%)"
        )
    elif any(k in text for k in ("clear", "sunny")):
        category = "clear"
        if is_day:
            icon = "☀️"
            label = "Sunny and clear"
            gradient = "linear-gradient(135deg, #0369a1 0%, #0284c7 45%, #c2410c 100%)"
        else:
            icon = "🌙"
            label = "Clear night"
            gradient = "linear-gradient(135deg, #0f1035 0%, #1e1b4b 50%, #3b1d5e 100%)"
    else:
        category = "neutral"
        if is_day:
            icon = "🌤️"
            label = "Current weather"
            gradient = "linear-gradient(135deg, #1d4ed8 0%, #0369a1 55%, #334155 100%)"
        else:
            icon = "🌙"
            label = "Night weather"
            gradient = "linear-gradient(135deg, #0f1035 0%, #1e1b4b 55%, #312e81 100%)"

    return {
        "category": category,
        "icon": icon,
        "aria_label": label,
        "gradient": gradient,
    }


def convert_temp(temp_c: float | None, unit: str) -> float | None:
    """Convert Celsius temperature to raw float in °C or °F."""
    if temp_c is None or pd.isna(temp_c):
        return None
    val = float(temp_c)
    return val * 9.0 / 5.0 + 32.0 if unit == "°F" else val


def round_temp(temp_c: float | None, unit: str) -> int | None:
    """Single unified rounding rule used everywhere across hero, H/L, tiles, and list."""
    converted = convert_temp(temp_c, unit)
    if converted is None:
        return None
    return int(round(converted))


def format_temp(temp_c: float | None, unit: str, show_unit: bool = False) -> str:
    """Format temperature using the single whole-degree rounding rule."""
    rounded = round_temp(temp_c, unit)
    if rounded is None:
        return "—"
    return f"{rounded}{unit}" if show_unit else f"{rounded}°"


def compute_dew_point_c(temp_c: float | None, humidity: float | int | None) -> float | None:
    """Compute dew point in °C using the Magnus formula."""
    if temp_c is None or humidity is None or pd.isna(temp_c) or pd.isna(humidity):
        return None
    t = float(temp_c)
    rh = max(1.0, min(100.0, float(humidity)))
    b, c = 17.625, 243.04
    gamma = math.log(rh / 100.0) + (b * t) / (c + t)
    return (c * gamma) / (b - gamma)


def dew_point_comfort(dew_c: float | None) -> str:
    """Human comfort description for dew point (evaluated in °C)."""
    if dew_c is None or pd.isna(dew_c):
        return "Unavailable"
    if dew_c < 10.0:
        return "Dry and crisp"
    if dew_c < 16.0:
        return "Comfortable"
    if dew_c < 20.0:
        return "Slightly humid"
    if dew_c < 24.0:
        return "Muggy"
    return "Very muggy"


def convert_wind(wind_kph: float | None, unit: str) -> tuple[float | None, str]:
    """Convert wind speed from km/h to km/h (for °C) or mph (for °F)."""
    if wind_kph is None or pd.isna(wind_kph):
        return None, ("mph" if unit == "°F" else "km/h")
    val = float(wind_kph)
    if unit == "°F":
        return val * 0.621371, "mph"
    return val, "km/h"


def humidity_comfort(humidity: float | int | None) -> str:
    """Return data-honest comfort label: <30 Dry, 30-60 Comfortable, 60-75 Humid, >75 Very humid."""
    if humidity is None or pd.isna(humidity):
        return "Unavailable"
    h = float(humidity)
    if h < 30:
        return "Dry"
    if h <= 60:
        return "Comfortable"
    if h <= 75:
        return "Humid"
    return "Very humid"


def wind_compass(direction: str | None) -> tuple[str, str, str]:
    """Return (arrow_symbol, short_code, full_tooltip_description) for a wind direction code."""
    code = (direction or "").strip().upper()
    if not code:
        return "•", "Calm", "Calm or variable wind"
    arrow, desc = COMPASS_MAP.get(code, ("➤", f"From {code}"))
    return arrow, code, desc


def uv_info(uv: float | None) -> tuple[str, str, float, str]:
    """Return (level_label, hex_color, scale_pct_0_to_100, protection_tip) for UV index."""
    if uv is None or pd.isna(uv):
        return "Unavailable", "#64748b", 0.0, ""
    val = max(0.0, float(uv))
    pct = min(val / 12.0, 1.0) * 100.0
    if val < 3:
        return "Low", "#16a34a", pct, "No protection needed"
    if val < 6:
        return "Moderate", "#ca8a04", pct, "Hat helps"
    if val < 8:
        return "High", "#ea580c", pct, "Sunscreen and shade"
    if val < 11:
        return "Very high", "#dc2626", pct, "Sunscreen and shade"
    return "Extreme", "#9333ea", pct, "Avoid midday sun"


def pressure_label(
    pressure_hpa: float | None,
    pressure_history: pd.Series | list[float] | None = None,
) -> str:
    """Return data-honest pressure label: Low (<1005), Normal (1005-1020), High (>1020).

    Appends rising/falling/steady ONLY if computed from at least 3 valid readings.
    """
    if pressure_hpa is None or pd.isna(pressure_hpa):
        return "Unavailable"
    p = float(pressure_hpa)
    if p < 1005:
        base = "Low"
    elif p <= 1020:
        base = "Normal"
    else:
        base = "High"

    if pressure_history is not None:
        s = pd.Series(pressure_history).dropna()
        if len(s) >= 3:
            delta = float(s.iloc[-1]) - float(s.iloc[-3])
            if delta >= 1.5:
                return f"{base} · rising"
            if delta <= -1.5:
                return f"{base} · falling"
            return f"{base} · steady"

    return base


def friendly_summary(row: pd.Series | dict[str, Any]) -> str:
    """Generate a data-honest one-line consumer weather summary."""
    cond = str(row.get("weather_condition") or "").lower()
    temp_c = row.get("temperature")
    hum = row.get("humidity")
    wind_kph = row.get("wind_speed")
    uv = row.get("uv_index")

    t = float(temp_c) if temp_c is not None and not pd.isna(temp_c) else 24.0
    h = float(hum) if hum is not None and not pd.isna(hum) else 50.0
    w = float(wind_kph) if wind_kph is not None and not pd.isna(wind_kph) else 0.0
    u = float(uv) if uv is not None and not pd.isna(uv) else 0.0

    is_uncertain_precip = any(k in cond for k in ("patchy", "possible", "nearby", "chance"))
    is_wet = any(k in cond for k in ("rain", "shower", "drizzle", "thunder", "storm"))

    if is_uncertain_precip and (is_wet or "patchy" in cond or "chance" in cond):
        return "Rain possible nearby, keep an umbrella handy."
    if is_wet:
        return "Wet weather outside, grab an umbrella."
    if any(k in cond for k in ("fog", "mist", "haze")):
        return "Reduced visibility from mist, take extra care on the road."
    if t >= 30 and h > 60:
        return "Hot and humid, stay hydrated."
    if t >= 32:
        return "Very warm out today, seek shade and drink plenty of water."
    if u >= 8 and t >= 25:
        return "Bright with high UV, sunscreen and sunglasses help."
    if t <= 14:
        return "Cool and crisp, a light jacket will keep you comfortable."
    if w >= 24:
        return "Mild and breezy."
    if h > 75:
        return "Warm and muggy outside."
    return "Comfortable conditions outdoors."


def format_relative_update(
    fetched_at_utc: datetime | pd.Timestamp | None,
    fetched_at_local: datetime | pd.Timestamp | None,
) -> str:
    """Format 'Updated X min ago' relative to current UTC time, with local city clock."""
    if fetched_at_utc is None or pd.isna(fetched_at_utc):
        return "Waiting for readings"

    now_utc = datetime.now(timezone.utc)
    ts_utc = fetched_at_utc.to_pydatetime() if hasattr(fetched_at_utc, "to_pydatetime") else fetched_at_utc
    if ts_utc.tzinfo is None:
        ts_utc = ts_utc.replace(tzinfo=timezone.utc)

    delta_sec = max(0.0, (now_utc - ts_utc).total_seconds())
    mins = int(round(delta_sec / 60.0))
    if mins <= 0:
        rel = "Updated just now"
    elif mins == 1:
        rel = "Updated 1 min ago"
    elif mins < 60:
        rel = f"Updated {mins} min ago"
    else:
        hours = mins // 60
        rel = f"Updated {hours}h {mins % 60}m ago"

    if fetched_at_local is not None and not pd.isna(fetched_at_local):
        local_str = fetched_at_local.strftime("%H:%M")
        return f"{rel} · {local_str}"
    return rel


def build_app_header_html(fade_in: bool = False) -> str:
    """Build compact app title above the single-row control bar."""
    fade_cls = " wl-fade-once" if fade_in else ""
    return f'<div class="wl-app-header{fade_cls}">Weather Live</div>'


def build_status_pill_html(kafka_connected: bool, updated_text: str) -> str:
    """Build right-aligned Live/Offline pill + Updated X min ago for the control bar."""
    if kafka_connected:
        pill_cls = "wl-pill wl-pill-live"
        pill_label = "● Live"
        pill_aria = "Kafka live stream connected"
    else:
        pill_cls = "wl-pill wl-pill-offline"
        pill_label = "● Offline"
        pill_aria = "Kafka live stream offline, showing database history"

    return (
        f'<div class="wl-status-wrap">'
        f'<span class="{pill_cls}" aria-label="{_esc(pill_aria)}">{_esc(pill_label)}</span>'
        f'<span class="wl-updated-text">{_esc(updated_text)}</span>'
        f'</div>'
    )


def build_hero_html(
    latest: pd.Series,
    window_df: pd.DataFrame | None,
    unit: str,
    fade_in: bool = False,
) -> str:
    """Build the Hero Card: left-aligned condition + feels-like beside/under temp; H/L on right."""
    city = str(latest.get("city") or "Unknown")
    country = str(latest.get("country") or "").strip()
    location_label = f"{city}, {country}" if country else city

    local_dt = latest.get("fetched_at")
    day_flag = is_daytime(local_dt)
    raw_cond = str(latest.get("weather_condition") or "Clear").strip()
    cond_display = raw_cond[:1].upper() + raw_cond[1:] if raw_cond else "Clear"

    theme = resolve_weather_theme(raw_cond, is_day=day_flag)
    temp_str = format_temp(latest.get("temperature"), unit)
    feels_str = f"Feels like {format_temp(latest.get('feels_like'), unit)}"

    if local_dt is not None and not pd.isna(local_dt):
        dt_str = local_dt.strftime("%A, %b %d · %I:%M %p").replace(" 0", " ")
    else:
        dt_str = "Local time unavailable"

    # Compute window H / L only when at least 2 valid readings exist in the selected window
    hl_html = ""
    if window_df is not None and "temperature" in window_df.columns:
        valid_temps = window_df["temperature"].dropna()
        if len(valid_temps) >= 2:
            hi_str = format_temp(float(valid_temps.max()), unit)
            lo_str = format_temp(float(valid_temps.min()), unit)
            hl_html = (
                f'<div class="wl-hero-right">'
                f'<div class="wl-hero-hl" aria-label="Window high and low">'
                f'H {_esc(hi_str)} · L {_esc(lo_str)}'
                f'</div>'
                f'</div>'
            )

    summary = friendly_summary(latest)
    fade_cls = " wl-fade-once" if fade_in else ""

    return (
        f'<section class="wl-hero{fade_cls}" style="background: {theme["gradient"]};">'
        f'<div class="wl-hero-left">'
        f'<h1 class="wl-hero-location">{_esc(location_label)}</h1>'
        f'<div class="wl-hero-datetime">{_esc(dt_str)}</div>'
        f'<div class="wl-hero-main-row">'
        f'<div class="wl-hero-temp-group">'
        f'<span class="wl-hero-icon" role="img" aria-label="{_esc(theme["aria_label"])}">{theme["icon"]}</span>'
        f'<span class="wl-hero-temp">{_esc(temp_str)}</span>'
        f'</div>'
        f'<div class="wl-hero-cond-stack">'
        f'<div class="wl-hero-condition">{_esc(cond_display)}</div>'
        f'<div class="wl-hero-feels">{_esc(feels_str)}</div>'
        f'</div>'
        f'</div>'
        f'<div class="wl-hero-summary">{_esc(summary)}</div>'
        f'</div>'
        f'{hl_html}'
        f'</section>'
    )


def build_details_grid_html(
    latest: pd.Series,
    unit: str,
    city_df: pd.DataFrame | None = None,
    fade_in: bool = False,
) -> str:
    """Build the Details Grid with consistent inline SVG icons (no emoji tile icons)."""
    tiles: list[str] = []

    # 1. Humidity
    hum = latest.get("humidity")
    hum_val = f"{int(round(float(hum)))}%" if hum is not None and not pd.isna(hum) else "—"
    hum_sub = humidity_comfort(hum)
    tiles.append(
        f'<div class="wl-tile">'
        f'<div><div class="wl-tile-header">{TILE_SVGS["humidity"]}<span>Humidity</span></div>'
        f'<div class="wl-tile-value">{_esc(hum_val)}</div></div>'
        f'<div class="wl-tile-sub">{_esc(hum_sub)}</div>'
        f'</div>'
    )

    # 2. Wind (short compass code + arrow, full description on tooltip)
    wind_val, wind_unit = convert_wind(latest.get("wind_speed"), unit)
    wind_str = f"{wind_val:.1f} {wind_unit}" if wind_val is not None else "—"
    arrow, short_dir, full_dir = wind_compass(latest.get("wind_direction"))
    tiles.append(
        f'<div class="wl-tile">'
        f'<div><div class="wl-tile-header">{TILE_SVGS["wind"]}<span>Wind</span></div>'
        f'<div class="wl-tile-value">{_esc(wind_str)}</div></div>'
        f'<div class="wl-tile-sub">'
        f'<span class="wl-wind-dir" title="{_esc(full_dir)}" aria-label="{_esc(full_dir)}">'
        f'<span aria-hidden="true">{_esc(arrow)}</span><span>{_esc(short_dir)}</span>'
        f'</span></div>'
        f'</div>'
    )

    # 3. UV Index (level + colored bar + short protection tip)
    uv_raw = latest.get("uv_index")
    uv_str = f"{float(uv_raw):.1f}" if uv_raw is not None and not pd.isna(uv_raw) else "—"
    uv_lvl, uv_color, uv_pct, uv_tip = uv_info(uv_raw)
    tip_html = f'<div class="wl-tile-tip">{_esc(uv_tip)}</div>' if uv_tip else ""
    tiles.append(
        f'<div class="wl-tile">'
        f'<div><div class="wl-tile-header">{TILE_SVGS["uv"]}<span>UV Index</span></div>'
        f'<div class="wl-tile-value">{_esc(uv_str)}</div>'
        f'<div class="wl-uv-track" role="meter" aria-label="UV scale position" aria-valuemin="0" aria-valuemax="12" '
        f'aria-valuenow="{_esc(uv_str)}">'
        f'<span class="wl-uv-dot" style="left: {uv_pct:.1f}%;"></span>'
        f'</div></div>'
        f'<div><div class="wl-tile-sub" style="color: {_esc(uv_color)}; font-weight: 600;">{_esc(uv_lvl)}</div>'
        f'{tip_html}</div>'
        f'</div>'
    )

    # 4. Pressure (skip cleanly if column missing or null; trend only if >= 3 readings)
    if "pressure" in latest.index and latest.get("pressure") is not None and not pd.isna(latest.get("pressure")):
        pres_val = float(latest.get("pressure"))
        pres_str = f"{pres_val:.0f} hPa"
        pres_hist = city_df["pressure"] if (city_df is not None and "pressure" in city_df.columns) else None
        pres_sub = pressure_label(pres_val, pressure_history=pres_hist)
        tiles.append(
            f'<div class="wl-tile">'
            f'<div><div class="wl-tile-header">{TILE_SVGS["pressure"]}<span>Pressure</span></div>'
            f'<div class="wl-tile-value">{_esc(pres_str)}</div></div>'
            f'<div class="wl-tile-sub">{_esc(pres_sub)}</div>'
            f'</div>'
        )

    # 5. Precipitation (mm) if present in data; otherwise Dew point via Magnus formula
    precip_col = next(
        (c for c in ("precip_mm", "precipitation", "precip") if c in latest.index and pd.notna(latest.get(c))),
        None,
    )
    if precip_col is not None:
        p_mm = float(latest.get(precip_col))
        p_str = f"{p_mm:.1f} mm"
        if p_mm <= 0.0:
            p_sub = "Dry"
        elif p_mm < 2.5:
            p_sub = "Light"
        elif p_mm < 7.6:
            p_sub = "Moderate"
        else:
            p_sub = "Heavy"
        tiles.append(
            f'<div class="wl-tile">'
            f'<div><div class="wl-tile-header">{TILE_SVGS["precip"]}<span>Precipitation</span></div>'
            f'<div class="wl-tile-value">{_esc(p_str)}</div></div>'
            f'<div class="wl-tile-sub">{_esc(p_sub)}</div>'
            f'</div>'
        )
    else:
        dew_c = compute_dew_point_c(latest.get("temperature"), latest.get("humidity"))
        dew_str = format_temp(dew_c, unit)
        dew_sub = dew_point_comfort(dew_c)
        tiles.append(
            f'<div class="wl-tile">'
            f'<div><div class="wl-tile-header">{TILE_SVGS["dew_point"]}<span>Dew Point</span></div>'
            f'<div class="wl-tile-value">{_esc(dew_str)}</div></div>'
            f'<div class="wl-tile-sub">{_esc(dew_sub)}</div>'
            f'</div>'
        )

    fade_cls = " wl-fade-once" if fade_in else ""
    return f'<section class="wl-grid{fade_cls}">{"".join(tiles)}</section>'


def build_chart_placeholder_html() -> str:
    """Friendly placeholder shown when fewer than 3 readings exist in the selected window."""
    return (
        '<div class="wl-placeholder">'
        '<div class="wl-placeholder-icon" role="img" aria-label="Collecting weather history">📈</div>'
        '<div class="wl-placeholder-title">Collecting data: the chart appears after a few updates.</div>'
        '<div class="wl-placeholder-sub">Weather data refreshes about every 15 minutes.</div>'
        '</div>'
    )


def build_empty_state_html(fade_in: bool = False) -> str:
    """Friendly hero-style empty state when neither Postgres nor Kafka has readings yet."""
    fade_cls = " wl-fade-once" if fade_in else ""
    return (
        f'<section class="wl-hero{fade_cls}" '
        f'style="background: linear-gradient(135deg, #1d4ed8 0%, #0369a1 55%, #334155 100%);">'
        f'<div class="wl-hero-left">'
        f'<div class="wl-hero-main-row">'
        f'<span class="wl-hero-icon" role="img" aria-label="Waiting for weather update">🌤️</span>'
        f'<div>'
        f'<h1 class="wl-hero-location">Waiting for the first weather update...</h1>'
        f'<div class="wl-hero-datetime" style="margin-bottom: 0;">'
        f'The pipeline fetches fresh conditions automatically every 15 minutes and streams them live.'
        f'</div>'
        f'</div>'
        f'</div>'
        f'</div>'
        f'</section>'
    )


def build_db_error_card_html(err_msg: str) -> str:
    """Clear, non-stack-trace error card when PostgreSQL is unreachable."""
    return (
        f'<div class="wl-card wl-error-card" role="alert">'
        f'<div class="wl-placeholder-title">'
        f'<span role="img" aria-label="Database warning">⚠️</span> '
        f'Weather history database is temporarily unavailable'
        f'</div>'
        f'<div class="wl-placeholder-sub" style="margin: 4px 0 0 0; text-align: left;">'
        f'Could not load historical readings ({_esc(err_msg)}). '
        f'Live updates from Kafka will still appear automatically when received.'
        f'</div>'
        f'</div>'
    )


def build_recent_readings_html(city_df: pd.DataFrame, unit: str, fade_in: bool = False) -> str:
    """Build a clean card list of the last 10 readings (newest first) using unified rounding."""
    recent = city_df.sort_values("fetched_at_utc", ascending=False).head(10)
    rows_html: list[str] = []

    for _, row in recent.iterrows():
        local_dt = row.get("fetched_at")
        day_flag = is_daytime(local_dt)
        cond_raw = str(row.get("weather_condition") or "Clear").strip()
        cond_disp = cond_raw[:1].upper() + cond_raw[1:] if cond_raw else "Clear"
        theme = resolve_weather_theme(cond_raw, is_day=day_flag)

        if local_dt is not None and not pd.isna(local_dt):
            time_str = local_dt.strftime("%I:%M %p").lstrip("0")
            date_str = local_dt.strftime("%b %d")
        else:
            utc_dt = row.get("fetched_at_utc")
            time_str = utc_dt.strftime("%H:%M UTC") if utc_dt is not None and not pd.isna(utc_dt) else "—"
            date_str = ""

        temp_str = format_temp(row.get("temperature"), unit, show_unit=True)
        hum = row.get("humidity")
        hum_txt = f"{int(round(float(hum)))}%" if hum is not None and not pd.isna(hum) else "—"

        rows_html.append(
            f'<div class="wl-reading-row">'
            f'<div><div class="wl-reading-time">{_esc(time_str)}</div>'
            f'<div class="wl-reading-date">{_esc(date_str)}</div></div>'
            f'<div class="wl-reading-cond">'
            f'<span role="img" aria-label="{_esc(theme["aria_label"])}">{theme["icon"]}</span>'
            f'<span class="wl-reading-cond-text">{_esc(cond_disp)}</span>'
            f'</div>'
            f'<div class="wl-reading-hum" aria-label="Humidity">{SMALL_DROPLET_SVG}{_esc(hum_txt)}</div>'
            f'<div class="wl-reading-temp">{_esc(temp_str)}</div>'
            f'</div>'
        )

    fade_cls = " wl-fade-once" if fade_in else ""
    return (
        f'<div class="wl-section-title">Recent Readings</div>'
        f'<div class="wl-card{fade_cls}">'
        f'<div class="wl-readings-list">{"".join(rows_html)}</div>'
        f'</div>'
    )


def build_footer_html() -> str:
    """Build muted footer."""
    return (
        '<div class="wl-footer">'
        'Data: WeatherAPI · refreshed about every 15 min · live via Kafka'
        '</div>'
    )


def _base_figure_layout(fig: go.Figure, y_suffix: str) -> go.Figure:
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONT_STACK, size=12),
        height=280,
        margin=dict(l=12, r=32, t=44, b=12),
        hovermode="x unified",
        hoverlabel=dict(
            bgcolor="rgba(15, 23, 42, 0.92)",
            font=dict(color="#ffffff", family=FONT_STACK, size=12),
            bordercolor="rgba(255,255,255,0.12)",
        ),
        showlegend=True,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.12,
            xanchor="left",
            x=0,
            title_text="",
        ),
        xaxis=dict(
            showgrid=False,
            zeroline=False,
            showline=False,
            tickfont=dict(size=11),
            automargin=True,
        ),
        yaxis=dict(
            showgrid=True,
            gridcolor="rgba(148, 163, 184, 0.16)",
            zeroline=False,
            showline=False,
            ticksuffix=y_suffix,
            tickfont=dict(size=11),
            automargin=True,
        ),
    )
    return fig


def build_temperature_figure(window_df: pd.DataFrame, unit: str) -> go.Figure:
    """Build smooth area/line chart for Temperature + dashed Feels-Like secondary line."""
    x_vals = window_df["fetched_at"].where(window_df["fetched_at"].notna(), window_df["fetched_at_utc"])
    temps = [convert_temp(v, unit) for v in window_df["temperature"]]
    feels = [convert_temp(v, unit) for v in window_df["feels_like"]]

    valid_vals = [v for v in (temps + feels) if v is not None and not math.isnan(v)]
    y_min = (min(valid_vals) - 2.0) if valid_vals else 0.0
    y_max = (max(valid_vals) + 2.0) if valid_vals else 40.0

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=x_vals,
            y=temps,
            name=f"Temperature ({unit})",
            mode="lines+markers",
            line=dict(color="#2563eb", width=3, shape="spline", smoothing=0.8),
            marker=dict(size=6, color="#2563eb", symbol="circle", line=dict(width=1.5, color="#ffffff")),
            fill="tozeroy",
            fillcolor="rgba(37, 99, 235, 0.12)",
            hovertemplate=f"%{{x|%b %d, %H:%M}}<br><b>%{{y:.0f}}{unit}</b><extra>Temp</extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=x_vals,
            y=feels,
            name=f"Feels like ({unit})",
            mode="lines+markers",
            line=dict(color="#f97316", width=2, dash="dash", shape="spline", smoothing=0.8),
            marker=dict(size=5, color="#f97316", symbol="circle"),
            hovertemplate=f"%{{x|%b %d, %H:%M}}<br><b>%{{y:.0f}}{unit}</b><extra>Feels like</extra>",
        )
    )
    _base_figure_layout(fig, y_suffix="°")
    fig.update_yaxes(range=[y_min, y_max])
    return fig


def build_humidity_figure(window_df: pd.DataFrame) -> go.Figure:
    """Build smooth area/line chart for Humidity (%)."""
    x_vals = window_df["fetched_at"].where(window_df["fetched_at"].notna(), window_df["fetched_at_utc"])
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=x_vals,
            y=window_df["humidity"],
            name="Humidity (%)",
            mode="lines+markers",
            line=dict(color="#0ea5e9", width=3, shape="spline", smoothing=0.8),
            marker=dict(size=6, color="#0ea5e9", symbol="circle", line=dict(width=1.5, color="#ffffff")),
            fill="tozeroy",
            fillcolor="rgba(14, 165, 233, 0.14)",
            hovertemplate="%{x|%b %d, %H:%M}<br><b>%{y:.0f}%</b><extra>Humidity</extra>",
        )
    )
    _base_figure_layout(fig, y_suffix="%")
    fig.update_yaxes(range=[0, 105])
    return fig


def build_wind_figure(window_df: pd.DataFrame, unit: str) -> go.Figure:
    """Build smooth area/line chart for Wind Speed (km/h or mph)."""
    x_vals = window_df["fetched_at"].where(window_df["fetched_at"].notna(), window_df["fetched_at_utc"])
    converted = [convert_wind(v, unit)[0] for v in window_df["wind_speed"]]
    w_unit = "mph" if unit == "°F" else "km/h"

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=x_vals,
            y=converted,
            name=f"Wind ({w_unit})",
            mode="lines+markers",
            line=dict(color="#6366f1", width=3, shape="spline", smoothing=0.8),
            marker=dict(size=6, color="#6366f1", symbol="circle", line=dict(width=1.5, color="#ffffff")),
            fill="tozeroy",
            fillcolor="rgba(99, 102, 241, 0.14)",
            hovertemplate=f"%{{x|%b %d, %H:%M}}<br><b>%{{y:.1f}} {w_unit}</b><extra>Wind</extra>",
        )
    )
    _base_figure_layout(fig, y_suffix=f" {w_unit}")
    return fig
