"""
Pattern detection: VCP, Flat Base, Darvas Box, Tight Flag.
Returns the highest-confidence pattern (priority: VCP > Darvas > Flat Base > Tight Flag).
"""
from __future__ import annotations
import logging
from typing import Dict, Optional, Tuple

import numpy as np
import pandas as pd

from app.config import scoring
from app.models import PatternResult

log = logging.getLogger(__name__)


def clamp01(x: float) -> float:
    return max(0.0, min(1.0, x))


# ─── VCP ─────────────────────────────────────────────────────────────────────

def detect_vcp(df: pd.DataFrame, vol20: pd.Series) -> Optional[PatternResult]:
    """Volatility Contraction Pattern."""
    if len(df) < scoring.vcp_min_bars:
        return None

    close  = df["close"].values
    high   = df["high"].values
    low    = df["low"].values
    volume = df["volume"].values
    n      = len(df)

    # Find contractions: local peaks and troughs in last 60 bars
    window = min(60, n)
    seg    = close[-window:]
    seg_h  = high[-window:]
    seg_l  = low[-window:]
    seg_v  = volume[-window:]

    # Simple contraction detection: find swings
    contractions = []
    i = 0
    while i < len(seg) - 6:
        peak_idx = int(np.argmax(seg_h[i:i+10])) + i
        trough_idx = int(np.argmin(seg_l[peak_idx:peak_idx+15])) + peak_idx
        if trough_idx <= peak_idx:
            i += 1
            continue
        depth = (seg_h[peak_idx] - seg_l[trough_idx]) / seg_h[peak_idx] if seg_h[peak_idx] > 0 else 0
        if depth >= scoring.vcp_min_contraction_depth:
            contractions.append({
                "peak_idx": peak_idx,
                "trough_idx": trough_idx,
                "depth": depth,
                "avg_vol": float(np.mean(seg_v[peak_idx:trough_idx + 1])),
            })
        i = trough_idx + 1

    if not contractions:
        return None

    # Keep up to max_contractions that show depth contraction
    valid = []
    for idx, c in enumerate(contractions[:scoring.vcp_max_contractions]):
        if idx == 0 or c["depth"] <= contractions[idx - 1]["depth"] * 0.9:
            valid.append(c)

    if len(valid) < 1:
        return None

    # Pivot = most recent recovery high
    pivot = float(np.max(seg_h[-10:]))
    base_low = float(np.min(seg_l[-window:]))

    # Volume decline quality
    if len(valid) >= 2:
        vol_q = clamp01(1 - valid[-1]["avg_vol"] / (valid[0]["avg_vol"] + 1e-9))
    else:
        vol_q = 0.3

    # Recency factor
    bars_since = n - 1 - (window - 1 - (valid[-1]["trough_idx"] if valid else 0))
    recency = clamp01(1 - bars_since / 30)

    confidence = clamp01(
        0.40 * (len(valid) / scoring.vcp_max_contractions)
        + 0.30 * vol_q
        + 0.30 * recency
    )

    # Confirmed: close > pivot AND today volume >= 2x avg
    last_close  = float(close[-1])
    last_vol    = float(volume[-1])
    avg_vol20   = float(vol20.iloc[-1]) if not vol20.empty else 1
    confirmed   = last_close > pivot and last_vol >= scoring.vcp_volume_confirm_mult * avg_vol20

    return PatternResult(
        name="VCP",
        confirmed=confirmed,
        confidence=round(confidence, 3),
        pivot=round(pivot, 4),
        base_height=round(pivot - base_low, 4),
        base_low=round(base_low, 4),
    )


# ─── Flat Base ────────────────────────────────────────────────────────────────

def detect_flat_base(df: pd.DataFrame, vol20: pd.Series) -> Optional[PatternResult]:
    if len(df) < scoring.flat_base_min_bars:
        return None

    close  = df["close"].values
    high   = df["high"].values
    low    = df["low"].values
    volume = df["volume"].values

    # Scan backward for a sideways range of 20-120 bars
    for length in range(min(scoring.flat_base_max_bars, len(df)), scoring.flat_base_min_bars - 1, -5):
        seg_h = high[-length:]
        seg_l = low[-length:]
        seg_v = volume[-length:]
        base_top  = float(np.max(seg_h))
        base_bot  = float(np.min(seg_l))
        midpoint  = (base_top + base_bot) / 2
        range_pct = (base_top - base_bot) / midpoint if midpoint > 0 else 1.0

        if range_pct > scoring.flat_base_range_pct_max:
            continue  # too wide

        half = length // 2
        vol_first  = float(np.mean(seg_v[:half])) + 1e-9
        vol_second = float(np.mean(seg_v[half:]))

        pivot       = base_top
        base_low    = base_bot
        tightness   = clamp01(1 - range_pct / scoring.flat_base_range_pct_max)
        vol_dryup   = clamp01(1 - vol_second / vol_first)
        dur_factor  = min(length, 60) / 60

        confidence = clamp01(
            0.50 * tightness
            + 0.30 * vol_dryup
            + 0.20 * dur_factor
        )

        last_close = float(close[-1])
        last_vol   = float(volume[-1])
        avg_vol20  = float(vol20.iloc[-1]) if not vol20.empty else 1
        confirmed  = last_close > base_top and last_vol >= scoring.flat_base_volume_confirm_mult * avg_vol20

        return PatternResult(
            name="FlatBase",
            confirmed=confirmed,
            confidence=round(confidence, 3),
            pivot=round(pivot, 4),
            base_height=round(base_top - base_bot, 4),
            base_low=round(base_low, 4),
        )

    return None


