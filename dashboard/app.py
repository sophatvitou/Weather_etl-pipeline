"""Weather Live — consumer-style Streamlit weather dashboard backed by PostgreSQL & Kafka."""
from datetime import datetime, timedelta, timezone

import pandas as pd
import streamlit as st

from db import fetch_recent_history
from kafka_feed import KafkaFeed
from ui import (
    build_app_header_html,
    build_chart_placeholder_html,
    build_db_error_card_html,
    build_details_grid_html,
    build_empty_state_html,
    build_footer_html,
    build_hero_html,
    build_humidity_figure,
    build_recent_readings_html,
    build_status_pill_html,
    build_temperature_figure,
    build_wind_figure,
    format_relative_update,
    inject_global_css,
)

st.set_page_config(
    page_title="Weather Live",
    page_icon="⛅",
    layout="wide",
    initial_sidebar_state="collapsed",
)

inject_global_css()

TIME_WINDOWS: dict[str, timedelta] = {
    "6h": timedelta(hours=6),
    "24h": timedelta(hours=24),
    "7d": timedelta(days=7),
}

PLOTLY_CONFIG = {"displayModeBar": False, "responsive": True}


@st.cache_resource
def get_kafka_feed() -> KafkaFeed:
    """Start the background Kafka consumer thread once per process."""
    feed = KafkaFeed(maxlen=500)
    feed.start()
    return feed


def merge_records(pg_rows: list[dict], kafka_rows: list[dict]) -> pd.DataFrame:
    """Merge PostgreSQL history and live Kafka messages, deduplicated on (city, fetched_at_utc)."""
    combined = list(pg_rows) + list(kafka_rows)
    if not combined:
        return pd.DataFrame()

    df = pd.DataFrame(combined)
    df["fetched_at_utc"] = pd.to_datetime(df["fetched_at_utc"], utc=True, errors="coerce")
    df["fetched_at"] = pd.to_datetime(df["fetched_at"], errors="coerce")
    if "ingested_at" in df.columns:
        df["ingested_at"] = pd.to_datetime(df["ingested_at"], utc=True, errors="coerce")

    df = df.dropna(subset=["city", "fetched_at_utc"])
    df = df.drop_duplicates(subset=["city", "fetched_at_utc"], keep="last")
    df = df.sort_values("fetched_at_utc", ascending=True).reset_index(drop=True)
    return df


# --- Initial PostgreSQL load (cached per user session; retried gently if empty or errored) ---
if "pg_rows" not in st.session_state:
    pg_rows_init, pg_err_init = fetch_recent_history(limit_per_city=200)
    st.session_state["pg_rows"] = pg_rows_init
    st.session_state["pg_err"] = pg_err_init

kafka_feed = get_kafka_feed()


