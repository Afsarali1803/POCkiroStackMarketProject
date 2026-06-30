"""
FastAPI route handlers for /scan, /ticker, /health.
"""
from __future__ import annotations
import asyncio
import json
import logging
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional

import httpx
from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from fastapi.responses import JSONResponse

from app.config import settings, get_config_hash
from app.data_client import fetch_daily_bars, fetch_ticker_detail, fetch_upcoming_earnings, reset_call_counter, get_call_count
from app.indicators import bars_to_df, compute_indicators, ema
from app.models import (
    Candidate, ErrorResponse, HealthResponse, ScanRequest, ScanResult,
)
from app.pipeline.filters import run_hard_filters, run_stage2
from app.pipeline.guardrails import compute_entry_stop_targets, run_extension_check
from app.pipeline.patterns import detect_best_pattern
from app.pipeline.scanner import run_scan, _last_trading_day, _from_date, _compute_regime
from app.pipeline.scoring import compute_composite_score, compute_final_score, signal_from_score
from app.pipeline.strategies import run_confluence

import pandas as pd

router = APIRouter()
log = logging.getLogger(__name__)

# ── In-memory stores ──────────────────────────────────────────────────────────
_scan_cache: Dict[str, ScanResult] = {}          # scan_id → result
_request_id_cache: Dict[str, tuple] = {}         # request_id → (scan_id, timestamp)
_DEDUP_TTL = 60  # seconds


def _persist_scan(result: ScanResult):
    """Persist scan result to disk."""
    p = Path(settings.cache_dir) / "scans"
    p.mkdir(parents=True, exist_ok=True)
    (p / f"{result.scan_id}.json").write_text(result.model_dump_json(indent=2), encoding="utf-8")


def _load_scan(scan_id: str) -> Optional[ScanResult]:
    p = Path(settings.cache_dir) / "scans" / f"{scan_id}.json"
    if p.exists():
        return ScanResult.model_validate_json(p.read_text(encoding="utf-8"))
    return None


# ── POST /scan ────────────────────────────────────────────────────────────────

@router.post("/scan", response_model=ScanResult)
async def post_scan(req: ScanRequest):
    # Deduplication
    if req.request_id:
        if req.request_id in _request_id_cache:
            prior_scan_id, ts = _request_id_cache[req.request_id]
            if time.time() - ts < _DEDUP_TTL:
                cached = _scan_cache.get(prior_scan_id) or _load_scan(prior_scan_id)
                if cached:
                    return cached

    try:
        result = await run_scan(
            as_of=req.as_of,
            top_n=req.top_n,
            min_score=req.min_score,
            max_per_sector=req.max_per_sector,
            exclude=req.exclude,
            tickers=req.tickers,
            dry_run=req.dry_run,
            debug=getattr(req, 'debug', False),
            ignore_regime=req.ignore_regime,
            relaxed_mode=req.relaxed_mode,
        )
    except RuntimeError as e:
        err_code = "UPSTREAM_ERROR"
        msg = str(e)
        if "PARTIAL_FAILURE" in msg:
            err_code = "PARTIAL_FAILURE"
        elif "SPY" in msg:
            err_code = "SPY_FETCH_FAILED"
        raise HTTPException(
            status_code=502,
            detail=ErrorResponse(
                error_code=err_code,
                message=msg,
                request_id=req.request_id or str(uuid.uuid4()),
                partial_results_available=err_code == "PARTIAL_FAILURE",
            ).model_dump(),
        )

    # Cache and persist
    _scan_cache[result.scan_id] = result
    if req.request_id:
        _request_id_cache[req.request_id] = (result.scan_id, time.time())
    _persist_scan(result)

    return result


# ── GET /scan/{scan_id} ───────────────────────────────────────────────────────

