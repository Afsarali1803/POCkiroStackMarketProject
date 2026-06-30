"""
Hard filters H1-H5 and Stage 2 classification.
All logic is strictly no-look-ahead (operates only on as_of and earlier bars).
"""
from __future__ import annotations
import logging
from datetime import date, timedelta
from typing import Dict, List, Optional, Tuple

import pandas as pd
import numpy as np

from app.config import scoring
from app.models import HardFilterResult, Stage2Result

log = logging.getLogger(__name__)


def _trading_days_ahead(as_of_date: date, n: int, bar_dates: List[date]) -> List[date]:
    """Return up to n trading dates strictly after as_of_date, based on known bar_dates."""
    future = [d for d in bar_dates if d > as_of_date]
    return future[:n]


def run_hard_filters(
    ind: Dict,
    as_of_date: date,
    earnings_dates: List[str],
    earnings_data_available: bool = True,
) -> HardFilterResult:
    """
    H1: close > SMA200
    H2: close >= low_52w * 1.50  (50% above 52w low)
    H3: close <= high_52w * 0.65 (within 35% of 52w high, i.e. not more than 35% below)
    H4: no close below SMA50 in last 5 sessions
    H5: no earnings within next 10 trading days
    """
    close   = ind.get("close", 0)
    sma200  = ind.get("sma200")
    sma50   = ind.get("sma50")
    high52  = ind.get("high_52w", 0)
    low52   = ind.get("low_52w", 0)
    df: pd.DataFrame = ind.get("df", pd.DataFrame())
    sma50_s: pd.Series = ind.get("sma50_series", pd.Series(dtype=float))

    # H1
    h1 = bool(sma200 and close > sma200)

    # H2: distance above 52w low >= 50%
    h2 = bool(low52 and close >= low52 * (1 + scoring.h2_dist_above_52w_low))

    # H3: distance below 52w high <= 35%
    h3 = bool(high52 and close >= high52 * (1 - scoring.h3_dist_below_52w_high))

    # H4: no close below SMA50 in last 5 sessions (excluding ex-div gap-downs — simplified)
    h4 = True
    if not df.empty and len(sma50_s) >= 5 and sma50:
        last5_close = df["close"].iloc[-5:].values
        last5_sma50 = sma50_s.iloc[-5:].values
        for c, s in zip(last5_close, last5_sma50):
            if not np.isnan(s) and c < s:
                h4 = False
                break

    # H5: earnings not within next 10 trading days
    if not earnings_data_available:
        # Spec says hard fail if data unavailable
        h5 = False
        failing = "H5_MISSING_EARNINGS_DATA"
    else:
        h5 = True
        as_of_str = as_of_date.isoformat()
        for ed in earnings_dates:
            try:
                ed_date = date.fromisoformat(ed[:10])
                delta = (ed_date - as_of_date).days
                if 0 <= delta <= 14:   # ~10 trading days ≈ 14 calendar days
                    h5 = False
                    break
            except ValueError:
                pass
        failing = None

    # Determine first failing rule
    if not h1:
        failing = "H1_CLOSE_BELOW_SMA200"
    elif not h2:
        failing = "H2_DIST_ABOVE_52W_LOW"
    elif not h3:
        failing = "H3_DIST_BELOW_52W_HIGH"
    elif not h4:
        failing = "H4_CLOSE_BELOW_SMA50"
    elif not h5:
        failing = failing or "H5_EARNINGS_NEAR"
    else:
        failing = None

    return HardFilterResult(
        H1_above_sma200=h1,
        H2_dist_above_52w_low=h2,
        H3_dist_below_52w_high=h3,
        H4_no_close_below_sma50_last5=h4,
        H5_earnings_clear=h5,
        failing_rule=failing,
    )


def run_stage2(ind: Dict) -> Stage2Result:
    """
    Stage 2 (institutional uptrend) — all must be true:
    - close > SMA50 > SMA200
    - SMA50 slope > +0.3%
    - SMA200 slope >= 0%
    - close >= 1.30 × low_52w
    - close >= 0.75 × high_52w
    """
    close      = ind.get("close", 0)
    sma50      = ind.get("sma50")
    sma200     = ind.get("sma200")
    sma50_sl   = ind.get("sma50_slope", 0.0) or 0.0
    sma200_sl  = ind.get("sma200_slope", 0.0) or 0.0
    high52     = ind.get("high_52w", 0)
    low52      = ind.get("low_52w", 0)

    c1 = bool(sma50 and sma200 and close > sma50 and sma50 > sma200)
    c2 = sma50_sl > scoring.stage2_sma50_slope_min
    c3 = sma200_sl >= scoring.stage2_sma200_slope_min
    c4 = bool(low52 and close >= low52 * scoring.stage2_low52w_mult)
    c5 = bool(high52 and close >= high52 * scoring.stage2_high52w_mult)

    return Stage2Result(
        is_stage2=all([c1, c2, c3, c4, c5]),
        close_gt_sma50_gt_sma200=c1,
        sma50_slope_ok=c2,
        sma200_slope_ok=c3,
        low52w_mult_ok=c4,
        high52w_mult_ok=c5,
    )
