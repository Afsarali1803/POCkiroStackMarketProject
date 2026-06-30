"""
Extension/chase guardrail and entry/stop/target calculation.
"""
from __future__ import annotations
from typing import Dict, List, Optional, Tuple

import numpy as np

from app.config import scoring
from app.models import ExtensionResult, PatternResult


def run_extension_check(ind: Dict, pattern: Optional[PatternResult]) -> ExtensionResult:
    """
    Compute extension severity and chase flag per §13.
    """
    close   = ind.get("close", 0)
    sma20   = ind.get("sma20") or close
    sma50   = ind.get("sma50") or close
    df      = ind.get("df")
    pivot   = pattern.pivot if pattern else close

    severity = 0
    flags: List[str] = []

    # 5-day % change >= 10% → +1
    if df is not None and len(df) >= 6:
        close_5d_ago = float(df["close"].iloc[-6])
        change_5d = (close - close_5d_ago) / close_5d_ago if close_5d_ago > 0 else 0
        if change_5d >= scoring.chase_5d_pct:
            severity += 1
            flags.append(f"5d_change={change_5d:.1%}")

    # 10-day % change >= 15% → +2
    if df is not None and len(df) >= 11:
        close_10d_ago = float(df["close"].iloc[-11])
        change_10d = (close - close_10d_ago) / close_10d_ago if close_10d_ago > 0 else 0
        if change_10d >= scoring.chase_10d_pct:
            severity += 2
            flags.append(f"10d_change={change_10d:.1%}")

    # Close > 10% above SMA20 → +1
    if sma20 and (close - sma20) / sma20 > scoring.chase_above_sma20_pct:
        severity += 1
        flags.append(f"above_sma20={((close-sma20)/sma20):.1%}")

    # Close > 15% above SMA50 → +1
    if sma50 and (close - sma50) / sma50 > scoring.chase_above_sma50_pct:
        severity += 1
        flags.append(f"above_sma50={((close-sma50)/sma50):.1%}")

    # Close > 5% above pattern pivot → +2 + chasing=True
    chasing = False
    if pivot and pivot > 0 and (close - pivot) / pivot > scoring.chase_above_pivot_pct:
        severity += 2
        chasing = True
        flags.append(f"above_pivot={((close-pivot)/pivot):.1%}")

    return ExtensionResult(severity=severity, chasing=chasing, flags=flags)


def compute_entry_stop_targets(
    pattern: PatternResult,
    ind: Dict,
) -> Optional[Dict]:
    """
    Returns dict with entry_zone, stop, risk_pct, target_1, target_2,
    position_size_hint_pct_account.
    Returns None if geometry is invalid (INVALID_STOP_GEOMETRY or RISK_TOO_WIDE).
    """
    pivot      = pattern.pivot
    base_height = pattern.base_height
    base_low   = pattern.base_low
    sma50      = ind.get("sma50") or (pivot * 0.90)
    atr14      = ind.get("atr_14") or (pivot * 0.02)

    # Entry zone
    entry_lower = round(pivot * (1 + scoring.entry_lower_offset), 4)
    entry_upper = round(pivot * (1 + scoring.entry_upper_offset), 4)
    entry_mid   = (entry_lower + entry_upper) / 2

    # Stop
    stop_candidate = max(
        min(base_low, sma50) * scoring.stop_sma50_buffer,
        entry_mid - scoring.stop_atr_multiplier * atr14,
    )
    stop = round(stop_candidate, 4)

    # Guard: stop must be below entry
    if stop >= entry_mid * 0.99:
        return {"reject_reason": "INVALID_STOP_GEOMETRY"}

    # Risk check
    risk_pct = (entry_mid - stop) / entry_mid
    if risk_pct > scoring.risk_per_trade_max:
        return {"reject_reason": "RISK_TOO_WIDE"}

    # Targets
    target_1 = round(entry_mid + scoring.target1_multiplier * base_height, 4)
    target_2 = round(entry_mid + scoring.target2_multiplier * base_height, 4)

    # Position size hint: sized so entry-to-stop = 1% of account
    pos_hint = round(scoring.account_risk_pct / (risk_pct + 1e-9), 4)

    return {
        "entry_zone":                     [entry_lower, entry_upper],
        "stop":                           stop,
        "risk_pct":                       round(risk_pct * 100, 2),
        "target_1":                       target_1,
        "target_2":                       target_2,
        "position_size_hint_pct_account": round(min(pos_hint, 0.20), 4),
        "reject_reason":                  None,
    }
