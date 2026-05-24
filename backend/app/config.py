"""Per-instrument configuration: tickers, execution costs, defaults, sessions.

Costs reflect typical retail conditions; they are intentionally conservative.
All monetary costs are expressed as **pip equivalents** (spread/slippage) and
**$ per round-trip lot** for commission. The backtester converts them to price
using each instrument's pip size.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class InstrumentConfig:
    symbol: str
    display_name: str
    asset_class: Literal["forex", "metal", "index", "commodity"]
    yf_symbol: str
    pip_size: float          # price increment that equals "1 pip"
    pip_value_per_unit: float  # USD value of 1 pip per 1 unit of position size
    spread_pips: float       # typical bid/ask in pips
    slippage_pips: float     # avg one-way slippage in pips
    commission_per_unit: float  # round-trip commission in USD per unit
    sessions: tuple[str, ...]


# 1 pip and pip-value per unit are chosen so the backtester only needs to know
# (1) the price increment of one pip and (2) how much PnL one pip generates per
# unit of position size held. Position size is in *units* (forex notional, oz
# for metals, contracts for indices / oil) and is dynamically chosen so each
# trade risks a fixed % of equity.
INSTRUMENTS: dict[str, InstrumentConfig] = {
    "EURUSD": InstrumentConfig("EURUSD", "EUR/USD", "forex", "EURUSD=X",
                               0.0001, 0.0001, 1.0, 0.5, 0.00007,
                               ("london", "newyork")),
    "GBPUSD": InstrumentConfig("GBPUSD", "GBP/USD", "forex", "GBPUSD=X",
                               0.0001, 0.0001, 1.2, 0.6, 0.00007,
                               ("london", "newyork")),
    "USDJPY": InstrumentConfig("USDJPY", "USD/JPY", "forex", "USDJPY=X",
                               0.01, 0.0067, 1.0, 0.5, 0.0047,  # ~ pip val in USD/unit
                               ("tokyo", "london", "newyork")),
    "USDCAD": InstrumentConfig("USDCAD", "USD/CAD", "forex", "USDCAD=X",
                               0.0001, 0.000073, 1.5, 0.7, 0.0051,
                               ("london", "newyork")),
    "AUDUSD": InstrumentConfig("AUDUSD", "AUD/USD", "forex", "AUDUSD=X",
                               0.0001, 0.0001, 1.2, 0.6, 0.00007,
                               ("tokyo", "newyork")),
    "XAUUSD": InstrumentConfig("XAUUSD", "Gold (XAU/USD)", "metal", "GC=F",
                               0.10, 0.01, 30.0, 10.0, 0.0,    # ~30c spread, 10c slip per oz
                               ("london", "newyork")),
    "XAGUSD": InstrumentConfig("XAGUSD", "Silver (XAG/USD)", "metal", "SI=F",
                               0.01, 0.005, 3.0, 1.5, 0.0,
                               ("london", "newyork")),
    "NAS100": InstrumentConfig("NAS100", "Nasdaq 100", "index", "^NDX",
                               1.0, 0.10, 1.0, 0.5, 0.0,        # CFD-like
                               ("newyork",)),
    "BRENT": InstrumentConfig("BRENT", "Brent Crude", "commodity", "BZ=F",
                              0.01, 0.01, 3.0, 1.0, 0.0,
                              ("london", "newyork")),
    "WTI": InstrumentConfig("WTI", "WTI Crude", "commodity", "CL=F",
                            0.01, 0.01, 3.0, 1.0, 0.0,
                            ("london", "newyork")),
}


# Trading-session windows in UTC (approximate; daylight savings ignored for
# simplicity — sessions are slightly elastic and this is a research tool).
SESSION_WINDOWS_UTC: dict[str, tuple[int, int]] = {
    "tokyo":   (0, 8),    # 00:00 – 08:00 UTC
    "london":  (7, 16),   # 07:00 – 16:00 UTC
    "newyork": (12, 21),  # 12:00 – 21:00 UTC
}


# Default strategy parameters (used as the starting grid centre). The
# optimization engine searches around these values per instrument.
@dataclass(frozen=True)
class StrategyParams:
    delta_mult: float = 1.5
    vol_mult: float = 1.5
    imb_ratio: float = 3.0
    stacked_imb_min: int = 3
    score_threshold: int = 8
    rr: float = 2.0                    # take-profit RR multiple
    stop_atr_mult: float = 1.0         # stop distance = N * ATR(14)
    compression_lookback: int = 20
    compression_atr_ratio: float = 0.75  # compression if range < N * ATR
    session_filter: bool = True
    risk_per_trade: float = 0.01       # 1 % of equity at risk

    def replace(self, **kw: float | int | bool) -> "StrategyParams":
        from dataclasses import replace
        return replace(self, **kw)


DEFAULT_PARAMS = StrategyParams()


# Backtest defaults
STARTING_CAPITAL = 10_000.0
DEFAULT_BARS_PER_HOUR = 1
DEFAULT_LOOKBACK_MONTHS = 24


def all_instruments() -> list[InstrumentConfig]:
    return list(INSTRUMENTS.values())


def get_instrument(symbol: str) -> InstrumentConfig:
    if symbol not in INSTRUMENTS:
        raise KeyError(f"Unknown instrument: {symbol}")
    return INSTRUMENTS[symbol]
