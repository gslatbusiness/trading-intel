"""Per-instrument parameter optimization with walk-forward validation.

Approach:
    1. Split full history 70 % in-sample / 30 % out-of-sample (sequential).
    2. Grid search on the in-sample slice across allowed parameter ranges.
    3. Score each configuration by a stability-aware composite:
            composite = profit_factor
                        * (1 - max_drawdown_pct / 100 clipped to [0, 1])
                        * expectancy_normaliser
       Tied to a minimum-trade threshold to avoid degenerate cases.
    4. Pick best on in-sample; re-run on full sample and on out-of-sample.
    5. Walk-forward: repeat with sliding windows (W months train, M months test)
       to check stability across regimes.
"""
from __future__ import annotations

import itertools
import logging
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
import pandas as pd

from app.config import (
    DEFAULT_PARAMS,
    INSTRUMENTS,
    STARTING_CAPITAL,
    StrategyParams,
)
from app.backtest.engine import run as run_backtest
from app.engines.pipeline import annotate_frame

log = logging.getLogger(__name__)


# Parameter grid (kept moderate so per-instrument optimization stays tractable).
DELTA_MULT_GRID = [1.2, 1.5, 1.8, 2.1, 2.5]
VOL_MULT_GRID = [1.2, 1.5, 1.8, 2.1, 2.5]
IMB_RATIO_GRID = [2.0, 3.0, 4.0, 5.0]
COMPRESSION_GRID = [0.5, 0.75, 1.0]
SESSION_FILTER_GRID = [True, False]


@dataclass
class OptimizationResult:
    best_params: dict[str, Any]
    best_score: float
    in_sample: dict[str, Any]
    out_of_sample: dict[str, Any]
    walk_forward: list[dict[str, Any]]
    grid_summary: list[dict[str, Any]]


def _composite_score(metrics_dict: dict[str, Any], min_trades: int = 15) -> float:
    if metrics_dict.get("trades", 0) < min_trades:
        return -1e9
    pf = metrics_dict.get("profit_factor", 0.0) or 0.0
    if not np.isfinite(pf):
        pf = 5.0
    pf = float(np.clip(pf, 0.0, 5.0))
    dd_pct = abs(metrics_dict.get("max_drawdown_pct", 100.0))
    dd_factor = max(0.0, 1.0 - dd_pct / 100.0)
    expectancy = metrics_dict.get("expectancy", 0.0) or 0.0
    exp_norm = float(np.tanh(expectancy / 50.0))  # 50 USD ≈ 1 unit
    return pf * dd_factor * (1.0 + exp_norm)


def _evaluate(df: pd.DataFrame, instrument: str, params: StrategyParams) -> dict[str, Any]:
    cfg = INSTRUMENTS[instrument]
    annotated = annotate_frame(df, instrument, params)
    if annotated.empty:
        return {"trades": 0}
    _, _, metrics = run_backtest(annotated, cfg, params, STARTING_CAPITAL)
    out = metrics.to_dict()
    return out


def _split(df: pd.DataFrame, ratio: float = 0.7) -> tuple[pd.DataFrame, pd.DataFrame]:
    n = len(df)
    cut = int(n * ratio)
    return df.iloc[:cut].copy(), df.iloc[cut:].copy()


def walk_forward_windows(df: pd.DataFrame, train_months: int = 6, test_months: int = 2) -> list[tuple[pd.DataFrame, pd.DataFrame]]:
    if df.empty:
        return []
    start = df.index.min()
    end = df.index.max()
    out: list[tuple[pd.DataFrame, pd.DataFrame]] = []
    cur = start
    while True:
        train_end = cur + pd.DateOffset(months=train_months)
        test_end = train_end + pd.DateOffset(months=test_months)
        if test_end > end:
            break
        train = df[(df.index >= cur) & (df.index < train_end)]
        test = df[(df.index >= train_end) & (df.index < test_end)]
        if len(train) > 200 and len(test) > 50:
            out.append((train, test))
        cur = train_end  # non-overlapping advance
    return out


def optimize_instrument(instrument: str, df: pd.DataFrame, max_configs: int | None = None,
                        verbose: bool = True) -> OptimizationResult:
    """Run grid search + walk-forward for a single instrument."""
    in_sample_df, oos_df = _split(df, 0.7)
    combos = list(itertools.product(
        DELTA_MULT_GRID, VOL_MULT_GRID, IMB_RATIO_GRID, COMPRESSION_GRID, SESSION_FILTER_GRID
    ))
    if max_configs is not None:
        combos = combos[:max_configs]

    grid_summary: list[dict[str, Any]] = []
    best_score = -np.inf
    best_params = DEFAULT_PARAMS
    best_metrics: dict[str, Any] = {}

    for idx, (dm, vm, ir, cs, sf) in enumerate(combos):
        params = DEFAULT_PARAMS.replace(
            delta_mult=dm, vol_mult=vm, imb_ratio=ir,
            compression_atr_ratio=cs, session_filter=sf,
        )
        metrics = _evaluate(in_sample_df, instrument, params)
        score = _composite_score(metrics)
        row = {"delta_mult": dm, "vol_mult": vm, "imb_ratio": ir,
               "compression_atr_ratio": cs, "session_filter": sf,
               "composite_score": score, **metrics}
        grid_summary.append(row)
        if verbose and idx % 25 == 0:
            log.info("  [%s] %d/%d configs evaluated", instrument, idx + 1, len(combos))
        if score > best_score:
            best_score = score
            best_params = params
            best_metrics = metrics

    # Out-of-sample evaluation of best params
    oos_metrics = _evaluate(oos_df, instrument, best_params) if not oos_df.empty else {"trades": 0}

    # Walk-forward
    wf: list[dict[str, Any]] = []
    for window_idx, (train, test) in enumerate(walk_forward_windows(df)):
        # For each WF train window, refit grid (small grid for speed: just delta_mult x vol_mult)
        local_best_score = -np.inf
        local_best_params = best_params
        for dm in DELTA_MULT_GRID:
            for vm in VOL_MULT_GRID:
                local_params = best_params.replace(delta_mult=dm, vol_mult=vm)
                m = _evaluate(train, instrument, local_params)
                s = _composite_score(m)
                if s > local_best_score:
                    local_best_score = s
                    local_best_params = local_params
        test_metrics = _evaluate(test, instrument, local_best_params)
        wf.append({
            "window": window_idx,
            "train_from": str(train.index.min()),
            "train_to": str(train.index.max()),
            "test_from": str(test.index.min()),
            "test_to": str(test.index.max()),
            "train_params": asdict(local_best_params),
            "test_metrics": test_metrics,
        })

    return OptimizationResult(
        best_params=asdict(best_params),
        best_score=float(best_score),
        in_sample=best_metrics,
        out_of_sample=oos_metrics,
        walk_forward=wf,
        grid_summary=grid_summary,
    )
