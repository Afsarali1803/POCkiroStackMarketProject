# Design — Afsar Stock Scanner

## Architecture Overview

```
┌─────────────────────────────────────────────────┐
│  React + Cloudscape Frontend  (port 3000)        │
│  ┌─────────────┐  ┌───────────────────────────┐  │
│  │  ScanPage   │  │     TickerPage (debug)    │  │
│  └──────┬──────┘  └────────────┬──────────────┘  │
└─────────┼───────────────────────┼─────────────────┘
          │ fetch /api/scan       │ fetch /api/ticker
          ▼                       ▼
┌─────────────────────────────────────────────────┐
│  FastAPI Backend  (port 8000)                    │
│  POST /api/scan ─► scanner.run_scan()            │
│  GET  /api/ticker/{sym} ─► per-ticker debug      │
│  GET  /api/health                                │
└──────────────────┬──────────────────────────────┘
                   │
        ┌──────────▼──────────┐
        │   Pipeline stages   │
        │  1. Regime (SPY)    │
        │  2. Universe build  │
        │  3. RS rank calc    │
        │  4. Per-ticker:     │
        │     Hard filters    │
        │     Stage 2         │
        │     Patterns        │
        │     Scoring         │
        │     Strategies      │
        │     Guardrails      │
        │  5. Post-rank caps  │
        └──────────┬──────────┘
                   │
        ┌──────────▼──────────┐
        │  Polygon/Massive API│
        │  + Local disk cache │
        └─────────────────────┘
```

---

## Backend Module Design

### `app/config.py`
Single source of truth for all thresholds. `ScoringConfig` dataclass holds every numeric constant. `get_config_hash()` produces a SHA-256 for reproducibility.

### `app/models.py`
Pydantic schemas: `ScanRequest`, `Candidate`, `ScanResult`, `TickerRejection`, `TickerDebugTrace`, plus all sub-models (`PatternResult`, `HardFilterResult`, `Stage2Result`, etc.).

### `app/data_client.py`
Async HTTP client wrapping Polygon/Massive REST API:
- `asyncio.Semaphore` for concurrency cap
- `tenacity` retry with exponential backoff (4 attempts, 2× multiplier)
- Disk cache keyed by `(ticker, from_date, to_date)`
- Separate functions: `fetch_daily_bars`, `fetch_active_tickers`, `fetch_grouped_daily`, `fetch_ticker_detail`, `fetch_upcoming_earnings`

### `app/indicators.py`
Pure pandas/numpy functions, no side effects:
- SMA (10, 20, 50, 150, 200), EMA (21d SPY, 13wk ticker)
- ATR(14) Wilder's method
- RVOL, vol_avg, RS line vs SPY
- RMV15 (rolling volatility percentile)
- MACD histogram (weekly 12/26/9)
- Elder Weekly Impulse color
- `compute_indicators()` returns a flat dict of latest values

### `app/pipeline/filters.py`
- `run_hard_filters()` → `HardFilterResult` (H1–H5)
- `run_stage2()` → `Stage2Result`
- Both accept `relaxed_mode` signal via caller (scanner bypasses exits)

### `app/pipeline/patterns.py`
Four detectors with explicit confidence formulas from spec:
- `detect_vcp()`, `detect_flat_base()`, `detect_darvas()`, `detect_tight_flag()`
- `detect_best_pattern()` returns highest-confidence (priority: VCP > Darvas > FlatBase > TightFlag)

### `app/pipeline/scoring.py`
- `compute_composite_score()` → `ScoreBreakdown` (0–100)
- `compute_final_score()` → float (weighted Minervini + RMV15 + RS + Elder)
- `signal_from_score()` → BUY / WATCH / AVOID

### `app/pipeline/strategies.py`
- `run_minervini()` → (trigger, pass_count, checks_dict)
- `run_stine()` → bool
- `run_elder()` → (trigger, color, points)
- `run_confluence()` → `StrategyResult` (requires ≥2/3)

