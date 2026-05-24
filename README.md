# Trading Intelligence & Research Platform

A web-based **research and analytics** platform that identifies high-probability
HOLD / BREAK / WAIT setups using order-flow-style logic, objective market
levels, and macro-event awareness. The system is **deterministic** — no machine
learning, no prediction. It only computes statistical edge from historical
behavior.

> Behaves like a *statistical market research engine* that identifies
> high-probability conditions for break or hold scenarios using order flow,
> structured levels, and macro context — **not** an auto-trader.

---

## Architecture

```
trading-intel/
├── backend/                     Python 3.11+ · FastAPI · pandas · numpy
│   ├── app/
│   │   ├── config.py            Instruments, params, costs
│   │   ├── data/                OHLCV + macro calendar ingestion + cache
│   │   ├── engines/             Levels, footprint, absorption, breakout,
│   │   │                        follow-through, scoring (strict formulas)
│   │   ├── backtest/            Deterministic backtester w/ execution costs
│   │   ├── optimize/            Per-instrument grid search + walk-forward
│   │   ├── api/                 FastAPI endpoints
│   │   └── main.py              FastAPI entrypoint
│   ├── scripts/                 Batch runners: backtest / optimize / precompute
│   └── results/                 Generated artifacts (JSON, parquet)
└── frontend/                    Next.js 14 · TypeScript · Tailwind · Recharts
    └── src/
        ├── app/                 Dashboard / instrument / analytics pages
        └── components/          Signal · Chart · Footprint · News · Perf
```

## Instruments

Forex: `EURUSD`, `GBPUSD`, `USDJPY`, `USDCAD`, `AUDUSD`
Metals: `XAUUSD` (Gold), `XAGUSD` (Silver)
Indices: `NAS100`
Commodities: `BRENT`, `WTI`

Each instrument is optimized **independently** and produces its own performance
report.

## Engines (strict formulas — do not change)

| Engine | Formula / rule |
|---|---|
| Delta spike | `abs(delta) >= delta_mult * avg_delta_20` |
| Volume spike | `volume >= vol_mult * avg_volume_20` |
| Imbalance | `ask/bid >= imb_ratio` OR `bid/ask >= imb_ratio` |
| Stacked imbalance | `>= 3 consecutive same-direction imbalances` |
| Resistance absorption | aggressive buyers (+delta) but price fails to break level |
| Support absorption | aggressive sellers (-delta) but price fails to break level |
| Valid breakout | level break + delta spike (aligned) + vol spike + stacked imb + close beyond |
| Valid follow-through | price holds 2 candles, retracement ≤ 50 %, delta aligned, vol ≥ 70 % |

### Scoring

| Feature | Score |
|---|---|
| Major level (PDH/PDL) | +3 |
| Session active | +2 |
| Delta spike | +2 |
| Volume spike | +2 |
| Imbalance stack | +2 |
| Compression present | +2 |
| No news conflict | +1 |

**Trade only if score ≥ 8.**

## Backtest

- Starting capital: **$10,000**
- Time range: 24 months (≥ 18 month requirement)
- Execution: spread + commission + slippage per instrument
- Validation: **70 % in-sample / 30 % out-of-sample + walk-forward**
- Metrics: win rate, avg RR, profit factor, max drawdown, expectancy,
  trade frequency, equity curve

## Optimization

Grid search per instrument over allowed parameter ranges:

- `delta_mult`: 1.2 → 2.5
- `vol_mult`: 1.2 → 2.5
- `imb_ratio`: 2 → 5
- compression sensitivity
- session filters

Best configuration selected on **stability + profit factor + drawdown control +
regime consistency**.

## Running

### Backend (Python ≥ 3.11)

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1. Ingest data + run optimization for all instruments
python -m scripts.run_optimization

# 2. Run full backtest using best configs and write reports
python -m scripts.run_backtest

# 3. Pre-compute latest signals for the UI
python -m scripts.precompute_signals

# 4. Serve API
uvicorn app.main:app --reload --port 8000
```

### Frontend (Node ≥ 20)

```bash
cd frontend
npm install
NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev
```

Open <http://localhost:3000>.

## Non-negotiable principles

- No ML models, no prediction language
- No subjective S/R interpretation
- All rules deterministic, measurable, and testable
- Prefer fewer high-quality trades over frequency

## Data sources & limitations

- OHLCV: free providers (yfinance / Stooq).
- True tick-level bid/ask delta requires a paid feed. When unavailable, the
  system computes a **transparent candle-based delta proxy** (close vs. range
  weighted by volume) and clearly labels values as proxy data. The same proxy
  is used in backtest and live mode so results stay consistent.
- Macro calendar: free feeds with cached fallback.
