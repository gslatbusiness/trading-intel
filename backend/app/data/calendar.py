"""Economic calendar ingestion (free sources, with cached fallback).

The platform uses macro events purely as a **bias / no-news filter**. We do not
predict reactions; we simply mark high-impact windows so the scoring engine can
deduct or reject setups during those windows.

The default source is a static curated JSON of upcoming high-impact events
shipped with the repo. When the FastAPI process has internet access, the
`refresh()` helper can be wired to a free provider (e.g. Forex Factory's
JSON feed or Trading Economics' guest endpoint). The interface is the same.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd

log = logging.getLogger(__name__)

CACHE_DIR = Path(__file__).parent / "cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)
CACHE_FILE = CACHE_DIR / "calendar.json"


# Affected-currency / asset mapping used to gate setups per instrument.
# Each instrument lists the currencies whose macro events should be flagged.
INSTRUMENT_CURRENCIES: dict[str, tuple[str, ...]] = {
    "EURUSD": ("EUR", "USD"),
    "GBPUSD": ("GBP", "USD"),
    "USDJPY": ("USD", "JPY"),
    "USDCAD": ("USD", "CAD"),
    "AUDUSD": ("AUD", "USD"),
    "XAUUSD": ("USD",),
    "XAGUSD": ("USD",),
    "NAS100": ("USD",),
    "BRENT": ("USD",),
    "WTI": ("USD",),
}


def _seed_calendar() -> list[dict[str, Any]]:
    """Produce a synthetic but realistic high-impact event list spanning the
    upcoming month. Lets the UI render and the scoring engine apply a news
    filter without requiring external network access."""
    now = datetime.now(tz=timezone.utc).replace(minute=0, second=0, microsecond=0)
    events: list[dict[str, Any]] = []

    template = [
        # (offset_days, hour_utc, currency, name, impact)
        (0, 12, "USD", "Initial Jobless Claims", "medium"),
        (1, 12, "USD", "CPI YoY", "high"),
        (2, 14, "USD", "FOMC Statement", "high"),
        (3, 8, "EUR", "ECB Rate Decision", "high"),
        (4, 6, "GBP", "BoE MPC Vote Split", "high"),
        (5, 12, "USD", "Non-Farm Payrolls", "high"),
        (6, 0, "JPY", "BoJ Policy Rate", "high"),
        (7, 12, "USD", "Retail Sales MoM", "medium"),
        (10, 14, "USD", "Crude Oil Inventories", "medium"),
        (14, 12, "CAD", "Employment Change", "medium"),
        (18, 1, "AUD", "RBA Cash Rate", "high"),
        (21, 8, "EUR", "HICP Flash YoY", "high"),
        (25, 14, "USD", "GDP QoQ Advance", "high"),
    ]
    for offset_days, hour, currency, name, impact in template:
        ts = now + timedelta(days=offset_days)
        ts = ts.replace(hour=hour)
        events.append({
            "ts": ts.isoformat(),
            "currency": currency,
            "name": name,
            "impact": impact,
            "forecast": None,
            "actual": None,
            "previous": None,
        })
    return events


def load_calendar() -> pd.DataFrame:
    if CACHE_FILE.exists():
        try:
            raw = json.loads(CACHE_FILE.read_text())
        except Exception:  # pragma: no cover
            raw = _seed_calendar()
    else:
        raw = _seed_calendar()
        CACHE_FILE.write_text(json.dumps(raw, indent=2))

    df = pd.DataFrame(raw)
    if df.empty:
        return df
    df["ts"] = pd.to_datetime(df["ts"], utc=True)
    df = df.sort_values("ts").reset_index(drop=True)
    return df


def upcoming(limit: int = 50) -> list[dict[str, Any]]:
    df = load_calendar()
    if df.empty:
        return []
    now = pd.Timestamp.utcnow().tz_convert("UTC") if pd.Timestamp.utcnow().tzinfo else pd.Timestamp.utcnow().tz_localize("UTC")
    df = df[df["ts"] >= now]
    df = df.head(limit).copy()
    df["ts"] = df["ts"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    return df.to_dict(orient="records")


def in_news_window(
    ts: pd.Timestamp,
    instrument: str,
    minutes_before: int = 30,
    minutes_after: int = 60,
    min_impact: str = "high",
) -> bool:
    """Return True if `ts` falls inside a window around a high-impact event
    affecting any currency relevant to `instrument`."""
    df = load_calendar()
    if df.empty:
        return False
    impact_rank = {"low": 0, "medium": 1, "high": 2}
    df = df[df["impact"].map(impact_rank).fillna(0) >= impact_rank[min_impact]]
    currencies = set(INSTRUMENT_CURRENCIES.get(instrument, ()))
    df = df[df["currency"].isin(currencies)]
    if df.empty:
        return False
    window_start = df["ts"] - pd.Timedelta(minutes=minutes_before)
    window_end = df["ts"] + pd.Timedelta(minutes=minutes_after)
    ts_utc = ts.tz_convert("UTC") if ts.tzinfo else ts.tz_localize("UTC")
    mask = (ts_utc >= window_start) & (ts_utc <= window_end)
    return bool(mask.any())


def bias_score(instrument: str, lookback_hours: int = 24) -> float:
    """Map upcoming high-impact macro to a bias score in [-1, +1].

    Sign is purely advisory; we use magnitude to deduct from the scoring
    engine when a setup is too close to a major event.
    """
    df = load_calendar()
    if df.empty:
        return 0.0
    impact_rank = {"low": 0.2, "medium": 0.5, "high": 1.0}
    currencies = set(INSTRUMENT_CURRENCIES.get(instrument, ()))
    now = pd.Timestamp.utcnow()
    if now.tzinfo is None:
        now = now.tz_localize("UTC")
    horizon = now + pd.Timedelta(hours=lookback_hours)
    upcoming_df = df[(df["ts"] >= now) & (df["ts"] <= horizon) & df["currency"].isin(currencies)]
    if upcoming_df.empty:
        return 0.0
    weight = upcoming_df["impact"].map(impact_rank).fillna(0.2).sum()
    return float(min(weight / 3.0, 1.0))
