"""
Main pipeline orchestrator — executes all stages in order for each ticker.
"""
from __future__ import annotations
import asyncio
import logging
import uuid
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple

import httpx
import numpy as np
import pandas as pd
import pytz

from app.config import scoring, settings, get_config_hash
from app.data_client import (
    fetch_active_tickers, fetch_daily_bars, fetch_grouped_daily,
    fetch_ticker_detail, fetch_upcoming_earnings,
    reset_call_counter, get_call_count,
)
from app.indicators import bars_to_df, compute_indicators, ema, return_63d, sma
from app.models import Candidate, ScanResult, TickerDebugTrace, TickerRejection
from app.pipeline.filters import run_hard_filters, run_stage2
from app.pipeline.guardrails import compute_entry_stop_targets, run_extension_check
from app.pipeline.patterns import detect_best_pattern
from app.pipeline.scoring import compute_composite_score, compute_final_score, signal_from_score
from app.pipeline.strategies import run_confluence

log = logging.getLogger(__name__)

ET = pytz.timezone("America/New_York")


def _last_trading_day() -> str:
    """Return today's date in ET, stepping back over weekends."""
    now = datetime.now(ET)
    d   = now.date()
    # Step back if weekend
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d.isoformat()


def _from_date(as_of: str, calendar_days: int = 430) -> str:
    d = date.fromisoformat(as_of) - timedelta(days=calendar_days)
    return d.isoformat()


# ─── Market regime ────────────────────────────────────────────────────────────

async def _compute_regime(client: httpx.AsyncClient, as_of: str) -> Tuple[bool, float, float]:
    """Returns (regime_ok, spy_close, spy_ema21)."""
    bars = await fetch_daily_bars(client, "SPY", _from_date(as_of, 500), as_of)
    if not bars:
        raise RuntimeError("SPY fetch failed — scan aborted")
    df = bars_to_df(bars)
    if df.empty or len(df) < 25:
        raise RuntimeError("Insufficient SPY bars")
    close    = df["close"]
    ema21    = ema(close, 21)
    spy_close_val = float(close.iloc[-1])
    ema21_val     = float(ema21.iloc[-1])
    ema21_5d_ago  = float(ema21.iloc[-6]) if len(ema21) >= 6 else ema21_val
    regime_ok = spy_close_val > ema21_val and ema21_val > ema21_5d_ago
    return regime_ok, spy_close_val, ema21_val, df


# ─── Universe ─────────────────────────────────────────────────────────────────

async def _build_universe(client: httpx.AsyncClient, as_of: str) -> List[Dict]:
    """Fetch and filter active tickers by liquidity."""
    all_tickers = await fetch_active_tickers(client)
    valid_exchanges = {"XNYS", "XNAS", "ARCX", "BATS"}
    filtered = [
        t for t in all_tickers
        if t.get("primary_exchange") in valid_exchanges
    ]
    # Get grouped daily snap for price/volume filter
    grouped = await fetch_grouped_daily(client, as_of)
    price_vol: Dict[str, Dict] = {g["T"]: g for g in grouped if "T" in g}

    liquid = []
    for t in filtered:
        sym = t.get("ticker", "")
        snap = price_vol.get(sym, {})
        close_price = snap.get("c", 0) or 0
        volume      = snap.get("v", 0) or 0
        dollar_vol  = close_price * volume

        if close_price < scoring.min_price:
            continue
        if dollar_vol < scoring.min_avg_dollar_volume_m * 1_000_000:
            continue
        liquid.append({"ticker": sym, "name": t.get("name", ""), "detail": t})

    return liquid


# ─── RS rank (universe-wide) ──────────────────────────────────────────────────

def _compute_rs_ranks(returns_map: Dict[str, float], spy_return: float) -> Dict[str, float]:
    """Percentile rank of each ticker's 63d return vs SPY's 63d return across universe."""
    all_returns = list(returns_map.values())
    ranks = {}
    for sym, ret in returns_map.items():
        pct = float(np.sum(np.array(all_returns) < ret) / len(all_returns) * 100)
        ranks[sym] = round(pct, 1)
    return ranks


# ─── Per-ticker pipeline ──────────────────────────────────────────────────────

