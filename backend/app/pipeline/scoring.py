"""
Composite score (Phoenix-style, 0-100) and final ranking score.
All weights loaded from config.scoring — no magic numbers here.
"""
from __future__ import annotations
from typing import Dict, Optional

import numpy as np

from app.config import scoring
from app.models import PatternResult, ScoreBreakdown


def _volume_subscore(ind: Dict) -> float:
    """0–40 points."""
    close_s  = ind.get("close_series")
    vol20_s  = ind.get("vol20_series")
    df       = ind.get("df")
    vol_avg  = ind.get("vol_avg20", 1) or 1
    rvol_today = ind.get("rvol_today", 1) or 1

    # Volume trend (0–15): avg_vol[-10:] / avg_vol[-20:-10] - 1
    vol_trend_score = 0.0
    if vol20_s is not None and len(vol20_s) >= 20:
        recent   = float(vol20_s.iloc[-10:].mean()) if len(vol20_s) >= 10 else 0
        prior    = float(vol20_s.iloc[-20:-10].mean()) if len(vol20_s) >= 20 else recent
        trend_r  = (recent - prior) / (prior + 1e-9)
        vol_trend_score = float(np.clip(trend_r, 0, 1)) * 15

    # Breakout volume (0–15): rvol up to 2x = 15
    breakout_score = min(rvol_today / 2.0, 1.0) * 15

    # Base dry-up (0–10): in last ~40 base bars
    dryup_score = 0.0
    if df is not None and len(df) >= 40:
        vol_vals   = df["volume"].values
        first_half = float(np.mean(vol_vals[-40:-20])) + 1e-9
        second_half = float(np.mean(vol_vals[-20:]))
        dryup_score = float(np.clip(1 - second_half / first_half, 0, 1)) * 10

    return round(vol_trend_score + breakout_score + dryup_score, 2)


def _structure_subscore(ind: Dict) -> float:
    """0–30 points."""
    close   = ind.get("close", 0)
    sma10   = ind.get("sma10")
    sma20   = ind.get("sma20")
    sma50   = ind.get("sma50")
    sma200  = ind.get("sma200")
    sma10_sl  = ind.get("sma10_slope", 0) or 0
    sma20_sl  = ind.get("sma20_slope", 0) or 0
    sma50_sl  = ind.get("sma50_slope", 0) or 0
    sma200_sl = ind.get("sma200_slope", 0) or 0

    score = 0.0

    # 10 if close > SMA200
    if sma200 and close > sma200:
        score += 10

    # 8 if close > SMA20 > SMA50 > SMA200
    if sma20 and sma50 and sma200 and close > sma20 > sma50 > sma200:
        score += 8

    # +2 each for rising MAs, cap at 7
    ma_bonus = 0.0
    if sma20_sl  > 0: ma_bonus += 2
    if sma50_sl  > 0: ma_bonus += 2
    if sma200_sl > 0: ma_bonus += 2
    if sma10_sl  > 0: ma_bonus += 1
    score += min(ma_bonus, 7)

    # 5/3/1 if close within 5%/10%/15% of SMA20
    if sma20 and sma20 > 0:
        pct_from_sma20 = abs(close - sma20) / sma20
        if pct_from_sma20 <= 0.05:
            score += 5
        elif pct_from_sma20 <= 0.10:
            score += 3
        elif pct_from_sma20 <= 0.15:
            score += 1

    return round(min(score, 30), 2)


def _pattern_subscore(pattern: Optional[PatternResult]) -> float:
    """0–20 points."""
    if pattern is None:
        return 5.0  # cap at 5 if no pattern

    score = 0.0
    if pattern.confirmed:
        score += 12
    score += pattern.confidence * 5
    if pattern.confidence >= 0.5:
        score += 3
    return round(min(score, 20), 2)


def _rs_subscore(rs_rank: float) -> float:
    """0–10 points."""
    if rs_rank >= scoring.rs_rank_tier1:
        return 10.0
    if rs_rank >= scoring.rs_rank_tier2:
        return 7.0
    if rs_rank >= scoring.rs_rank_tier3:
        return 4.0
    return 0.0


def compute_composite_score(
    ind: Dict,
    pattern: Optional[PatternResult],
    rs_rank: float,
) -> ScoreBreakdown:
    vol_sub  = _volume_subscore(ind)
    str_sub  = _structure_subscore(ind)
    pat_sub  = _pattern_subscore(pattern)
    rs_sub   = _rs_subscore(rs_rank)

    composite = (
        scoring.weight_volume    * vol_sub
        + scoring.weight_structure * str_sub
        + scoring.weight_pattern   * pat_sub
        + scoring.weight_rs        * rs_sub
    )
    # composite is already 0-100 because each subscore is already in its respective max range
    # and the weights multiply the normalized sub-scores. Clamp to be safe.
    composite = float(np.clip(composite, 0, 100))

    return ScoreBreakdown(
        volume_subscore=vol_sub,
        structure_subscore=str_sub,
        pattern_subscore=pat_sub,
        rs_subscore=rs_sub,
        composite_score=round(composite, 2),
        final_score=0.0,  # filled in later
        elder_weekly_points=0.0,
    )


def compute_final_score(
    composite: float,
    minervini_pass_count: int,
    rmv15: float,
    rs_rank: float,
    elder_color: str,
) -> float:
    """Final ranking score per §15."""
    elder_pts = 100.0 if elder_color == "GREEN" else (50.0 if elder_color == "BLUE" else 0.0)

    final = (
        scoring.final_weight_composite  * composite
        + scoring.final_weight_minervini * (minervini_pass_count * 10)
        + scoring.final_weight_rmv15     * (100 - rmv15)
        + scoring.final_weight_rs_rank   * rs_rank
        + scoring.final_weight_elder     * elder_pts
    )
    return round(float(np.clip(final, 0, 100)), 2)


def signal_from_score(score: float) -> str:
    if score >= scoring.signal_buy_threshold:
        return "BUY"
    if score >= scoring.signal_watch_threshold:
        return "WATCH"
    return "AVOID"
