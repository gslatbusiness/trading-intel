"""Convenience pipeline: data -> levels -> footprint -> breakout -> scoring."""
from __future__ import annotations

import pandas as pd

from app.config import INSTRUMENTS, StrategyParams
from app.data.ingest import load_ohlcv
from app.engines import breakout, footprint, levels, scoring


def annotate_frame(df: pd.DataFrame, instrument: str, p: StrategyParams) -> pd.DataFrame:
    cfg = INSTRUMENTS[instrument]
    df1 = levels.compute_all(df)
    df2 = footprint.compute(df1, p)
    df3 = breakout.annotate(df2, p)
    df4 = scoring.annotate(df3, instrument, p, cfg.sessions)
    return df4


def annotate_instrument(instrument: str, p: StrategyParams, interval: str = "1h",
                        period_days: int | None = None) -> pd.DataFrame:
    df = load_ohlcv(instrument, interval=interval, period_days=period_days)
    if df.empty:
        return df
    return annotate_frame(df, instrument, p)
