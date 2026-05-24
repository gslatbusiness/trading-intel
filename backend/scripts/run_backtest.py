"""Run full backtest per instrument using the best parameters from
optimization (if available) or defaults. Persist trades + equity + metrics."""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

import pandas as pd

from app.backtest.engine import run as run_backtest
from app.config import (
    DEFAULT_LOOKBACK_MONTHS,
    DEFAULT_PARAMS,
    INSTRUMENTS,
    STARTING_CAPITAL,
    StrategyParams,
)
from app.data.ingest import load_ohlcv, trim_to_lookback
from app.engines.pipeline import annotate_frame

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("backtest")

RESULTS_DIR = Path(__file__).resolve().parents[1] / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)
OPT_FILE = RESULTS_DIR / "optimization.json"
OUTPUT = RESULTS_DIR / "backtest.json"


def _params_for(symbol: str) -> StrategyParams:
    if not OPT_FILE.exists():
        return DEFAULT_PARAMS
    try:
        opt = json.loads(OPT_FILE.read_text())
    except Exception:  # pragma: no cover
        return DEFAULT_PARAMS
    inst = opt.get(symbol, {})
    bp = inst.get("best_params") if inst else None
    if not bp:
        return DEFAULT_PARAMS
    return StrategyParams(**{k: bp[k] for k in bp if k in StrategyParams.__dataclass_fields__})


def main() -> None:
    out: dict = {}
    for symbol, cfg in INSTRUMENTS.items():
        t0 = time.time()
        params = _params_for(symbol)
        df = trim_to_lookback(load_ohlcv(symbol, interval="1h"), DEFAULT_LOOKBACK_MONTHS)
        if df.empty:
            log.warning("No data for %s", symbol)
            continue
        annotated = annotate_frame(df, symbol, params)
        trades, eq, metrics = run_backtest(annotated, cfg, params, STARTING_CAPITAL)

        trades_payload = []
        if not trades.empty:
            for _, t in trades.iterrows():
                trades_payload.append({
                    "entry_ts": pd.Timestamp(t["entry_ts"]).isoformat(),
                    "exit_ts": pd.Timestamp(t["exit_ts"]).isoformat(),
                    "direction": int(t["direction"]),
                    "setup": str(t["setup"]),
                    "score": int(t["score"]),
                    "entry": float(t["entry"]),
                    "exit": float(t["exit"]),
                    "stop": float(t["stop"]),
                    "take": float(t["take"]),
                    "units": float(t["units"]),
                    "pnl": float(t["pnl"]),
                    "pnl_pct": float(t["pnl_pct_of_equity"]),
                    "bars_held": int(t["bars_held"]),
                    "outcome": str(t["outcome"]),
                })
        equity_payload = [{"ts": ts.isoformat(), "equity": float(v)} for ts, v in eq.items()]
        # Downsample equity curve for transport (every 4h)
        equity_payload = equity_payload[::4]

        out[symbol] = {
            "metrics": metrics.to_dict(),
            "trades": trades_payload,
            "equity_curve": equity_payload,
            "params_used": params.__dict__,
        }
        log.info("[%s] trades=%d return%%=%.2f PF=%.2f maxDD%%=%.2f (%.1fs)",
                 symbol, metrics.trades, metrics.return_pct, metrics.profit_factor,
                 metrics.max_drawdown_pct, time.time() - t0)

    OUTPUT.write_text(json.dumps(out, indent=2, default=str))
    log.info("Wrote %s", OUTPUT)


if __name__ == "__main__":
    main()
