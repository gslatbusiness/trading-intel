"""Footprint engine — strict formulas.

Delta:
    Real footprint data requires per-trade aggression flags (tick / bid-ask
    delta). When unavailable, we use a transparent **candle-delta proxy**:
        delta_proxy = ((close - open) / range) * volume
    The sign mirrors candle bias; the magnitude scales with volume. All
    downstream formulas treat this proxy identically to a real delta value.

Spike rules (strict, per spec):
    delta_spike : abs(delta)  >= delta_mult * rolling_mean(abs(delta), 20)
    vol_spike   : volume      >= vol_mult   * rolling_mean(volume, 20)
    imbalance   : ask/bid >= imb_ratio  OR  bid/ask >= imb_ratio
                  -> proxy: side_volume estimated from candle bias.
                  side_imb_ratio = max(ask_proxy, bid_proxy) / min(ask_proxy, bid_proxy)
    stacked     : >= 3 consecutive imbalances in the *same direction*.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from app.config import StrategyParams


EPS = 1e-12


def candle_delta(df: pd.DataFrame) -> pd.Series:
    rng = (df["high"] - df["low"]).replace(0, np.nan)
    body_ratio = (df["close"] - df["open"]) / rng
    body_ratio = body_ratio.fillna(0.0).clip(-1.0, 1.0)
    return (body_ratio * df["volume"]).rename("delta")


def split_side_volume(df: pd.DataFrame) -> pd.DataFrame:
    """Estimate ask-side and bid-side volume from candle bias.

    Uses the close position within the candle range as an aggression score:
        loc = (close - low) / range          in [0,1]
        ask_vol = loc * volume
        bid_vol = (1 - loc) * volume
    """
    rng = (df["high"] - df["low"]).replace(0, np.nan)
    loc = ((df["close"] - df["low"]) / rng).fillna(0.5).clip(0.0, 1.0)
    ask = (loc * df["volume"]).rename("ask_vol")
    bid = ((1.0 - loc) * df["volume"]).rename("bid_vol")
    return pd.concat([ask, bid], axis=1)


def compute(df: pd.DataFrame, p: StrategyParams) -> pd.DataFrame:
    """Enrich df with footprint columns. Returns the original df copy + new columns."""
    if df.empty:
        return df.copy()

    out = df.copy()
    out["delta"] = candle_delta(df)
    sides = split_side_volume(df)
    out["ask_vol"] = sides["ask_vol"]
    out["bid_vol"] = sides["bid_vol"]

    # Rolling baselines (mean over previous 20 bars, current row excluded).
    win = 20
    abs_delta = out["delta"].abs()
    out["avg_abs_delta_20"] = abs_delta.shift(1).rolling(win, min_periods=5).mean()
    out["avg_vol_20"] = out["volume"].shift(1).rolling(win, min_periods=5).mean()

    # Strict spike rules
    out["delta_spike"] = abs_delta >= (p.delta_mult * out["avg_abs_delta_20"].fillna(np.inf))
    out["vol_spike"] = out["volume"] >= (p.vol_mult * out["avg_vol_20"].fillna(np.inf))

    # Side imbalance (proxy)
    ask = out["ask_vol"].replace(0, EPS)
    bid = out["bid_vol"].replace(0, EPS)
    ratio_up = ask / bid
    ratio_dn = bid / ask
    out["imb_ratio_value"] = np.maximum(ratio_up, ratio_dn)
    out["imb_up"] = ratio_up >= p.imb_ratio
    out["imb_dn"] = ratio_dn >= p.imb_ratio
    out["imbalance"] = out["imb_up"] | out["imb_dn"]

    # Stacked imbalance: run-length of same-direction imbalances
    direction = np.where(out["imb_up"], 1, np.where(out["imb_dn"], -1, 0))
    direction_series = pd.Series(direction, index=out.index)
    # Run-length encoding for runs of identical direction (ignoring zeros)
    grp = (direction_series != direction_series.shift()).cumsum()
    run_len = direction_series.groupby(grp).cumcount() + 1
    run_len = run_len.where(direction_series != 0, 0)
    out["imb_run_len"] = run_len.astype(int)
    out["stacked_imb_up"] = (direction_series == 1) & (run_len >= p.stacked_imb_min)
    out["stacked_imb_dn"] = (direction_series == -1) & (run_len >= p.stacked_imb_min)
    out["stacked_imb"] = out["stacked_imb_up"] | out["stacked_imb_dn"]

    # ATR(14) — used by stops and compression checks
    tr = pd.concat([
        out["high"] - out["low"],
        (out["high"] - out["close"].shift(1)).abs(),
        (out["low"] - out["close"].shift(1)).abs(),
    ], axis=1).max(axis=1)
    out["atr14"] = tr.rolling(14, min_periods=5).mean()

    # Compression: range over last N bars is < ratio * ATR
    rng_n = (out["high"].rolling(p.compression_lookback, min_periods=5).max()
             - out["low"].rolling(p.compression_lookback, min_periods=5).min())
    out["compression"] = rng_n < (p.compression_atr_ratio * out["atr14"] * p.compression_lookback / 4)
    return out
