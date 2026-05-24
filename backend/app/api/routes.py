"""FastAPI routes — read precomputed artifacts and serve live signals."""
from __future__ import annotations

import json
import logging
from dataclasses import asdict
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, HTTPException

from app.config import (
    DEFAULT_PARAMS,
    INSTRUMENTS,
    STARTING_CAPITAL,
    StrategyParams,
    get_instrument,
)
from app.data.calendar import bias_score, in_news_window, upcoming
from app.data.ingest import freshness, load_ohlcv
from app.engines.levels import latest_levels
from app.engines.pipeline import annotate_frame

log = logging.getLogger(__name__)

ROUTER = APIRouter()
RESULTS_DIR = Path(__file__).resolve().parents[2] / "results"


def _load_results(name: str) -> dict | None:
    p = RESULTS_DIR / f"{name}.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text())
    except Exception as exc:  # pragma: no cover
        log.warning("Failed to load %s: %s", p, exc)
        return None


def _params_for(symbol: str) -> StrategyParams:
    """Best params from optimization artifact, falling back to defaults."""
    opt = _load_results("optimization") or {}
    if symbol in opt and "best_params" in opt[symbol]:
        bp = opt[symbol]["best_params"]
        return StrategyParams(**{k: bp[k] for k in bp if k in StrategyParams.__dataclass_fields__})
    return DEFAULT_PARAMS


@ROUTER.get("/instruments")
def list_instruments() -> list[dict]:
    out = []
    for cfg in INSTRUMENTS.values():
        out.append({
            "symbol": cfg.symbol,
            "display_name": cfg.display_name,
            "asset_class": cfg.asset_class,
            "sessions": list(cfg.sessions),
            "freshness": freshness(cfg.symbol, "1h"),
        })
    return out


@ROUTER.get("/signal/{symbol}")
def get_signal(symbol: str) -> dict:
    if symbol not in INSTRUMENTS:
        raise HTTPException(status_code=404, detail=f"Unknown instrument {symbol}")
    cfg = get_instrument(symbol)
    params = _params_for(symbol)
    df = load_ohlcv(symbol, interval="1h")
    if df.empty:
        return {"symbol": symbol, "status": "no-data"}

    annotated = annotate_frame(df.tail(400), symbol, params)
    last = annotated.iloc[-1]
    ts = annotated.index[-1]
    levels = latest_levels(annotated)

    return {
        "symbol": symbol,
        "display_name": cfg.display_name,
        "ts": ts.isoformat(),
        "price": float(last["close"]),
        "setup": str(last["setup"]),
        "direction": int(last["direction"]),
        "score": int(last["score"]),
        "threshold": int(params.score_threshold),
        "reason": str(last["reason"]),
        "components": {
            "delta_spike": bool(last["delta_spike"]),
            "vol_spike": bool(last["vol_spike"]),
            "stacked_imb": bool(last["stacked_imb"]),
            "compression": bool(last["compression"]),
            "breakout_up": bool(last["breakout_up"]),
            "breakout_dn": bool(last["breakout_dn"]),
            "absorption_up": bool(last["absorption_up"]),
            "absorption_dn": bool(last["absorption_dn"]),
            "follow_through_up": bool(last["follow_through_up"]),
            "follow_through_dn": bool(last["follow_through_dn"]),
            "level_is_major": bool(last["level_is_major"]),
            "level_name": str(last["level_name"] or ""),
            "level_value": (None if pd.isna(last["level_value"]) else float(last["level_value"])),
        },
        "macro": {
            "bias_score": bias_score(symbol),
            "news_window": in_news_window(ts, symbol),
        },
        "levels": asdict(levels),
        "params": asdict(params),
    }


@ROUTER.get("/chart/{symbol}")
def get_chart(symbol: str, bars: int = 300) -> dict:
    if symbol not in INSTRUMENTS:
        raise HTTPException(status_code=404, detail=f"Unknown instrument {symbol}")
    params = _params_for(symbol)
    df = load_ohlcv(symbol, interval="1h").tail(bars)
    if df.empty:
        return {"symbol": symbol, "candles": [], "levels": []}

    annotated = annotate_frame(df, symbol, params)
    candles = []
    for ts, row in annotated.iterrows():
        candles.append({
            "ts": ts.isoformat(),
            "o": float(row["open"]),
            "h": float(row["high"]),
            "l": float(row["low"]),
            "c": float(row["close"]),
            "v": float(row["volume"]),
            "delta": float(row["delta"]) if not pd.isna(row["delta"]) else 0.0,
            "setup": str(row["setup"]),
            "direction": int(row["direction"]),
            "score": int(row["score"]),
            "absorption_up": bool(row["absorption_up"]),
            "absorption_dn": bool(row["absorption_dn"]),
            "breakout_up": bool(row["breakout_up"]),
            "breakout_dn": bool(row["breakout_dn"]),
        })
    levels = latest_levels(annotated)
    return {
        "symbol": symbol,
        "candles": candles,
        "levels": asdict(levels),
    }


@ROUTER.get("/footprint/{symbol}")
def get_footprint(symbol: str, bars: int = 60) -> dict:
    if symbol not in INSTRUMENTS:
        raise HTTPException(status_code=404, detail=f"Unknown instrument {symbol}")
    params = _params_for(symbol)
    df = load_ohlcv(symbol, interval="1h").tail(bars)
    if df.empty:
        return {"symbol": symbol, "rows": []}
    annotated = annotate_frame(df, symbol, params)
    rows = []
    for ts, row in annotated.iterrows():
        rows.append({
            "ts": ts.isoformat(),
            "delta": float(row["delta"]) if not pd.isna(row["delta"]) else 0.0,
            "ask_vol": float(row["ask_vol"]) if not pd.isna(row["ask_vol"]) else 0.0,
            "bid_vol": float(row["bid_vol"]) if not pd.isna(row["bid_vol"]) else 0.0,
            "delta_spike": bool(row["delta_spike"]),
            "vol_spike": bool(row["vol_spike"]),
            "imbalance": bool(row["imbalance"]),
            "stacked_imb": bool(row["stacked_imb"]),
            "absorption_up": bool(row["absorption_up"]),
            "absorption_dn": bool(row["absorption_dn"]),
        })
    return {"symbol": symbol, "rows": rows}


@ROUTER.get("/calendar")
def get_calendar(limit: int = 50) -> dict:
    return {"events": upcoming(limit=limit)}


@ROUTER.get("/performance")
def get_performance() -> dict:
    res = _load_results("backtest")
    if not res:
        return {"results": {}, "starting_capital": STARTING_CAPITAL}
    return {"results": res, "starting_capital": STARTING_CAPITAL}


@ROUTER.get("/performance/{symbol}")
def get_performance_one(symbol: str) -> dict:
    if symbol not in INSTRUMENTS:
        raise HTTPException(status_code=404, detail=f"Unknown instrument {symbol}")
    res = _load_results("backtest") or {}
    return res.get(symbol, {"trades": [], "metrics": {}})


@ROUTER.get("/optimization/{symbol}")
def get_optimization(symbol: str) -> dict:
    if symbol not in INSTRUMENTS:
        raise HTTPException(status_code=404, detail=f"Unknown instrument {symbol}")
    res = _load_results("optimization") or {}
    return res.get(symbol, {})


@ROUTER.get("/health")
def health() -> dict:
    return {"status": "ok", "version": "0.1.0"}
