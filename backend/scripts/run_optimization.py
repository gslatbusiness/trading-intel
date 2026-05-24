"""Run grid optimization across all instruments and persist results."""
from __future__ import annotations

import json
import logging
import time
from dataclasses import asdict
from pathlib import Path

from app.config import DEFAULT_LOOKBACK_MONTHS, INSTRUMENTS
from app.data.ingest import load_ohlcv, trim_to_lookback
from app.optimize.grid import optimize_instrument

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("optimize")

RESULTS_DIR = Path(__file__).resolve().parents[1] / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT = RESULTS_DIR / "optimization.json"


def main(max_configs: int | None = None) -> None:
    summary: dict = {}
    for symbol in INSTRUMENTS:
        t0 = time.time()
        log.info("Optimizing %s ...", symbol)
        df = load_ohlcv(symbol, interval="1h")
        df = trim_to_lookback(df, DEFAULT_LOOKBACK_MONTHS)
        if df.empty:
            log.warning("No data for %s, skipping", symbol)
            continue
        result = optimize_instrument(symbol, df, max_configs=max_configs, verbose=True)
        summary[symbol] = asdict(result)
        log.info("  -> %s done (%.1fs). best score %.3f, trades IS=%s OOS=%s",
                 symbol, time.time() - t0, result.best_score,
                 result.in_sample.get("trades"), result.out_of_sample.get("trades"))

    OUTPUT.write_text(json.dumps(summary, indent=2, default=str))
    log.info("Wrote %s", OUTPUT)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-configs", type=int, default=None,
                        help="cap on grid combos per instrument (for fast runs)")
    args = parser.parse_args()
    main(max_configs=args.max_configs)