# ─── Darvas Box ───────────────────────────────────────────────────────────────

def detect_darvas(df: pd.DataFrame, vol20: pd.Series) -> Optional[PatternResult]:
    if len(df) < 20:
        return None

    close  = df["close"].values
    high   = df["high"].values
    volume = df["volume"].values

    # Need a prior 8% advance into the box
    for box_end in range(len(df) - 1, max(len(df) - 40, scoring.darvas_max_bars), -1):
        for box_len in range(scoring.darvas_min_bars, min(scoring.darvas_max_bars, box_end)):
            box_start = box_end - box_len
            if box_start < 5:
                continue
            box_top = float(np.max(high[box_start:box_end + 1]))
            box_bot = float(np.min(close[box_start:box_end + 1]))
            depth   = (box_top - box_bot) / box_top if box_top > 0 else 1
            if depth > scoring.darvas_max_depth:
                continue

            # Prior advance
            prior_close = float(close[box_start - 1]) if box_start > 0 else box_bot
            advance = (box_top - prior_close) / prior_close if prior_close > 0 else 0
            if advance < scoring.darvas_prior_advance_min:
                continue

            box_vol_avg = float(np.mean(volume[box_start:box_end + 1])) + 1e-9
            # Volume declining in box vs prior period
            prior_vol   = float(np.mean(volume[max(0, box_start - box_len):box_start])) + 1e-9
            vol_decline = clamp01(1 - box_vol_avg / prior_vol)

            confidence = clamp01(
                0.50 * (1 - depth / scoring.darvas_max_depth)
                + 0.50 * vol_decline
            )

            last_close = float(close[-1])
            last_vol   = float(volume[-1])
            avg_vol20  = float(vol20.iloc[-1]) if not vol20.empty else 1
            confirmed  = last_close > box_top and last_vol >= scoring.darvas_volume_confirm_mult * avg_vol20

            return PatternResult(
                name="Darvas",
                confirmed=confirmed,
                confidence=round(confidence, 3),
                pivot=round(box_top, 4),
                base_height=round(box_top - box_bot, 4),
                base_low=round(box_bot, 4),
            )

    return None


# ─── Tight Flag ───────────────────────────────────────────────────────────────

def detect_tight_flag(df: pd.DataFrame, vol20: pd.Series) -> Optional[PatternResult]:
    if len(df) < 20:
        return None

    close  = df["close"].values
    high   = df["high"].values
    low    = df["low"].values
    volume = df["volume"].values
    n      = len(df)

    # Flagpole: >= 8% gain within last 15 bars
    pole_window = min(scoring.flag_pole_lookback, n - 1)
    pole_start_close = float(close[-(pole_window + 1)])
    pole_peak_idx    = int(np.argmax(high[-pole_window:])) + (n - pole_window)
    pole_high        = float(high[pole_peak_idx])
    pole_pct         = (pole_high - pole_start_close) / pole_start_close if pole_start_close > 0 else 0

    if pole_pct < scoring.flag_pole_min_pct:
        return None

    # Flag: consolidation after pole (up to flag_max_bars)
    flag_start = pole_peak_idx
    flag_bars  = n - flag_start
    if flag_bars < 2 or flag_bars > scoring.flag_max_bars:
        return None

    flag_low   = float(np.min(low[flag_start:]))
    flag_high  = float(np.max(high[flag_start:]))
    retrace    = (pole_high - flag_low) / (pole_high - pole_start_close) if (pole_high - pole_start_close) > 0 else 1

    if retrace > scoring.flag_max_retrace:
        return None

    pole_strength = min(pole_pct, 0.25) / 0.25
    confidence = clamp01(
        0.40 * pole_strength
        + 0.30 * (1 - retrace / scoring.flag_max_retrace)
        + 0.30 * (1 - flag_bars / scoring.flag_max_bars)
    )

    last_close = float(close[-1])
    last_vol   = float(volume[-1])
    avg_vol20  = float(vol20.iloc[-1]) if not vol20.empty else 1
    confirmed  = last_close > flag_high and last_vol >= scoring.flag_volume_confirm_mult * avg_vol20

    return PatternResult(
        name="TightFlag",
        confirmed=confirmed,
        confidence=round(confidence, 3),
        pivot=round(flag_high, 4),
        base_height=round(pole_high - float(np.min(low[flag_start:])), 4),
        base_low=round(float(np.min(low[flag_start:])), 4),
    )


# ─── Main detector ────────────────────────────────────────────────────────────

def detect_best_pattern(df: pd.DataFrame, vol20: pd.Series) -> Optional[PatternResult]:
    """Run all detectors; return highest-confidence with priority VCP > Darvas > FlatBase > TightFlag."""
    candidates = []

    for fn in [detect_vcp, detect_darvas, detect_flat_base, detect_tight_flag]:
        try:
            p = fn(df, vol20)
            if p and p.confidence >= scoring.pattern_min_confidence:
                candidates.append(p)
        except Exception as e:
            log.debug("Pattern detection error (%s): %s", fn.__name__, e)

    if not candidates:
        return None

    priority = {"VCP": 0, "Darvas": 1, "FlatBase": 2, "TightFlag": 3}
    # Sort by confidence desc, then by priority
    candidates.sort(key=lambda p: (-p.confidence, priority.get(p.name, 9)))
    return candidates[0]
