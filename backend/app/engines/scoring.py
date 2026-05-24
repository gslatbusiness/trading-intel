"""Scoring engine + HOLD / BREAK / WAIT classifier.

Scoring (per spec):
    +3  Major level (PDH / PDL)
    +2  Session active
    +2  Delta spike
    +2  Volume spike
    +2  Imbalance stack
    +2  Compression present
    +1  No news conflict
    Trade only if total >= 8.

Trade types:
    REVERSAL (HOLD)     -> absorption + rejection + failed continuation
    CONTINUATION (BREAK)-> breakout + confirmation + follow-through
    WAIT                -> everything else
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from app.config import SESSION_WINDOWS_UTC, StrategyParams
from app.data.calendar import INSTRUMENT_CURRENCIES, in_news_window, load_calendar


@dataclass(frozen=True)
class Score:
    total: int
    components: dict[str, int]
    direction: int        # +1 / -1 / 0
    setup: str            # "BREAK" / "HOLD" / "WAIT"
    reason: str


def _session_active(ts: pd.Timestamp, allowed: tuple[str, ...]) -> bool:
    h = ts.hour
    for sess in allowed:
        s, e = SESSION_WINDOWS_UTC[sess]
        if s <= h < e:
            return True
    return False


def score_row(row: pd.Series, ts: pd.Timestamp, instrument: str, p: StrategyParams,
              sessions: tuple[str, ...]) -> Score:
    components: dict[str, int] = {}
    direction = 0

    # Identify candidate setup
    is_break_up = bool(row.get("breakout_up", False)) and bool(row.get("follow_through_up", False))
    is_break_dn = bool(row.get("breakout_dn", False)) and bool(row.get("follow_through_dn", False))
    is_abs_up = bool(row.get("absorption_up", False))
    is_abs_dn = bool(row.get("absorption_dn", False))

    if is_break_up or is_break_dn:
        setup = "BREAK"
        direction = 1 if is_break_up else -1
    elif is_abs_up or is_abs_dn:
        setup = "HOLD"
        # Absorption at resistance -> short (price held back), at support -> long
        direction = -1 if is_abs_up else 1
    else:
        setup = "WAIT"

    # Major level
    if bool(row.get("level_is_major", False)):
        components["major_level"] = 3
    # Session active
    if p.session_filter and _session_active(ts, sessions):
        components["session_active"] = 2
    elif not p.session_filter:
        components["session_active"] = 2
    # Delta spike
    if bool(row.get("delta_spike", False)):
        components["delta_spike"] = 2
    # Volume spike
    if bool(row.get("vol_spike", False)):
        components["vol_spike"] = 2
    # Imbalance stack
    if bool(row.get("stacked_imb", False)):
        components["stacked_imb"] = 2
    # Compression
    if bool(row.get("compression", False)):
        components["compression"] = 2
    # News conflict — penalty if inside window, reward if not
    if not in_news_window(ts, instrument):
        components["no_news_conflict"] = 1

    total = sum(components.values())

    if total < p.score_threshold or setup == "WAIT":
        return Score(total=total, components=components, direction=0,
                     setup="WAIT" if setup == "WAIT" else f"WAIT (score {total}<{p.score_threshold})",
                     reason="insufficient confirmation")
    reason_bits = []
    for k, v in components.items():
        reason_bits.append(f"{k}(+{v})")
    return Score(total=total, components=components, direction=direction,
                 setup=setup, reason=" · ".join(reason_bits))


def _session_mask(index: pd.DatetimeIndex, sessions: tuple[str, ...]) -> np.ndarray:
    if len(index) == 0:
        return np.zeros(0, dtype=bool)
    idx_utc = index.tz_convert("UTC") if index.tz is not None else index.tz_localize("UTC")
    hour = idx_utc.hour.values
    mask = np.zeros(len(index), dtype=bool)
    for sess in sessions:
        s, e = SESSION_WINDOWS_UTC[sess]
        mask |= (hour >= s) & (hour < e)
    return mask


def _news_mask(index: pd.DatetimeIndex, instrument: str,
               minutes_before: int = 30, minutes_after: int = 60) -> np.ndarray:
    """Vectorised version of `in_news_window` over the full index."""
    cal = load_calendar()
    n = len(index)
    if cal.empty or n == 0:
        return np.zeros(n, dtype=bool)
    currencies = set(INSTRUMENT_CURRENCIES.get(instrument, ()))
    high = cal[(cal["impact"] == "high") & (cal["currency"].isin(currencies))]
    if high.empty:
        return np.zeros(n, dtype=bool)
    idx_utc = index.tz_convert("UTC") if index.tz is not None else index.tz_localize("UTC")
    ts_arr = idx_utc.values.astype("datetime64[ns]")
    ev_ts = high["ts"].dt.tz_convert("UTC").values.astype("datetime64[ns]")
    before = np.timedelta64(minutes_before, "m")
    after = np.timedelta64(minutes_after, "m")
    mask = np.zeros(n, dtype=bool)
    for ev in ev_ts:
        mask |= (ts_arr >= ev - before) & (ts_arr <= ev + after)
    return mask


def annotate(df: pd.DataFrame, instrument: str, p: StrategyParams,
             sessions: tuple[str, ...]) -> pd.DataFrame:
    """Vectorised scoring + setup classification.

    Adds the columns documented in the module docstring plus the
    look-ahead-safe `actionable_*` triplet consumed by the backtester.
    """
    if df.empty:
        return df.copy()
    out = df.copy()
    n = len(out)

    breakout_up = out["breakout_up"].fillna(False).values.astype(bool)
    breakout_dn = out["breakout_dn"].fillna(False).values.astype(bool)
    follow_up = out["follow_through_up"].fillna(False).values.astype(bool)
    follow_dn = out["follow_through_dn"].fillna(False).values.astype(bool)
    absorption_up = out["absorption_up"].fillna(False).values.astype(bool)
    absorption_dn = out["absorption_dn"].fillna(False).values.astype(bool)
    delta_spike = out["delta_spike"].fillna(False).values.astype(bool)
    vol_spike = out["vol_spike"].fillna(False).values.astype(bool)
    stacked = out["stacked_imb"].fillna(False).values.astype(bool)
    compression = out["compression"].fillna(False).values.astype(bool)
    is_major = out["level_is_major"].fillna(False).values.astype(bool)

    is_break_up = breakout_up & follow_up
    is_break_dn = breakout_dn & follow_dn
    is_break = is_break_up | is_break_dn
    is_abs = absorption_up | absorption_dn

    direction = np.zeros(n, dtype=int)
    direction = np.where(is_break_up, 1, direction)
    direction = np.where(is_break_dn, -1, direction)
    # Absorption at resistance (up) -> short, at support (down) -> long
    direction = np.where(absorption_up & ~is_break, -1, direction)
    direction = np.where(absorption_dn & ~is_break, 1, direction)

    setup_raw = np.full(n, "WAIT", dtype=object)
    setup_raw = np.where(is_break, "BREAK", setup_raw)
    setup_raw = np.where(is_abs & ~is_break, "HOLD", setup_raw)

    # Score components
    session_active = (_session_mask(out.index, sessions)
                      if p.session_filter else np.ones(n, dtype=bool))
    news_window = _news_mask(out.index, instrument)
    no_news = ~news_window

    score_major = is_major.astype(int) * 3
    score_session = session_active.astype(int) * 2
    score_delta = delta_spike.astype(int) * 2
    score_vol = vol_spike.astype(int) * 2
    score_stacked = stacked.astype(int) * 2
    score_compression = compression.astype(int) * 2
    score_news = no_news.astype(int) * 1
    score_total = (score_major + score_session + score_delta + score_vol
                   + score_stacked + score_compression + score_news)

    qualifies = (score_total >= p.score_threshold) & (setup_raw != "WAIT")
    setup_final = np.where(qualifies, setup_raw, "WAIT")
    direction_final = np.where(qualifies, direction, 0)

    # Reason strings
    reasons: list[str] = []
    for i in range(n):
        parts = []
        if score_major[i]: parts.append(f"major_level(+{score_major[i]})")
        if score_session[i]: parts.append(f"session_active(+{score_session[i]})")
        if score_delta[i]: parts.append(f"delta_spike(+{score_delta[i]})")
        if score_vol[i]: parts.append(f"vol_spike(+{score_vol[i]})")
        if score_stacked[i]: parts.append(f"stacked_imb(+{score_stacked[i]})")
        if score_compression[i]: parts.append(f"compression(+{score_compression[i]})")
        if score_news[i]: parts.append(f"no_news_conflict(+{score_news[i]})")
        if setup_final[i] == "WAIT":
            reasons.append(parts and ("insufficient — " + " · ".join(parts)) or "no qualifying conditions")
        else:
            reasons.append(" · ".join(parts) or "qualifying conditions")

    out["score"] = score_total
    out["setup"] = setup_final.astype(object)
    out["direction"] = direction_final.astype(int)
    out["reason"] = reasons
    out["session_active"] = session_active
    out["news_window"] = news_window

    # Look-ahead-safe actionable_* columns. BREAK shifted forward 2 bars
    # (follow-through confirmation needs 2 bars), HOLD stays at the bar.
    actionable_setup = np.full(n, "WAIT", dtype=object)
    actionable_direction = np.zeros(n, dtype=int)
    actionable_score = np.zeros(n, dtype=int)

    break_mask = setup_final == "BREAK"
    hold_mask = setup_final == "HOLD"

    # Shift BREAK by 2 (safe — clamp to valid indices)
    break_idx = np.where(break_mask)[0]
    target_idx = break_idx + 2
    keep = target_idx < n
    bi = break_idx[keep]
    ti = target_idx[keep]
    actionable_setup[ti] = "BREAK"
    actionable_direction[ti] = direction_final[bi]
    actionable_score[ti] = score_total[bi]

    # HOLD at same bar (only fill where actionable is still WAIT so BREAKs win)
    overwrite_ok = (actionable_setup == "WAIT") & hold_mask
    actionable_setup[overwrite_ok] = "HOLD"
    actionable_direction[overwrite_ok] = direction_final[overwrite_ok]
    actionable_score[overwrite_ok] = score_total[overwrite_ok]

    out["actionable_setup"] = actionable_setup
    out["actionable_direction"] = actionable_direction
    out["actionable_score"] = actionable_score
    return out
