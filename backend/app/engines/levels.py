"""Objective market-level engine.

Only **structural** levels are produced:

* Previous Day High / Low (PDH / PDL)
* Session High / Low (London / NY / Tokyo)
* VWAP (rolling, anchored daily)
* Weekly High / Low
* Opening Range (first 60 minutes of NY session)

No subjective S/R, no "psychological" round numbers, no trendline drawing.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from app.config import SESSION_WINDOWS_UTC


@dataclass(frozen=True)
class LevelSet:
    pdh: float | None
    pdl: float | None
    wh: float | None
    wl: float | None
    london_high: float | None
    london_low: float | None
    ny_high: float | None
    ny_low: float | None
    tokyo_high: float | None
    tokyo_low: float | None
    vwap: float | None
    or_high: float | None
    or_low: float | None

    def all_levels(self) -> list[tuple[str, float]]:
        items: list[tuple[str, float]] = []
        for name, value in self.__dict__.items():
            if value is not None and not (isinstance(value, float) and np.isnan(value)):
                items.append((name, float(value)))
        return items


def daily_vwap(df: pd.DataFrame) -> pd.Series:
    """Anchored daily VWAP. Resets at 00:00 UTC."""
    if df.empty:
        return pd.Series(dtype=float, index=df.index, name="vwap")
    typical = (df["high"] + df["low"] + df["close"]) / 3.0
    tpv = typical * df["volume"]
    # group by day
    day = df.index.tz_convert("UTC").normalize() if df.index.tz is not None else df.index.normalize()
    cum_tpv = tpv.groupby(day).cumsum()
    cum_vol = df["volume"].groupby(day).cumsum().replace(0, np.nan)
    vwap = cum_tpv / cum_vol
    vwap.name = "vwap"
    return vwap


def previous_day_levels(df: pd.DataFrame) -> pd.DataFrame:
    """For each row, the previous day's H/L and the current week's running H/L."""
    if df.empty:
        return pd.DataFrame(index=df.index, columns=["pdh", "pdl", "wh", "wl"])
    idx_utc = df.index.tz_convert("UTC") if df.index.tz is not None else df.index.tz_localize("UTC")
    day = idx_utc.normalize()
    daily = df.groupby(day).agg(d_high=("high", "max"), d_low=("low", "min"))
    # Shift to get *previous* day H/L per day
    daily["pdh"] = daily["d_high"].shift(1)
    daily["pdl"] = daily["d_low"].shift(1)

    pdh = daily["pdh"].reindex(day).values
    pdl = daily["pdl"].reindex(day).values

    # Weekly H/L: ISO week running max/min up to the bar's day inclusive.
    iso_year = pd.Series(idx_utc.isocalendar().year.values, index=df.index)
    iso_week = pd.Series(idx_utc.isocalendar().week.values, index=df.index)
    week_key = iso_year.astype(str) + "-" + iso_week.astype(str)
    wh = df["high"].groupby(week_key).cummax().values
    wl = df["low"].groupby(week_key).cummin().values

    out = pd.DataFrame(
        {"pdh": pdh, "pdl": pdl, "wh": wh, "wl": wl},
        index=df.index,
    )
    return out


def session_running_levels(df: pd.DataFrame) -> pd.DataFrame:
    """Running session H/L for each of (london, newyork, tokyo) — value resets
    when the session opens and persists through the bar that holds the latest
    extreme until the session closes."""
    if df.empty:
        cols = ["london_high", "london_low", "ny_high", "ny_low", "tokyo_high", "tokyo_low"]
        return pd.DataFrame(columns=cols, index=df.index)

    idx_utc = df.index.tz_convert("UTC") if df.index.tz is not None else df.index.tz_localize("UTC")
    hours = idx_utc.hour
    day = idx_utc.normalize()

    out: dict[str, list[float]] = {}
    for sess_name, (start_h, end_h) in SESSION_WINDOWS_UTC.items():
        in_session = (hours >= start_h) & (hours < end_h)
        # Session key: same day for sessions that don't wrap midnight
        session_key = (day.astype("int64") // 10**9).astype(str) + f"_{sess_name}"
        session_key = pd.Series(session_key, index=df.index)
        session_key = session_key.where(in_session)

        high = df["high"].where(in_session)
        low = df["low"].where(in_session)
        running_high = high.groupby(session_key).cummax()
        running_low = low.groupby(session_key).cummin()

        prefix = "ny" if sess_name == "newyork" else sess_name
        out[f"{prefix}_high"] = running_high.values
        out[f"{prefix}_low"] = running_low.values

    return pd.DataFrame(out, index=df.index)


def opening_range(df: pd.DataFrame, minutes: int = 60) -> pd.DataFrame:
    """Opening range = first N minutes of the NY session each day."""
    if df.empty:
        return pd.DataFrame(columns=["or_high", "or_low"], index=df.index)
    idx_utc = df.index.tz_convert("UTC") if df.index.tz is not None else df.index.tz_localize("UTC")
    ny_start = SESSION_WINDOWS_UTC["newyork"][0]
    in_or = (idx_utc.hour == ny_start) & (idx_utc.minute < minutes)
    day = idx_utc.normalize()
    high = df["high"].where(in_or)
    low = df["low"].where(in_or)
    or_high = high.groupby(day).transform("max")
    or_low = low.groupby(day).transform("min")
    # Forward-fill so subsequent bars in the same day still see the OR
    or_high = or_high.groupby(day).ffill()
    or_low = or_low.groupby(day).ffill()
    return pd.DataFrame({"or_high": or_high.values, "or_low": or_low.values}, index=df.index)


def compute_all(df: pd.DataFrame) -> pd.DataFrame:
    """Return df enriched with all level columns."""
    if df.empty:
        return df.copy()
    pdl = previous_day_levels(df)
    sess = session_running_levels(df)
    vw = daily_vwap(df).to_frame()
    or_df = opening_range(df)
    out = df.copy()
    for piece in (pdl, sess, vw, or_df):
        for col in piece.columns:
            out[col] = piece[col]
    return out


def latest_levels(df_with_levels: pd.DataFrame) -> LevelSet:
    """Snapshot of the final-row level set, for the UI."""
    if df_with_levels.empty:
        return LevelSet(*([None] * 13))
    row = df_with_levels.iloc[-1]

    def g(name: str) -> float | None:
        if name not in row:
            return None
        v = row[name]
        return None if pd.isna(v) else float(v)

    return LevelSet(
        pdh=g("pdh"), pdl=g("pdl"), wh=g("wh"), wl=g("wl"),
        london_high=g("london_high"), london_low=g("london_low"),
        ny_high=g("ny_high"), ny_low=g("ny_low"),
        tokyo_high=g("tokyo_high"), tokyo_low=g("tokyo_low"),
        vwap=g("vwap"), or_high=g("or_high"), or_low=g("or_low"),
    )
