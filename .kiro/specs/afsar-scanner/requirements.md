# Requirements — Afsar Stock Scanner

## Overview
A web application that scans a list of US equities and returns the most bullish tickers for the next 30 trading days, based on technical analysis rules.

---

## Functional Requirements

### FR-1: Ticker Scanning
- The system SHALL accept a user-provided list of tickers (comma or space separated).
- The system SHALL scan the full liquid US equity universe when no ticker list is provided.
- The system SHALL return the top N bullish candidates ranked by final score.

### FR-2: Technical Analysis Pipeline
- The system SHALL apply hard filters: H1 (above SMA200), H2 (≥50% above 52w low), H3 (≤35% below 52w high), H4 (no close below SMA50 in last 5 sessions), H5 (no earnings within 10 trading days).
- The system SHALL classify each ticker as Stage 2 (institutional uptrend) before scoring.
- The system SHALL detect chart patterns: VCP, Flat Base, Darvas Box, Tight Flag.
- The system SHALL compute a composite score (0–100): 40% volume + 30% structure + 20% pattern + 10% RS rank.
- The system SHALL evaluate strategy confluence: Minervini Trend Template, Stine 30-Week Superstock, Elder Weekly Impulse (requires ≥2 of 3).

### FR-3: Market Regime
- The system SHALL compute SPY EMA21 to determine market regime (risk_on / risk_off).
- The system SHALL apply a 0.65× score multiplier in risk_off regime.
- The system SHALL allow the user to ignore the regime penalty for testing purposes.

### FR-4: Trade Setup
- The system SHALL compute an entry zone (pivot + 0.1% to pivot × 1.02).
- The system SHALL compute a stop loss (max of pattern low vs ATR floor).
- The system SHALL compute targets T1 (1× base height) and T2 (1.5× base height).
- The system SHALL compute a position size hint sized to 1% account risk.
- The system SHALL enforce a portfolio cap of 12% total position hint.

### FR-5: Output
- The system SHALL return a ranked JSON list with: symbol, signal, scores, pattern, strategies, entry zone, stop, targets, position size, thesis.
- The system SHALL include a `failed_reason` for each ticker in relaxed mode.
- The system SHALL return a `failed_tickers` list showing why each ticker was rejected.

### FR-6: Relaxed / Debug Mode
- The system SHALL provide a relaxed mode that bypasses hard filters, Stage 2, and confluence gates.
- In relaxed mode, the system SHALL return ALL tickers ranked by score with failure reasons.
- In relaxed mode, min_score SHALL be forced to 0.

### FR-7: API Endpoints
- `POST /api/scan` — run a scan with configurable parameters.
- `GET /api/scan/{scan_id}` — retrieve a prior scan result.
- `GET /api/ticker/{symbol}` — run the pipeline on a single ticker with full debug output.
- `GET /api/health` — health check returning current as_of date.

---

## Non-Functional Requirements

### NFR-1: Performance
- Full scan over ~500 tickers SHALL complete within 120s on cold cache, 60s warm.
- The system SHALL cache daily bars locally to avoid redundant API calls.

### NFR-2: Reliability
- The system SHALL retry failed API calls up to 4 times with exponential backoff.
- Individual ticker failures SHALL not abort the full scan.
- If >20% of universe fails, the system SHALL return a 502 with partial results flag.

### NFR-3: Reproducibility
- Every scan SHALL record a `config_hash` (SHA-256 of scoring config).
- Re-running the same `(as_of, config_hash, universe)` SHALL produce identical scores.

### NFR-4: Security
- The API key SHALL be read from environment variable `POLYGON_TOKEN`.
- No secrets SHALL be committed to source control.

### NFR-5: No Look-Ahead
- All indicators and rules SHALL use only bars with `bar_date ≤ as_of`.
