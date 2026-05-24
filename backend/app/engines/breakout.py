"""Breakout + absorption + follow-through engines (vectorised).

All rules implemented strictly per the spec — no fuzzing, no overrides.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from app.config import StrategyParams


MAJOR_LEVEL_COLS = ("pdh", "pdl")
UPPER_LEVELS = ("pdh", "wh", "london_high", "ny_high", "tokyo_high", "or_high", "vwap")
LOWER_LEVELS = ("pdl", "wl", "london_low", "ny_low", "tokyo_low", "or_low", "vwap")


def _nearest_level_arrays(df: pd.DataFrame, cols: tuple[str, ...], close: np.ndarray
                          ) -> tuple[np.ndarray, np.ndarray]:
    """For each row, return (nearest_level_value, level_col_index) considering
    only columns in `cols`. Missing columns are skipped. NaN-safe."""
    n = len(df)
    matrix = np.full((n, len(cols)), np.nan, dtype=float)
    for i, c in enumerate(cols):
        if c in df.columns:
            matrix[:, i] = df[c].values
    diff = np.abs(matrix - close[:, None])
    diff = np.where(np.isnan(matrix), np.inf, diff)
    idx = np.argmin(diff, axis=1)
    vals = matrix[np.arange(n), idx]
    # Mask rows that had no level at all
    no_level = np.all(np.isnan(matrix), axis=1)
    vals = np.where(no_level, np.nan, vals)
    return vals, idx


def annotate(df: pd.DataFrame, p: StrategyParams) -> pd.DataFrame:
    """Compute per-row breakout / absorption / follow-through flags."""
    if df.empty:
        return df.copy()

    out = df.copy()
    n = len(out)
    close = out["close"].values
    open_ = out["open"].values
    high = out["high"].values
    low = out["low"].values
    vol = out["volume"].values
    delta = out["delta"].fillna(0.0).values
    delta_spike = out["delta_spike"].fillna(False).values.astype(bool)
    vol_spike = out["vol_spike"].fillna(False).values.astype(bool)
    stacked_up = out["stacked_imb_up"].fillna(False).values.astype(bool)
    stacked_dn = out["stacked_imb_dn"].fillna(False).values.astype(bool)
    atr = out["atr14"].bfill().ffill().fillna(0.0).values
    tol = atr * 0.25

    upper_vals, upper_idx = _nearest_level_arrays(out, UPPER_LEVELS, close)
    lower_vals, lower_idx = _nearest_level_arrays(out, LOWER_LEVELS, close)

    upper_close_enough = np.abs(upper_vals - close) <= tol
    lower_close_enough = np.abs(lower_vals - close) <= tol

    bias_up = delta > 0
    bias_dn = delta < 0

    # Breakout candle: close beyond level + delta_spike + vol_spike + stacked_imb
    # + bias_aligned + close passes the level boundary.
    valid_upper = ~np.isnan(upper_vals) & upper_close_enough
    valid_lower = ~np.isnan(lower_vals) & lower_close_enough
    above_upper = valid_upper & (close > upper_vals) & (high > upper_vals)
    below_lower = valid_lower & (close < lower_vals) & (low < lower_vals)

    breakout_up = above_upper & delta_spike & vol_spike & stacked_up & bias_up
    breakout_dn = below_lower & delta_spike & vol_spike & stacked_dn & bias_dn

    # Absorption: price *attempts* the level but fails to close beyond + volume spike.
    absorption_up = (valid_upper & (high > upper_vals) & (close <= upper_vals)
                     & bias_up & vol_spike & ~breakout_up)
    absorption_dn = (valid_lower & (low < lower_vals) & (close >= lower_vals)
                     & bias_dn & vol_spike & ~breakout_dn)

    # Resolve level metadata per row (prefer breakout side; else absorption side).
    level_value = np.full(n, np.nan)
    level_idx = np.zeros(n, dtype=int)
    level_side_upper = np.zeros(n, dtype=bool)
    chose_upper = breakout_up | absorption_up
    chose_lower = breakout_dn | absorption_dn
    level_value = np.where(chose_upper, upper_vals,
                  np.where(chose_lower, lower_vals, np.nan))
    level_idx = np.where(chose_upper, upper_idx,
                np.where(chose_lower, lower_idx, 0))
    level_side_upper = chose_upper

    # Level name + major flag
    upper_names = list(UPPER_LEVELS)
    lower_names = list(LOWER_LEVELS)
    level_name_arr = np.array(["" for _ in range(n)], dtype=object)
    is_major = np.zeros(n, dtype=bool)
    for i in range(n):
        if chose_upper[i]:
            nm = upper_names[level_idx[i]]
        elif chose_lower[i]:
            nm = lower_names[level_idx[i]]
        else:
            nm = ""
        level_name_arr[i] = nm
        is_major[i] = nm in MAJOR_LEVEL_COLS

    out["breakout_up"] = breakout_up
    out["breakout_dn"] = breakout_dn
    out["absorption_up"] = absorption_up
    out["absorption_dn"] = absorption_dn
    out["level_value"] = level_value
    out["level_name"] = level_name_arr
    out["level_is_major"] = is_major

    # ---------- Follow-through (look forward 2 bars, vectorised) ----------
    follow_up = np.zeros(n, dtype=bool)
    follow_dn = np.zeros(n, dtype=bool)
    invalid_up = np.zeros(n, dtype=bool)
    invalid_dn = np.zeros(n, dtype=bool)

    bo_range = np.maximum(high - low, 1e-12)
    # Shifted arrays
    def _shift(arr: np.ndarray, k: int) -> np.ndarray:
        out_arr = np.full_like(arr, np.nan, dtype=float)
        if k > 0:
            out_arr[:-k] = arr[k:]
        elif k < 0:
            out_arr[-k:] = arr[:k]
        return out_arr

    high1 = _shift(high, 1); low1 = _shift(low, 1); close1 = _shift(close, 1)
    high2 = _shift(high, 2); low2 = _shift(low, 2); close2 = _shift(close, 2)
    vol1 = _shift(vol, 1);  vol2 = _shift(vol, 2)
    d1 = _shift(delta, 1);  d2 = _shift(delta, 2)

    has_next = (~np.isnan(close1)) & (~np.isnan(close2))

    # Upside follow-through
    lv = level_value
    retrace_up = np.maximum(close - low1, close - low2) / bo_range
    holds_up = (close1 > lv) & (close2 > lv)
    aligned_up = (d1 >= 0) & (d2 >= 0)
    vol_ok_up = (vol1 >= 0.7 * vol) & (vol2 >= 0.7 * vol)
    rejection_up = (high - close) / bo_range > 0.6
    bo_up_mask = breakout_up & has_next
    follow_up = bo_up_mask & holds_up & (retrace_up <= 0.5) & aligned_up & vol_ok_up & ~rejection_up
    invalid_up = bo_up_mask & (~follow_up) & ((close1 < lv) | rejection_up | ((d1 < 0) & (d2 < 0)))

    # Downside follow-through
    retrace_dn = np.maximum(high1 - close, high2 - close) / bo_range
    holds_dn = (close1 < lv) & (close2 < lv)
    aligned_dn = (d1 <= 0) & (d2 <= 0)
    vol_ok_dn = (vol1 >= 0.7 * vol) & (vol2 >= 0.7 * vol)
    rejection_dn = (close - low) / bo_range > 0.6
    bo_dn_mask = breakout_dn & has_next
    follow_dn = bo_dn_mask & holds_dn & (retrace_dn <= 0.5) & aligned_dn & vol_ok_dn & ~rejection_dn
    invalid_dn = bo_dn_mask & (~follow_dn) & ((close1 > lv) | rejection_dn | ((d1 > 0) & (d2 > 0)))

    out["follow_through_up"] = follow_up
    out["follow_through_dn"] = follow_dn
    out["invalid_break_up"] = invalid_up
    out["invalid_break_dn"] = invalid_dn
    return out