@router.get("/scan/{scan_id}", response_model=ScanResult)
async def get_scan(scan_id: str):
    result = _scan_cache.get(scan_id) or _load_scan(scan_id)
    if not result:
        raise HTTPException(
            status_code=404,
            detail=ErrorResponse(
                error_code="SCAN_NOT_FOUND",
                message=f"No scan found with id {scan_id}",
                request_id=scan_id,
            ).model_dump(),
        )
    return result


# ── GET /ticker/{symbol} ──────────────────────────────────────────────────────

@router.get("/ticker/{symbol}")
async def get_ticker(symbol: str, as_of: Optional[str] = Query(None)):
    as_of = as_of or _last_trading_day()
    reset_call_counter()

    async with httpx.AsyncClient() as client:
        # SPY for regime + RS line
        _, spy_close, spy_ema21, spy_df = await _compute_regime(client, as_of)

        bars = await fetch_daily_bars(client, symbol, _from_date(as_of), as_of)
        if not bars:
            raise HTTPException(status_code=404, detail={"error_code": "TICKER_NOT_FOUND", "message": f"No data for {symbol}"})

        df = bars_to_df(bars)
        if df.empty:
            raise HTTPException(status_code=404, detail={"error_code": "NO_BARS", "message": f"Empty bars for {symbol}"})

        from app.indicators import return_63d
        detail = await fetch_ticker_detail(client, symbol)
        sector = detail.get("sic_description", "Unknown") or "Unknown"

        from datetime import date, timedelta
        as_of_date = date.fromisoformat(as_of)
        earnings_dates = await fetch_upcoming_earnings(
            client, symbol, as_of, (as_of_date + timedelta(days=14)).isoformat()
        )

        ind = compute_indicators(df, spy_df)
        if not ind:
            raise HTTPException(status_code=422, detail={"error_code": "INDICATOR_FAIL", "message": "Not enough bars"})

        hf = run_hard_filters(ind, as_of_date, earnings_dates, True)
        s2 = run_stage2(ind)

        vol20_s = ind.get("vol20_series", pd.Series(dtype=float))
        pattern = detect_best_pattern(df, vol20_s)

        rs_rank = 50.0  # single-ticker call — no universe context
        score_bd = compute_composite_score(ind, pattern, rs_rank)

        pivot = pattern.pivot if pattern else float(ind.get("close", 0))
        close = float(ind.get("close", 0))
        pct_from_pivot = abs(close - pivot) / pivot if pivot > 0 else 0

        strat = run_confluence(ind, rs_rank, score_bd.composite_score, pct_from_pivot)
        ext   = run_extension_check(ind, pattern)

        final = compute_final_score(
            score_bd.composite_score,
            strat.minervini_pass_count,
            ind.get("rmv15", 50),
            rs_rank,
            ind.get("elder_color", "BLUE"),
        )
        if ext.severity >= 2:
            final = max(0, final - 20)

        score_bd.final_score = final
        signal = "WATCH" if ext.chasing else signal_from_score(final)

        trade = None
        if pattern:
            trade = compute_entry_stop_targets(pattern, ind)

        return {
            "symbol": symbol,
            "sector": sector,
            "as_of": as_of,
            "signal": signal,
            "final_score": final,
            "composite_score": score_bd.composite_score,
            "hard_filters": hf.model_dump(),
            "stage2": s2.model_dump(),
            "pattern": pattern.model_dump() if pattern else None,
            "strategies": strat.model_dump(),
            "extension": ext.model_dump(),
            "score_breakdown": score_bd.model_dump(),
            "trade": trade,
            "indicators": {
                k: v for k, v in ind.items()
                if k not in ("df", "close_series", "sma10_series", "sma20_series",
                             "sma50_series", "sma150_series", "sma200_series",
                             "vol20_series", "weekly_df")
            },
            "api_calls_used": get_call_count(),
        }


# ── GET /health ───────────────────────────────────────────────────────────────

@router.get("/health", response_model=HealthResponse)
async def health():
    return HealthResponse(status="ok", as_of=_last_trading_day())
