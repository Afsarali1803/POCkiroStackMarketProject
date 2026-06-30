# Noor Stock Scanner

A 30-day bullish ticker scanner built on **FastAPI + React (AWS Cloudscape)**. Scans US equities using Minervini Trend Template, Stine 30-Week Superstock, and Elder Weekly Impulse confluence — returns ranked BUY candidates with entry zone, stop, and targets.

---

## Quick Start

### Prerequisites
- Python 3.11+
- Node.js 18+
- A [Polygon.io](https://polygon.io) API key (works against the Massive REST API host too)

### Backend

```bash
cd backend
cp .env.example .env
# Edit .env and set POLYGON_TOKEN=your_key_here

pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

API docs available at: http://localhost:8000/docs

### Frontend

```bash
cd frontend
npm install
npm run dev
```

UI available at: http://localhost:3000

---

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/scan` | Run a full universe scan |
| GET | `/api/scan/{scan_id}` | Retrieve a prior scan by ID |
| GET | `/api/ticker/{symbol}` | Debug pipeline for one ticker |
| GET | `/api/health` | Health check |

### POST /api/scan — Example Body

```json
{
  "as_of": "2026-06-27",
  "top_n": 20,
  "min_score": 65,
  "max_per_sector": 3,
  "tickers": ["AAPL", "NVDA", "MSFT", "TSLA", "META"],
  "exclude": [],
  "request_id": "my-scan-001"
}
```

Leave `tickers` out to scan the full liquid universe (~500 stocks).

---

## Pipeline Summary

1. **Universe** — active US common stocks, $10+ price, $20M+ daily dollar volume
2. **Market Regime** — SPY EMA21 check; risk-off penalises all scores ×0.65
3. **Per-ticker** (parallel, concurrency-capped):
   - Hard filters H1–H5 (SMA200, 52w range, SMA50, earnings)
   - Stage 2 classification (institutional uptrend)
   - Pattern detection: VCP, Flat Base, Darvas, Tight Flag
   - Composite score (0–100): 40% volume + 30% structure + 20% pattern + 10% RS rank
   - Strategy confluence: Minervini (6/10) + Stine + Elder Weekly (need ≥2/3)
   - Extension/chase guardrail
   - Entry zone, ATR-floored stop, dual targets, position size hint
4. **Post-rank**: concentration cap, portfolio risk cap (12% total), screening hook (no-op default)

---

## Configuration

All thresholds live in `backend/app/config.py` — `ScoringConfig` class. No magic numbers in business logic. A `config_hash` is recorded on every scan for reproducibility.

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `POLYGON_TOKEN` | *(required)* | Polygon.io / Massive API key |
| `CONCURRENCY_LIMIT` | `5` | Max parallel API requests |
| `CACHE_DIR` | `.cache` | Local bar cache directory |
| `LOG_LEVEL` | `INFO` | Logging verbosity |

---

## Project Structure

```
backend/
  app/
    config.py          # All thresholds (single source of truth)
    models.py          # Pydantic schemas
    data_client.py     # Async Polygon/Massive API client
    indicators.py      # SMA, EMA, ATR, MACD, RS, RMV15, Elder
    pipeline/
      filters.py       # Hard filters H1-H5 + Stage 2
      patterns.py      # VCP, Flat Base, Darvas, Tight Flag
      scoring.py       # Composite + final ranking scores
      strategies.py    # Minervini, Stine, Elder Weekly
      guardrails.py    # Extension/chase + entry/stop/targets
      scanner.py       # Full pipeline orchestrator
    routers/
      scan.py          # FastAPI route handlers
  main.py

frontend/
  src/
    api/client.ts      # Typed API client
    pages/
      ScanPage.tsx     # Main scan UI
      TickerPage.tsx   # Per-ticker debug UI
    App.tsx            # Cloudscape AppLayout shell
```