async def _process_ticker(
    client: httpx.AsyncClient,
    symbol: str,
    sector: str,
    as_of: str,
    spy_df: pd.DataFrame,
    rs_rank: float,
    collect_trace: bool = False,
    relaxed_mode: bool = False,
) -> tuple[Optional[Candidate], Optional[TickerDebugTrace]]:
    """Run the full pipeline for one ticker. Returns (Candidate|None, TickerDebugTrace|None).
    
    relaxed_mode=True: bypass hard filter / stage2 / confluence exit gates.
    Still computes all scores and flags failures, but always produces a Candidate.
    """

    # Base trace fields — filled in as pipeline progresses
    trace_data: Dict = {
        "symbol": symbol, "sector": sector, "rs_rank": rs_rank,
        "hard_filter_pass": False, "hard_filter_fail_reason": None,
        "stage2_pass": False, "confluence_pass": False, "confluence_count": 0,
        "rejection_stage": "hard_filter", "rejection_reason": None,
    }

    def _make_trace(**extra) -> Optional[TickerDebugTrace]:
        if not collect_trace:
            return None
        return TickerDebugTrace(**{**trace_data, **extra})

    # Track failure reasons even in relaxed mode
    failure_reasons: list = []

    try:
        bars = await fetch_daily_bars(client, symbol, _from_date(as_of), as_of)
        if not bars or len(bars) < scoring.min_history_days:
            return None, _make_trace(
                rejection_stage="hard_filter",
                rejection_reason=f"INSUFFICIENT_BARS ({len(bars) if bars else 0})",
            )

        df = bars_to_df(bars)
        as_of_date = date.fromisoformat(as_of)

        earnings_window_end = (as_of_date + timedelta(days=14)).isoformat()
        earnings_dates = await fetch_upcoming_earnings(client, symbol, as_of, earnings_window_end)
        earnings_available = True

        ind = compute_indicators(df, spy_df)
        if not ind:
            return None, _make_trace(
                rejection_stage="hard_filter",
                rejection_reason="INDICATOR_COMPUTE_FAILED",
            )

        # Populate indicator snapshot for trace
        trace_data.update({
            "close": ind.get("close"),
            "sma50": ind.get("sma50"),
            "sma200": ind.get("sma200"),
            "sma50_slope_pct": round((ind.get("sma50_slope") or 0) * 100, 3),
            "rvol": ind.get("rvol_today"),
            "elder_color": ind.get("elder_color"),
        })

        # ── Hard filters ──────────────────────────────────────────────────────
        hf = run_hard_filters(ind, as_of_date, earnings_dates, earnings_available)
        trace_data["hard_filter_pass"] = hf.failing_rule is None
        trace_data["hard_filter_fail_reason"] = hf.failing_rule

        if hf.failing_rule:
            log.debug("%s: hard filter failed: %s", symbol, hf.failing_rule)
            if not relaxed_mode:
                return None, _make_trace(
                    rejection_stage="hard_filter",
                    rejection_reason=hf.failing_rule,
                )
            failure_reasons.append(f"HardFilter:{hf.failing_rule}")

        # ── Stage 2 ───────────────────────────────────────────────────────────
        s2 = run_stage2(ind)
        trace_data["stage2_pass"] = s2.is_stage2

        if not s2.is_stage2:
            reasons = []
            if not s2.close_gt_sma50_gt_sma200: reasons.append("close≤SMA50 or SMA50≤SMA200")
            if not s2.sma50_slope_ok:           reasons.append("SMA50_slope<0.3%")
            if not s2.sma200_slope_ok:          reasons.append("SMA200_slope<0%")
            if not s2.low52w_mult_ok:           reasons.append("close<1.30×52wLow")
            if not s2.high52w_mult_ok:          reasons.append("close<0.75×52wHigh")
            log.debug("%s: not Stage 2", symbol)
            if not relaxed_mode:
                return None, _make_trace(
                    rejection_stage="stage2",
                    rejection_reason="; ".join(reasons) or "STAGE2_FAIL",
                )
            failure_reasons.append("Stage2:" + ("; ".join(reasons) or "STAGE2_FAIL"))

        # ── Patterns ──────────────────────────────────────────────────────────
        vol20_s = ind.get("vol20_series", pd.Series(dtype=float))
        pattern = detect_best_pattern(df, vol20_s)
        if pattern:
            trace_data.update({
                "pattern_name": pattern.name,
                "pattern_confirmed": pattern.confirmed,
                "pattern_confidence": pattern.confidence,
            })

        # ── Composite score ───────────────────────────────────────────────────
        score_bd = compute_composite_score(ind, pattern, rs_rank)
        trace_data.update({
            "composite_score": score_bd.composite_score,
            "volume_subscore": score_bd.volume_subscore,
            "structure_subscore": score_bd.structure_subscore,
            "pattern_subscore": score_bd.pattern_subscore,
            "rs_subscore": score_bd.rs_subscore,
        })

        # ── Strategies ────────────────────────────────────────────────────────
        pivot = pattern.pivot if pattern else float(ind.get("close", 0))
        close = float(ind.get("close", 0))
        pct_from_pivot = abs(close - pivot) / pivot if pivot > 0 else 0

        strat = run_confluence(ind, rs_rank, score_bd.composite_score, pct_from_pivot)
        trace_data.update({
            "confluence_pass": strat.confluence_ok,
            "confluence_count": strat.confluence_count,
            "minervini_pass": strat.minervini_pass,
            "minervini_pass_count": strat.minervini_pass_count,
            "stine_pass": strat.stine_pass,
        })

        if not strat.confluence_ok:
            strategies_detail = []
            if not strat.minervini_pass: strategies_detail.append(f"Minervini {strat.minervini_pass_count}/10")
            if not strat.stine_pass:     strategies_detail.append("Stine fail")
            if not strat.elder_pass:     strategies_detail.append(f"Elder {strat.elder_color}")
            log.debug("%s: confluence failed (%d/3)", symbol, strat.confluence_count)
            if not relaxed_mode:
                return None, _make_trace(
                    rejection_stage="confluence",
                    rejection_reason=f"Only {strat.confluence_count}/3 strategies pass: " + "; ".join(strategies_detail),
                )
            failure_reasons.append(f"Confluence({strat.confluence_count}/3):" + "; ".join(strategies_detail))

        # ── Extension / chase ─────────────────────────────────────────────────
        ext = run_extension_check(ind, pattern)

        # ── Final score ───────────────────────────────────────────────────────
        final = compute_final_score(
            score_bd.composite_score,
            strat.minervini_pass_count,
            ind.get("rmv15", 50),
            rs_rank,
            ind.get("elder_color", "BLUE"),
        )

        if ext.severity >= 2:
            final = max(0, final - scoring.chase_score_penalty)
        if ext.chasing:
            signal = "WATCH"
        else:
            signal = signal_from_score(final)

        score_bd.final_score = final
        score_bd.elder_weekly_points = 100.0 if ind.get("elder_color") == "GREEN" else (50.0 if ind.get("elder_color") == "BLUE" else 0.0)
        trace_data["final_score"] = final

        # ── Entry / stop / targets ────────────────────────────────────────────
        if pattern is None:
            from app.models import PatternResult as PR
            pattern = PR(
                name="None", confirmed=False, confidence=0.0,
                pivot=close, base_height=close * 0.05, base_low=close * 0.95,
            )

        trade = compute_entry_stop_targets(pattern, ind)
        if trade is None or trade.get("reject_reason"):
            reason = trade.get("reject_reason") if trade else "NONE"
            log.debug("%s: trade geometry rejected: %s", symbol, reason)
            if not relaxed_mode:
                return None, _make_trace(
                    rejection_stage="trade_geometry",
                    rejection_reason=reason,
                )
            # In relaxed mode: synthesise a safe fallback trade
            failure_reasons.append(f"TradeGeometry:{reason}")
            close_price = float(ind.get("close", 0))
            trade = {
                "entry_zone": [round(close_price * 1.001, 4), round(close_price * 1.02, 4)],
                "stop": round(close_price * 0.93, 4),
                "risk_pct": 7.0,
                "target_1": round(close_price * 1.07, 4),
                "target_2": round(close_price * 1.12, 4),
                "position_size_hint_pct_account": 0.01,
                "reject_reason": None,
            }

        # ── Thesis ────────────────────────────────────────────────────────────
        thesis_parts = ["Stage 2" if s2.is_stage2 else "NOT Stage 2"]
        if pattern.name != "None":
            thesis_parts.append(f"{pattern.name} {'confirmed' if pattern.confirmed else 'unconfirmed'} (conf={pattern.confidence:.2f})")
        thesis_parts.append(f"Minervini {strat.minervini_pass_count}/10")
        if strat.stine_pass:
            thesis_parts.append("Stine setup")
        if strat.elder_pass:
            thesis_parts.append(f"Elder weekly {ind.get('elder_color','')}")
        if ext.chasing:
            thesis_parts.append("CHASING — demoted to WATCH")
        if failure_reasons:
            thesis_parts.append("⚠ RELAXED: " + " | ".join(failure_reasons))

        # Determine rejection stage for trace
        final_rejection_stage = "passed" if not failure_reasons else ("relaxed_pass")
        final_rejection_reason = " | ".join(failure_reasons) if failure_reasons else None

        candidate = Candidate(
            symbol=symbol,
            sector=sector,
            signal="WATCH" if (failure_reasons or ext.chasing) else signal,
            final_score=final,
            composite_score=score_bd.composite_score,
            stage=2 if s2.is_stage2 else 0,
            pattern=pattern if pattern.name != "None" else None,
            strategies_passing=[s for s in [
                "minervini" if strat.minervini_pass else None,
                "stine" if strat.stine_pass else None,
                "elder_weekly" if strat.elder_pass else None,
            ] if s],
            minervini_pass_count=strat.minervini_pass_count,
            rs_rank=rs_rank,
            rmv15=ind.get("rmv15", 50),
            rvol_today=ind.get("rvol_today", 1.0),
            atr_14=ind.get("atr_14", 0.0) or 0.0,
            extension_severity=ext.severity,
            chasing=ext.chasing,
            entry_zone=trade["entry_zone"],
            stop=trade["stop"],
            risk_pct=trade["risk_pct"],
            target_1=trade["target_1"],
            target_2=trade["target_2"],
            position_size_hint_pct_account=trade["position_size_hint_pct_account"],
            thesis=" + ".join(thesis_parts),
            hard_filters=hf,
            stage2_detail=s2,
            extension_detail=ext,
            strategy_detail=strat,
            score_breakdown=score_bd,
            failed_reason=final_rejection_reason,
        )
        passed_trace = _make_trace(
            rejection_stage=final_rejection_stage,
            rejection_reason=final_rejection_reason,
        )
        return candidate, passed_trace

    except Exception as e:
        log.warning("Error processing %s: %s", symbol, e)
        return None, _make_trace(
            rejection_stage="error",
            rejection_reason=str(e)[:200],
        )


