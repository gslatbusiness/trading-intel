"""OHLCV ingestion with Parquet caching.

The platform supports multiple resolutions. yfinance limits intraday history
to ~730 days at 1h, ~60 days at 1m, etc., so we default to **1h** for the 24-
month backtest. Daily bars are pulled separately for level computation
(previous-day high/low / weekly H/L).
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

import pandas as pd
import requests

from app.config import INSTRUMENTS, InstrumentConfig

log = logging.getLogger(__name__)

CACHE_DIR = Path(__file__).parent / "cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

Interval = Literal["1h", "1d"]
_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0 Safari/537.36"
)
_DEFAULT_HEADERS = {"User-Agent": _UA, "Accept": "*/*"}

# Once Yahoo has rate-limited us in a process, skip the expensive retry loop
# for subsequent symbols — synthetic fallback is used uniformly.
_YAHOO_BLOCKED: bool = False


def _cache_path(symbol: str, interval: Interval) -> Path:
    return CACHE_DIR / f"{symbol}_{interval}.parquet"


def _yahoo_range_param(interval: Interval, period_days: int) -> str:
    """Map a requested lookback to Yahoo's `range` query (more reliable than
    period1/period2 high-volume calls which often hit rate limits)."""
    if interval == "1h":
        if period_days <= 30:
            return "1mo"
        if period_days <= 90:
            return "3mo"
        if period_days <= 180:
            return "6mo"
        if period_days <= 365:
            return "1y"
        return "2y"
    if period_days <= 365:
        return "1y"
    if period_days <= 730:
        return "2y"
    if period_days <= 1825:
        return "5y"
    return "10y"


def _yahoo_chart_json(yf_symbol: str, interval: Interval, period_days: int) -> pd.DataFrame:
    """Direct call to Yahoo Finance's public chart endpoint (no yfinance crumb
    flakiness). Returns OHLCV indexed by UTC timestamp."""
    global _YAHOO_BLOCKED
    if _YAHOO_BLOCKED:
        return pd.DataFrame()

    yf_int = "1h" if interval == "1h" else "1d"
    rng = _yahoo_range_param(interval, period_days)
    url = "https://query1.finance.yahoo.com/v8/finance/chart/" + yf_symbol
    params = {"range": rng, "interval": yf_int, "events": "history"}
    last_exc: Exception | None = None
    data = None
    # Single quick probe + a couple of short retries; if the IP is throttled we
    # short-circuit subsequent calls in the same process.
    for attempt in range(3):
        try:
            r = requests.get(url, params=params, headers=_DEFAULT_HEADERS, timeout=15)
            if r.status_code == 429:
                backoff = 3 + attempt * 3
                log.info("Yahoo 429 for %s, backing off %ds (attempt %d)",
                         yf_symbol, backoff, attempt + 1)
                time.sleep(backoff)
                last_exc = Exception("429 rate limited")
                continue
            r.raise_for_status()
            data = r.json()
            break
        except Exception as exc:  # pragma: no cover
            last_exc = exc
            time.sleep(1 + attempt)
    if data is None:
        log.warning("Yahoo chart failed for %s: %s", yf_symbol, last_exc)
        if isinstance(last_exc, Exception) and "429" in str(last_exc):
            _YAHOO_BLOCKED = True
            log.warning("Yahoo rate-limited this IP — disabling further Yahoo "
                        "calls for this process and using synthetic fallback.")
        return pd.DataFrame()

    result = (data.get("chart") or {}).get("result") or []
    if not result:
        return pd.DataFrame()
    res = result[0]
    ts = res.get("timestamp") or []
    quote = ((res.get("indicators") or {}).get("quote") or [{}])[0]
    if not ts or not quote:
        return pd.DataFrame()

    df = pd.DataFrame(
        {
            "open": quote.get("open"),
            "high": quote.get("high"),
            "low": quote.get("low"),
            "close": quote.get("close"),
            "volume": quote.get("volume"),
        },
        index=pd.to_datetime(ts, unit="s", utc=True),
    )
    df.index.name = "ts"
    df = df.dropna(subset=["open", "high", "low", "close"]).copy()
    df["volume"] = df["volume"].fillna(0.0).astype("float64")
    return df


def _yf_download(yf_symbol: str, interval: Interval, period_days: int) -> pd.DataFrame:
    """Pull OHLCV — try the direct Yahoo HTTP endpoint first (UA-friendly),
    then fall back to yfinance."""
    df = _yahoo_chart_json(yf_symbol, interval, period_days)
    if not df.empty:
        return df
    if _YAHOO_BLOCKED:
        # yfinance hits the same hosts; don't waste cycles.
        return pd.DataFrame()

    try:
        import yfinance as yf

        sess = requests.Session()
        sess.headers.update(_DEFAULT_HEADERS)
        period = f"{period_days}d"
        df = yf.download(
            yf_symbol,
            period=period,
            interval=interval,
            auto_adjust=False,
            progress=False,
            threads=False,
            session=sess,
        )
    except Exception as exc:  # pragma: no cover
        log.warning("yfinance fallback failed for %s: %s", yf_symbol, exc)
        return pd.DataFrame()

    if df is None or df.empty:
        return pd.DataFrame()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = [c[0] if isinstance(c, tuple) else c for c in df.columns]
    df = df.rename(columns=str.lower)
    df = df[["open", "high", "low", "close", "volume"]].copy()
    df.index = pd.to_datetime(df.index, utc=True)
    df.index.name = "ts"
    return df


def _synthetic_series(symbol: str, interval: Interval, period_days: int) -> pd.DataFrame:
    """Deterministic synthetic OHLCV used as offline fallback when network/data
    providers are unavailable. Built from a seeded random walk anchored to a
    realistic starting price per instrument so the engines and backtester have
    a believable surface to operate on. Marked clearly via metadata column.
    """
    import numpy as np

    anchors = {
        "EURUSD": 1.0850, "GBPUSD": 1.2600, "USDJPY": 150.20, "USDCAD": 1.3500,
        "AUDUSD": 0.6600, "XAUUSD": 2050.0, "XAGUSD": 24.0, "NAS100": 18000.0,
        "BRENT": 82.0, "WTI": 78.0,
    }
    start_price = anchors.get(symbol, 100.0)
    vol = max(start_price * 0.0008, 1e-4)

    freq = "1h" if interval == "1h" else "1d"
    end = pd.Timestamp.utcnow().floor(freq)
    periods = period_days * (24 if interval == "1h" else 1)
    idx = pd.date_range(end=end, periods=periods, freq=freq, tz="UTC")

    rng = np.random.default_rng(seed=hash(symbol) % (2**32))
    # mean-reverting random walk with mild trend regimes
    rets = rng.normal(0.0, vol / start_price, size=periods)
    trend_periods = max(1, periods // 8)
    trends = np.repeat(rng.normal(0.0, vol / start_price * 0.5, size=8), trend_periods)
    trends = np.resize(trends, periods)
    rets = rets + trends
    close = start_price * np.exp(np.cumsum(rets))

    # candle bodies + wicks
    open_ = np.concatenate([[start_price], close[:-1]])
    body = close - open_
    wick = rng.uniform(0.2, 1.5, size=periods) * np.abs(body)
    high = np.maximum(open_, close) + wick * rng.uniform(0.3, 1.0, size=periods)
    low = np.minimum(open_, close) - wick * rng.uniform(0.3, 1.0, size=periods)
    volume = rng.lognormal(mean=10.0, sigma=0.7, size=periods).astype("float64")

    df = pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": volume},
        index=idx,
    )
    df.index.name = "ts"
    return df


def _source_path(symbol: str, interval: Interval) -> Path:
    return CACHE_DIR / f"{symbol}_{interval}.source"


def _set_source(symbol: str, interval: Interval, source: str) -> None:
    _source_path(symbol, interval).write_text(source)


def _get_source(symbol: str, interval: Interval) -> str:
    p = _source_path(symbol, interval)
    return p.read_text().strip() if p.exists() else "unknown"


def load_ohlcv(
    symbol: str,
    interval: Interval = "1h",
    period_days: int | None = None,
    use_cache: bool = True,
    allow_synthetic_fallback: bool = True,
    min_delay_between_calls: float = 1.5,
) -> pd.DataFrame:
    """Return OHLCV for a symbol. Cached on disk as parquet."""
    cfg: InstrumentConfig = INSTRUMENTS[symbol]
    if period_days is None:
        period_days = 720 if interval == "1h" else 1000

    path = _cache_path(symbol, interval)
    if use_cache and path.exists():
        try:
            df = pd.read_parquet(path)
            df.index = pd.to_datetime(df.index, utc=True)
            if not df.empty:
                return df
        except Exception as exc:  # pragma: no cover
            log.warning("Failed to read cache %s: %s", path, exc)

    if min_delay_between_calls > 0:
        time.sleep(min_delay_between_calls)

    df = pd.DataFrame()
    try:
        df = _yf_download(cfg.yf_symbol, interval, period_days)
    except Exception as exc:  # pragma: no cover
        log.warning("yfinance failed for %s: %s", cfg.yf_symbol, exc)

    source = "yahoo"
    if df.empty and allow_synthetic_fallback:
        log.warning(
            "No live data for %s — falling back to synthetic series. Mark results "
            "as illustrative.",
            symbol,
        )
        df = _synthetic_series(symbol, interval, period_days)
        source = "synthetic"

    if not df.empty:
        df.to_parquet(path)
        _set_source(symbol, interval, source)
    return df


def freshness(symbol: str, interval: Interval = "1h") -> dict[str, str | int | bool]:
    """Quick metadata for the UI."""
    path = _cache_path(symbol, interval)
    if not path.exists():
        return {"cached": False, "rows": 0, "last": "", "first": "", "source": "unknown"}
    df = pd.read_parquet(path)
    return {
        "cached": True,
        "rows": int(len(df)),
        "first": df.index.min().isoformat() if len(df) else "",
        "last": df.index.max().isoformat() if len(df) else "",
        "source": _get_source(symbol, interval),
    }


def load_all(interval: Interval = "1h", period_days: int | None = None) -> dict[str, pd.DataFrame]:
    return {sym: load_ohlcv(sym, interval, period_days) for sym in INSTRUMENTS}


def now_utc() -> datetime:
    return datetime.now(tz=timezone.utc)


def trim_to_lookback(df: pd.DataFrame, months: int) -> pd.DataFrame:
    if df.empty:
        return df
    cutoff = now_utc() - timedelta(days=int(months * 30.5))
    return df[df.index >= pd.Timestamp(cutoff)]
