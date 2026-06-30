# Product Overview

**POCkiroStackMarketProject** is a proof-of-concept (POC) application in the stock/financial market domain, built under the Inceptz-Noor initiative.

## Purpose

This project serves as a POC to explore and validate ideas around a market or stock-related product. As the project matures, this document should be updated with:

- The specific problem being solved
- Target users / personas
- Core features and value proposition
- Any domain-specific business rules (e.g., trading logic, market data handling)

## Core Features

- **Scan Universe**: POST /api/scan — runs the full pipeline across all liquid US equities (or a user-supplied ticker list) and returns ranked bullish candidates
- **Ticker Lookup**: GET /api/ticker/{symbol} — exposes every intermediate signal for a single ticker (debug-level detail)
- **Market Regime Overlay**: SPY EMA21 regime check; risk-off multiplies all scores by 0.65
- **Pattern Detection**: VCP, Flat Base, Darvas Box, Tight Flag with confidence scoring
- **Strategy Confluence**: Minervini Trend Template (6/10), Stine 30-Week Superstock, Elder Weekly Impulse — requires ≥2/3
- **Entry/Stop/Target**: Pivot-based entry zone, ATR-floored stop, dual targets, 1%-account risk position sizing
- **Frontend UI**: React + AWS Cloudscape — scan parameters form, results table with score bars, regime indicator, thesis panel

## Domain Rules Summary

- Hard filters: H1 (above SMA200), H2 (≥50% above 52w low), H3 (≤35% below 52w high), H4 (no close below SMA50 in 5d), H5 (no earnings in 10d)
- Stage 2 classification: close > SMA50 > SMA200, slopes positive, price position vs 52w range
- Composite score: 40% volume + 30% structure + 20% pattern + 10% RS rank
- Final score: 40% composite + 20% Minervini + 15% RMV15 (inverted) + 15% RS rank + 10% Elder

## Status

Active POC — backend pipeline and frontend UI fully implemented. Ready for API key wiring and live testing.
