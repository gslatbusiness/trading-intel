"""Event-driven backtester.

Model:
    * One position at a time (research tool — concurrency would muddy
      attribution).
    * Entry @ next bar open after a qualifying setup, including slippage and
      half-spread paid against direction.
    * Stop = entry -/+ stop_atr_mult * ATR(14) (sign by direction).
    * Take-profit = entry +/- (rr * stop distance).
    * Exit on stop or TP hit (intrabar; stop hit first if both hit same bar —
      conservative), else trailing close after `time_stop_bars` bars.
    * Commission and slippage applied on entry and exit.
    * Position size from risk_per_trade: units = (equity * risk_per_trade) /
      (stop_distance_price * pip_value_per_unit / pip_size).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from app.config import STARTING_CAPITAL, InstrumentConfig, StrategyParams
from app.backtest.metrics import Metrics, compute as compute_metrics


TIME_STOP_BARS = 24  # 1 trading day on 1h bars


@dataclass
class Trade:
    entry_ts: pd.Timestamp
    exit_ts: pd.Timestamp
    direction: int        # +1 / -1
    setup: str
    score: int
    entry: float
    exit: float
    stop: float
    take: float
    units: float
    pnl: float
    pnl_pct_of_equity: float
    bars_held: int
    outcome: str          # "tp", "sl", "time"


def _spread_slip_price_offset(cfg: InstrumentConfig, direction: int, side: str) -> float:
    """Half spread + full slippage in price terms.
    `side` = 'entry' or 'exit'.
    For entry: paid in direction of trade. For exit: paid against direction.
    """
    half_spread = (cfg.spread_pips / 2.0) * cfg.pip_size
    slip = cfg.slippage_pips * cfg.pip_size
    cost = half_spread + slip
    if side == "entry":
        return direction * cost
    else:
        return -direction * cost


def _commission_dollars(cfg: InstrumentConfig, units: float) -> float:
    return cfg.commission_per_unit * abs(units) * 2  # round-trip


def _position_size(equity: float, stop_distance_price: float, cfg: InstrumentConfig,
                   risk_pct: float) -> float:
    if stop_distance_price <= 0:
        return 0.0
    pip_value = cfg.pip_value_per_unit
    pip_size = cfg.pip_size
    risk_dollars = equity * risk_pct
    # PnL per 1 unit per 1 price = pip_value / pip_size
    pnl_per_price_per_unit = pip_value / pip_size
    units = risk_dollars / (stop_distance_price * pnl_per_price_per_unit)
    return max(units, 0.0)


def run(df: pd.DataFrame, cfg: InstrumentConfig, p: StrategyParams,
        starting_capital: float = STARTING_CAPITAL) -> tuple[pd.DataFrame, pd.Series, Metrics]:
    """Run the backtest over a fully-annotated frame. Returns (trades_df,
    equity_curve, Metrics).
    """
    if df.empty:
        return pd.DataFrame(), pd.Series(dtype=float), compute_metrics(pd.DataFrame(), pd.Series(dtype=float), starting_capital)

    equity = starting_capital
    trades: list[Trade] = []
    eq_index: list[pd.Timestamp] = []
    eq_values: list[float] = []

    n = len(df)
    high = df["high"].values
    low = df["low"].values
    open_ = df["open"].values
    close = df["close"].values
    atr = df["atr14"].bfill().ffill().values
    # Use actionable_* columns to avoid look-ahead bias (BREAK signals are
    # shifted forward 2 bars in `scoring.annotate`).
    setup = df["actionable_setup"].values if "actionable_setup" in df.columns else df["setup"].values
    direction = df["actionable_direction"].values if "actionable_direction" in df.columns else df["direction"].values
    score = df["actionable_score"].values if "actionable_score" in df.columns else df["score"].values
    ts = df.index

    in_position = False
    pos = {}

    for i in range(n):
        # Mark to market on close
        if in_position:
            unrealised = (close[i] - pos["entry"]) * pos["direction"] * pos["units"] * (
                pos["cfg"].pip_value_per_unit / pos["cfg"].pip_size
            )
            eq_index.append(ts[i])
            eq_values.append(equity + unrealised)
        else:
            eq_index.append(ts[i])
            eq_values.append(equity)

        # Check exit conditions if in position
        if in_position:
            bars_held = i - pos["entry_idx"]
            hit_stop = (high[i] >= pos["stop"]) if pos["direction"] < 0 else (low[i] <= pos["stop"])
            hit_tp = (high[i] >= pos["take"]) if pos["direction"] > 0 else (low[i] <= pos["take"])
            outcome = None
            exit_price = None
            if hit_stop and hit_tp:
                # Conservative: stop hits first
                outcome = "sl"
                exit_price = pos["stop"]
            elif hit_stop:
                outcome = "sl"
                exit_price = pos["stop"]
            elif hit_tp:
                outcome = "tp"
                exit_price = pos["take"]
            elif bars_held >= TIME_STOP_BARS:
                outcome = "time"
                exit_price = close[i]

            if outcome is not None:
                exit_offset = _spread_slip_price_offset(pos["cfg"], pos["direction"], "exit")
                fill = exit_price + exit_offset
                pnl_price = (fill - pos["entry"]) * pos["direction"]
                pnl = pnl_price * pos["units"] * (pos["cfg"].pip_value_per_unit / pos["cfg"].pip_size)
                pnl -= _commission_dollars(pos["cfg"], pos["units"])
                equity += pnl
                trades.append(Trade(
                    entry_ts=pos["entry_ts"], exit_ts=ts[i], direction=pos["direction"],
                    setup=pos["setup"], score=pos["score"], entry=pos["entry"],
                    exit=fill, stop=pos["stop"], take=pos["take"], units=pos["units"],
                    pnl=pnl, pnl_pct_of_equity=pnl / max(starting_capital, 1) * 100.0,
                    bars_held=bars_held, outcome=outcome,
                ))
                in_position = False
                pos = {}

        # Entry?
        if not in_position and i + 1 < n:
            this_setup = setup[i]
            this_dir = int(direction[i])
            if this_setup in ("BREAK", "HOLD") and this_dir != 0:
                # Stop distance from ATR
                stop_dist = max(atr[i] * p.stop_atr_mult, cfg.pip_size * 5)
                entry_offset = _spread_slip_price_offset(cfg, this_dir, "entry")
                entry_price = open_[i + 1] + entry_offset
                stop_price = entry_price - this_dir * stop_dist
                take_price = entry_price + this_dir * p.rr * stop_dist
                units = _position_size(equity, stop_dist, cfg, p.risk_per_trade)
                if units > 0:
                    pos = dict(
                        entry_idx=i + 1, entry_ts=ts[i + 1], direction=this_dir,
                        setup=this_setup, score=int(score[i]),
                        entry=entry_price, stop=stop_price, take=take_price,
                        units=units, cfg=cfg,
                    )
                    in_position = True

    # Force-close remaining position at last close
    if in_position:
        last_i = n - 1
        exit_offset = _spread_slip_price_offset(pos["cfg"], pos["direction"], "exit")
        fill = close[last_i] + exit_offset
        pnl_price = (fill - pos["entry"]) * pos["direction"]
        pnl = pnl_price * pos["units"] * (pos["cfg"].pip_value_per_unit / pos["cfg"].pip_size)
        pnl -= _commission_dollars(pos["cfg"], pos["units"])
        equity += pnl
        trades.append(Trade(
            entry_ts=pos["entry_ts"], exit_ts=ts[last_i], direction=pos["direction"],
            setup=pos["setup"], score=pos["score"], entry=pos["entry"], exit=fill,
            stop=pos["stop"], take=pos["take"], units=pos["units"], pnl=pnl,
            pnl_pct_of_equity=pnl / max(starting_capital, 1) * 100.0,
            bars_held=last_i - pos["entry_idx"], outcome="time",
        ))

    trades_df = pd.DataFrame([t.__dict__ for t in trades])
    eq_curve = pd.Series(eq_values, index=pd.DatetimeIndex(eq_index))
    metrics = compute_metrics(trades_df, eq_curve, starting_capital)
    return trades_df, eq_curve, metrics