### `app/pipeline/guardrails.py`
- `run_extension_check()` → `ExtensionResult` (severity, chasing, flags)
- `compute_entry_stop_targets()` → trade dict or `{reject_reason}`

### `app/pipeline/scanner.py`
Orchestrates the full pipeline:
1. `_compute_regime()` — SPY EMA21
2. `_build_universe()` — liquidity filter
3. `_compute_rs_ranks()` — 63d return percentile across universe
4. `_process_ticker()` — per-ticker pipeline with `relaxed_mode` support
5. `run_scan()` — batched parallel execution, regime overlay, caps, `failed_tickers` assembly

---

## Frontend Design

### Component Structure
```
App.tsx
├── TopNavigation (Cloudscape)
├── SideNavigation (Scanner / Ticker Lookup)
└── AppLayout
    ├── ScanPage.tsx
    │   ├── Scan Parameters form
    │   │   ├── As-of Date, Top N, Min Score, Max Per Sector
    │   │   ├── Ticker List, Exclude (Textarea)
    │   │   ├── Ignore Regime checkbox
    │   │   └── Relaxed Mode checkbox
    │   ├── Scan Summary (regime, universe size, counts)
    │   ├── Bullish Candidates table (with Failed Reason column)
    │   ├── Thesis panel (selected ticker detail)
    │   └── Rejected Tickers expandable table
    └── TickerPage.tsx
        ├── Symbol + As-of input
        ├── Hard Filters panel
        ├── Stage 2 panel
        ├── Pattern panel
        ├── Strategy Confluence panel
        ├── Score Breakdown panel
        ├── Extension panel
        └── Trade Setup panel
```

### Key UI Decisions
- **AWS Cloudscape** — professional, Amazon-style design system; no custom CSS needed
- **Vite proxy** — `/api/*` proxied to `localhost:8000` in dev; no CORS config needed in browser
- **Relaxed Mode** — forces `min_score=0`, `ignore_regime=true`, sends `relaxed_mode=true`; shows all tickers with failure reasons
- **Score bars** — inline visual bars coloured green/yellow/red by threshold

---

## Data Flow (POST /api/scan)

```
Frontend                    Backend
   │                           │
   ├─ POST /api/scan ──────────►│
   │   {tickers, min_score,    │
   │    relaxed_mode, ...}     │
   │                           ├─ Check dedup cache (request_id)
   │                           ├─ Fetch SPY bars → regime
   │                           ├─ Build/filter universe
   │                           ├─ Batch RS rank prefetch
   │                           ├─ For each ticker (batched, semaphore):
   │                           │   ├─ Fetch bars + earnings
   │                           │   ├─ Compute indicators
   │                           │   ├─ Hard filters (skip if relaxed)
   │                           │   ├─ Stage 2 (skip if relaxed)
   │                           │   ├─ Patterns
   │                           │   ├─ Composite score
   │                           │   ├─ Confluence (skip if relaxed)
   │                           │   ├─ Extension guardrail
   │                           │   └─ Entry/stop/targets
   │                           ├─ Apply regime overlay (skip if ignore_regime)
   │                           ├─ Sort, sector cap, portfolio cap
   │                           ├─ Build failed_tickers from traces
   │                           ├─ Persist to .cache/scans/{id}.json (UTF-8)
   │◄─ ScanResult JSON ────────┤
   │   {results, failed_tickers, ...}
```

---

## Caching Strategy

| Cache type | Key | TTL |
|---|---|---|
| Daily bars | `bars_{ticker}_{from}_{to}` | Immutable for closed dates |
| Universe | `tickers_active_{YYYYMMDD}` | Daily |
| Ticker detail | `detail_{ticker}` | Forever (sector doesn't change) |
| Grouped daily | `grouped_{date}` | Immutable |
| Earnings | `earnings_{ticker}_{from}_{to}` | Daily |
| Scan results | `.cache/scans/{scan_id}.json` | Forever |
