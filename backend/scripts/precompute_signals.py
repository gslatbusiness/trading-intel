"""Pre-compute latest live signals for the UI so the dashboard renders
instantly without recomputing on every request."""
from __future__ import annotations

import json
import logging
from dataclasses import asdict
from pathlib import Path

from app.api.routes import _params_for  # type: ignore[attr-defined]
from app.config import INSTRUMENTS
from app.data.calendar import bias_score, in_news_window
from app.data.ingest import load_ohlcv
from app.engines.levels import latest_levels
from app.engines.pipeline import annotate_frame

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("signals")

RESULTS_DIR = Path(__file__).resolve().parents[1] / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT = RESULTS_DIR / "signals.json"


def main() -> None:
    out: dict = {}
    for symbol in INSTRUMENTS:
        params = _params_for(symbol)
        df = load_ohlcv(symbol, interval="1h").tail(400)
        if df.empty:
            continue
        annotated = annotate_frame(df, symbol, params)
        last = annotated.iloc[-1]
        ts = annotated.index[-1]
        out[symbol] = {
            "ts": ts.isoformat(),
            "price": float(last["close"]),
            "setup": str(last["setup"]),
            "direction": int(last["direction"]),
            "score": int(last["score"]),
            "threshold": int(params.score_threshold),
            "reason": str(last["reason"]),
            "macro_bias": bias_score(symbol),
            "in_news_window": in_news_window(ts, symbol),
            "levels": asdict(latest_levels(annotated)),
        }
        log.info("[%s] %s score=%d", symbol, out[symbol]["setup"], out[symbol]["score"])
    OUTPUT.write_text(json.dumps(out, indent=2, default=str))


if __name__ == "__main__":
    main()