@st.fragment(run_every="5s")
def render_weather_live() -> None:
    """Render header, single-row controls, hero card, SVG detail tiles, charts, and readings."""
    first_load = not st.session_state.get("_wl_fade_done", False)
    st.session_state["_wl_fade_done"] = True

    pg_rows = st.session_state.get("pg_rows", [])
    pg_err = st.session_state.get("pg_err")

    if not pg_rows or pg_err is not None:
        fresh_rows, fresh_err = fetch_recent_history(limit_per_city=200)
        st.session_state["pg_rows"] = fresh_rows
        st.session_state["pg_err"] = fresh_err
        pg_rows, pg_err = fresh_rows, fresh_err

    k_status = kafka_feed.status()
    kafka_rows = kafka_feed.snapshot()
    df = merge_records(pg_rows, kafka_rows)

    cities = sorted(df["city"].dropna().unique().tolist()) if not df.empty else []
    city_options = cities if cities else ["Waiting for cities..."]
    if st.session_state.get("wl_city_select") not in city_options:
        st.session_state["wl_city_select"] = city_options[0]

    preview_city = st.session_state["wl_city_select"] if cities else None
    if preview_city is not None:
        preview_latest = df[df["city"] == preview_city].sort_values("fetched_at_utc").iloc[-1]
        updated_text = format_relative_update(
            preview_latest.get("fetched_at_utc"),
            preview_latest.get("fetched_at"),
        )
    else:
        updated_text = "Waiting for updates"

    st.markdown(build_app_header_html(fade_in=first_load), unsafe_allow_html=True)

    # One tidy controls row: city selector (left), °C/°F toggle, 6h/24h/7d toggle, Live pill + Updated (right)
    col_city, col_unit, col_win, col_status = st.columns(
        [2.1, 0.95, 1.35, 2.4],
        gap="small",
        vertical_alignment="center",
    )
    with col_city:
        selected_city = st.selectbox(
            "Select city",
            options=city_options,
            disabled=not cities,
            label_visibility="collapsed",
            key="wl_city_select",
        )
    with col_unit:
        unit = st.radio(
            "Temperature unit",
            options=["°C", "°F"],
            horizontal=True,
            label_visibility="collapsed",
            key="wl_unit_toggle",
        )
    with col_win:
        window_choice = st.radio(
            "Time window",
            options=list(TIME_WINDOWS.keys()),
            index=1,
            horizontal=True,
            label_visibility="collapsed",
            key="wl_window_toggle",
        )
    with col_status:
        st.markdown(
            build_status_pill_html(
                kafka_connected=bool(k_status["connected"]),
                updated_text=updated_text,
            ),
            unsafe_allow_html=True,
        )

    # Error / Empty states
    if pg_err is not None:
        st.markdown(build_db_error_card_html(pg_err), unsafe_allow_html=True)

    if df.empty:
        if pg_err is None:
            st.markdown(build_empty_state_html(fade_in=first_load), unsafe_allow_html=True)
        st.markdown(build_footer_html(), unsafe_allow_html=True)
        return

    active_city = selected_city if selected_city in cities else cities[0]
    city_df = df[df["city"] == active_city].sort_values("fetched_at_utc", ascending=True)
    if city_df.empty:
        st.markdown(build_empty_state_html(fade_in=first_load), unsafe_allow_html=True)
        st.markdown(build_footer_html(), unsafe_allow_html=True)
        return

    latest = city_df.iloc[-1]
    cutoff = datetime.now(timezone.utc) - TIME_WINDOWS[window_choice]
    window_df = city_df[city_df["fetched_at_utc"] >= cutoff].copy()

    # Hero Card (with H / L from selected window when >= 2 readings)
    st.markdown(
        build_hero_html(latest, window_df=window_df, unit=unit, fade_in=first_load),
        unsafe_allow_html=True,
    )

    # Details Grid (inline SVG icons + Dew Point / Precipitation)
    st.markdown(
        build_details_grid_html(latest, unit=unit, city_df=window_df, fade_in=first_load),
        unsafe_allow_html=True,
    )

    # Weather Trends (tabs: Temperature | Humidity | Wind)
    st.markdown('<div class="wl-section-title">Weather Trends</div>', unsafe_allow_html=True)
    tab_temp, tab_hum, tab_wind = st.tabs(["Temperature", "Humidity", "Wind"])
    placeholder_html = build_chart_placeholder_html()

    with tab_temp:
        if len(window_df) < 3:
            st.markdown(placeholder_html, unsafe_allow_html=True)
        else:
            st.plotly_chart(
                build_temperature_figure(window_df, unit=unit),
                use_container_width=True,
                config=PLOTLY_CONFIG,
            )

    with tab_hum:
        if len(window_df) < 3:
            st.markdown(placeholder_html, unsafe_allow_html=True)
        else:
            st.plotly_chart(
                build_humidity_figure(window_df),
                use_container_width=True,
                config=PLOTLY_CONFIG,
            )

    with tab_wind:
        if len(window_df) < 3:
            st.markdown(placeholder_html, unsafe_allow_html=True)
        else:
            st.plotly_chart(
                build_wind_figure(window_df, unit=unit),
                use_container_width=True,
                config=PLOTLY_CONFIG,
            )

    # Recent Readings (last 10, newest first, card list)
    st.markdown(
        build_recent_readings_html(city_df, unit=unit, fade_in=first_load),
        unsafe_allow_html=True,
    )

    # Footer
    st.markdown(build_footer_html(), unsafe_allow_html=True)


render_weather_live()