# ─── Post-rank hooks ──────────────────────────────────────────────────────────

def screening_filter(candidates: List[Candidate], config) -> List[Candidate]:
    """Default no-op screening hook. Swap in ESG / Halal logic here."""
    return candidates


# ─── Main scan ────────────────────────────────────────────────────────────────

async def run_scan(
    as_of: Optional[str],
    top_n: int,
    min_score: int,
    max_per_sector: int,
    exclude: List[str],
    tickers: Optional[List[str]],
    dry_run: bool,
    debug: bool = False,
    ignore_regime: bool = False,
    relaxed_mode: bool = False,
) -> ScanResult:
    reset_call_counter()
    as_of = as_of or _last_trading_day()
    scan_id = str(uuid.uuid4())
    config_hash = get_config_hash()

    async with httpx.AsyncClient() as client:
        # ── Market regime ─────────────────────────────────────────────────────
        regime_ok, spy_close, spy_ema21, spy_df = await _compute_regime(client, as_of)
        market_regime = "risk_on" if regime_ok else "risk_off"

        # ── Universe ──────────────────────────────────────────────────────────
        if tickers:
            universe = [{"ticker": t, "sector": "Unknown"} for t in tickers]
        else:
            raw_universe = await _build_universe(client, as_of)
            # Enrich with sector (batched, best-effort)
            universe = []
            for u in raw_universe:
                detail = await fetch_ticker_detail(client, u["ticker"])
                sector = detail.get("sic_description", "Unknown") or "Unknown"
                universe.append({"ticker": u["ticker"], "sector": sector})

        universe_size = len(universe)
        log.info("Universe after liquidity filter: %d tickers", universe_size)

        # ── 63d returns for RS rank ───────────────────────────────────────────
        returns_map: Dict[str, float] = {}
        spy_ret = return_63d(spy_df["close"])

        async def _get_return(sym: str):
            try:
                bars = await fetch_daily_bars(client, sym, _from_date(as_of, 120), as_of)
                if bars:
                    df = bars_to_df(bars)
                    if not df.empty:
                        returns_map[sym] = return_63d(df["close"])
            except Exception as e:
                log.debug("RS return fetch failed for %s: %s", sym, e)

        # Process in batches respecting concurrency limit (not all-at-once)
        batch_size = max(1, settings.concurrency_limit)
        rs_universe = universe[:200]
        for i in range(0, len(rs_universe), batch_size):
            batch = rs_universe[i:i + batch_size]
            await asyncio.gather(*[_get_return(u["ticker"]) for u in batch])

        rs_ranks = _compute_rs_ranks(returns_map, spy_ret)

        # ── Per-ticker pipeline ───────────────────────────────────────────────
        fail_count = 0
        candidates: List[Candidate] = []
        traces: List[TickerDebugTrace] = []

        async def _process(u: Dict):
            nonlocal fail_count
            sym    = u["ticker"]
            sector = u.get("sector", "Unknown")
            if sym in exclude:
                return
            rs_rank = rs_ranks.get(sym, 50.0)
            try:
                result, trace = await _process_ticker(
                    client, sym, sector, as_of, spy_df, rs_rank,
                    collect_trace=True,   # always collect for failed_tickers
                    relaxed_mode=relaxed_mode,
                )
                if result:
                    candidates.append(result)
                if trace:
                    traces.append(trace)
            except Exception as e:
                fail_count += 1
                log.warning("Pipeline failed for %s: %s", sym, e)
                traces.append(TickerDebugTrace(
                    symbol=sym, sector=sector, rs_rank=rs_ranks.get(sym, 50.0),
                    hard_filter_pass=False, hard_filter_fail_reason=None,
                    stage2_pass=False, confluence_pass=False, confluence_count=0,
                    rejection_stage="error", rejection_reason=str(e)[:200],
                ))

        # Process in batches respecting concurrency limit
        batch_size = max(1, settings.concurrency_limit)
        for i in range(0, len(universe), batch_size):
            batch = universe[i:i + batch_size]
            await asyncio.gather(*[_process(u) for u in batch])

        # Partial failure check
        total = len(universe)
        if total > 0 and fail_count / total > 0.20:
            raise RuntimeError("PARTIAL_FAILURE: >20% of universe failed")

        passing_count = len(candidates)
        log.info("%d candidates passed all gates", passing_count)

    # ── Regime overlay ─────────────────────────────────────────────────────────
    if not regime_ok and not ignore_regime:
        for c in candidates:
            c.final_score = round(c.final_score * scoring.regime_penalty_multiplier, 2)

    # ── Sort ───────────────────────────────────────────────────────────────────
    candidates.sort(key=lambda c: c.final_score, reverse=True)

    # ── Concentration cap ──────────────────────────────────────────────────────
    sector_counts: Dict[str, int] = {}
    capped: List[Candidate] = []
    for c in candidates:
        count = sector_counts.get(c.sector, 0)
        if count < max_per_sector:
            capped.append(c)
            sector_counts[c.sector] = count + 1

    # ── Portfolio risk cap ─────────────────────────────────────────────────────
    total_hint = sum(c.position_size_hint_pct_account for c in capped)
    if total_hint > scoring.portfolio_cap_pct:
        scale = scoring.portfolio_cap_pct / total_hint
        for c in capped:
            c.position_size_hint_pct_account = round(c.position_size_hint_pct_account * scale, 4)

    # ── Screening hook ─────────────────────────────────────────────────────────
    capped = screening_filter(capped, scoring)

    # ── Apply exclude + min_score + top_n ─────────────────────────────────────
    final_results = [
        c for c in capped
        if c.symbol not in exclude and c.final_score >= min_score
    ][:top_n]

    # ── Build failed_tickers from traces ──────────────────────────────────────
    passing_symbols = {c.symbol for c in final_results}
    failed_tickers = []
    for t in traces:
        if t.symbol in passing_symbols:
            continue
        if t.rejection_stage == "passed":
            continue  # passed gates but filtered by min_score/sector cap — skip
        # Map to a human-readable detail
        stage_labels = {
            "hard_filter":    "Hard Filter",
            "stage2":         "Stage 2 Classification",
            "confluence":     "Strategy Confluence",
            "trade_geometry": "Trade Geometry",
            "score":          "Score Below Threshold",
            "error":          "Processing Error",
        }
        detail_label = stage_labels.get(t.rejection_stage, t.rejection_stage)
        detail = f"Failed {detail_label}: {t.rejection_reason or 'unknown'}"

        failed_tickers.append(TickerRejection(
            symbol=t.symbol,
            rejection_stage=t.rejection_stage,
            rejection_reason=t.rejection_reason or "UNKNOWN",
            detail=detail,
            composite_score=t.composite_score,
            final_score=t.final_score,
            minervini_pass_count=t.minervini_pass_count,
            elder_color=t.elder_color,
            rs_rank=t.rs_rank,
            stine_pass=t.stine_pass,
            volume_subscore=t.volume_subscore,
        ))

    return ScanResult(
        scan_id=scan_id,
        as_of=as_of,
        config_hash=config_hash,
        market_regime=market_regime,
        spy_close=spy_close,
        spy_ema21=spy_ema21,
        universe_size_after_liquidity=universe_size,
        candidates_passing_all_gates=passing_count,
        candidates_returned=len(final_results),
        api_calls_used=get_call_count(),
        results=final_results,
        failed_tickers=failed_tickers,
        debug_traces=traces if debug else None,
    )
