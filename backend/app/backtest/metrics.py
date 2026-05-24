"""Performance metrics."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class Metrics:
    trades: int
    wins: int
    losses: int
    win_rate: float
    avg_rr: float
    avg_win: float
    avg_loss: float
    profit_factor: float
    expectancy: float
    max_drawdown: float
    max_drawdown_pct: float
    final_equity: float
    return_pct: float
    sharpe: float
    trade_frequency_per_month: float

    def to_dict(self) -> dict[str, float | int]:
        return {k: float(v) if isinstance(v, np.floating) else v
                for k, v in self.__dict__.items()}


def compute(trades: pd.DataFrame, equity_curve: pd.Series, starting_capital: float) -> Metrics:
    if trades.empty or equity_curve.empty:
        return Metrics(0, 0, 0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
                       starting_capital, 0.0, 0.0, 0.0)

    pnls = trades["pnl"].astype(float)
    wins_mask = pnls > 0
    losses_mask = pnls < 0
    wins = int(wins_mask.sum())
    losses = int(losses_mask.sum())
    win_rate = wins / max(len(pnls), 1)

    avg_win = float(pnls[wins_mask].mean()) if wins else 0.0
    avg_loss = float(pnls[losses_mask].mean()) if losses else 0.0
    gross_win = float(pnls[wins_mask].sum())
    gross_loss = float(-pnls[losses_mask].sum())
    profit_factor = (gross_win / gross_loss) if gross_loss > 0 else float("inf") if gross_win > 0 else 0.0
    expectancy = float(pnls.mean())
    avg_rr = (avg_win / abs(avg_loss)) if avg_loss < 0 else 0.0

    eq = equity_curve.values
    running_max = np.maximum.accumulate(eq)
    drawdown = eq - running_max
    max_dd = float(drawdown.min())
    max_dd_pct = float((drawdown / running_max).min() * 100.0)

    returns = pd.Series(eq).pct_change().dropna()
    sharpe = float(returns.mean() / returns.std() * np.sqrt(252 * 24)) if returns.std() > 0 else 0.0

    span_days = (equity_curve.index[-1] - equity_curve.index[0]).days or 1
    months = span_days / 30.4375
    freq = len(pnls) / max(months, 0.1)

    return Metrics(
        trades=len(pnls),
        wins=wins,
        losses=losses,
        win_rate=win_rate,
        avg_rr=avg_rr,
        avg_win=avg_win,
        avg_loss=avg_loss,
        profit_factor=profit_factor,
        expectancy=expectancy,
        max_drawdown=max_dd,
        max_drawdown_pct=max_dd_pct,
        final_equity=float(eq[-1]),
        return_pct=float((eq[-1] / starting_capital - 1) * 100.0),
        sharpe=sharpe,
        trade_frequency_per_month=freq,
    )
