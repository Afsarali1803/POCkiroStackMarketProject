# Tasks — Afsar Stock Scanner

## Status Key
- [x] Completed
- [ ] Pending / Future

---

## Phase 1 — Backend Foundation

- [x] 1.1 Project scaffold (backend/ + frontend/ directories)
- [x] 1.2 `config.py` — all thresholds in `ScoringConfig`, `get_config_hash()`
- [x] 1.3 `models.py` — Pydantic schemas for all request/response types
- [x] 1.4 `data_client.py` — async Polygon client, retry, semaphore, disk cache
- [x] 1.5 `indicators.py` — SMA, EMA, ATR, RVOL, RS, RMV15, MACD, Elder Weekly
- [x] 1.6 `pipeline/filters.py` — hard filters H1–H5, Stage 2 classification
- [x] 1.7 `pipeline/patterns.py` — VCP, Flat Base, Darvas, Tight Flag detectors
- [x] 1.8 `pipeline/scoring.py` — composite score + final ranking score
- [x] 1.9 `pipeline/strategies.py` — Minervini, Stine, Elder Weekly confluence
- [x] 1.10 `pipeline/guardrails.py` — extension/chase check, entry/stop/targets
- [x] 1.11 `pipeline/scanner.py` — full orchestrator, batched parallel, regime overlay
- [x] 1.12 `routers/scan.py` — POST /scan, GET /scan/{id}, GET /ticker/{sym}, GET /health
- [x] 1.13 `main.py` — FastAPI app, CORS, router mount

## Phase 2 — Frontend

- [x] 2.1 Vite + React + TypeScript scaffold
- [x] 2.2 AWS Cloudscape Design System integration
- [x] 2.3 `api/client.ts` — typed fetch wrapper for all endpoints
- [x] 2.4 `App.tsx` — AppLayout + TopNavigation + SideNavigation
- [x] 2.5 `ScanPage.tsx` — parameters form, results table, summary panel, thesis panel
- [x] 2.6 `TickerPage.tsx` — full per-ticker debug view

## Phase 3 — Debug / Relaxed Mode

- [x] 3.1 `ignore_regime` flag — skip regime score penalty, show regime indicator
- [x] 3.2 `relaxed_mode` flag — bypass hard filter / Stage 2 / confluence exit gates
- [x] 3.3 `failed_reason` field on `Candidate` — accumulated failure messages
- [x] 3.4 `TickerRejection` model + `failed_tickers` in `ScanResult`
- [x] 3.5 Rejected Tickers expandable table in ScanPage (Symbol, Score, Minervini, Stine, Elder, RS, Failed Reason)
- [x] 3.6 Failed Reason column in main Candidates table
- [x] 3.7 Stage badge shows "Relaxed" when gates were bypassed

## Phase 4 — Resilience & Bug Fixes

- [x] 4.1 Rate limit fix — RS rank prefetch respects semaphore (batched, not all-at-once)
- [x] 4.2 Better 429 handling — 4 retries, 2× backoff, retryable on 5xx too
- [x] 4.3 Per-ticker error isolation — failures increment counter, don't abort scan
- [x] 4.4 Unicode fix — persist scan JSON with `encoding="utf-8"` (Windows cp1252 issue)
- [x] 4.5 pandas 2.2.3 + numpy 2.1 — pre-built wheels for Python 3.13 (no MSVC needed)

## Phase 5 — Pending (v2)

- [ ] 5.1 Sector enrichment via Polygon ticker detail (currently "Unknown" for user-supplied tickers)
- [ ] 5.2 Backtest mode — point-in-time universe reconstruction
- [ ] 5.3 Slippage / transaction cost modeling
- [ ] 5.4 Trailing-stop and time-stop exit rules
- [ ] 5.5 Auto-tuned composite weights via backtest harness
- [ ] 5.6 EPS growth check (Minervini check C10) — wire to financials API
- [ ] 5.7 Reg SHO / halt filter — wire to Polygon snapshot API
- [ ] 5.8 Halal / ESG screening hook — implement `screening_filter()`
- [ ] 5.9 Walk-forward parameter validation
- [ ] 5.10 WebSocket live progress updates during long scans
- [ ] 5.11 Docker / deployment packaging
