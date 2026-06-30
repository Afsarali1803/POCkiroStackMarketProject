"""
Pydantic request/response schemas — single source of truth for API contract.
"""
from __future__ import annotations
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


# ─── Request ────────────────────────────────────────────────────────────────

class ScanRequest(BaseModel):
    as_of: Optional[str] = Field(None, description="YYYY-MM-DD trading date (ET). Defaults to last closed session.")
    top_n: int = Field(20, ge=1, le=200)
    min_score: int = Field(65, ge=0, le=100)
    max_per_sector: int = Field(3, ge=1)
    exclude: List[str] = Field(default_factory=list)
    request_id: Optional[str] = None
    mode: str = Field("live", pattern="^(live|backtest)$")
    dry_run: bool = False
    debug: bool = Field(False, description="Include per-ticker pipeline traces.")
    relaxed_mode: bool = Field(False, description="Bypass hard filters, stage2, and confluence gates. Returns all tickers ranked by score with failure reasons. Use for testing.")
    tickers: Optional[List[str]] = Field(None, description="If provided, scan only these tickers.")
    ignore_regime: bool = Field(False, description="Skip regime score penalty; regime still calculated and returned.")


# ─── Sub-result models ───────────────────────────────────────────────────────

class PatternResult(BaseModel):
    name: str
    confirmed: bool
    confidence: float
    pivot: float
    base_height: float
    base_low: float


class HardFilterResult(BaseModel):
    H1_above_sma200: bool
    H2_dist_above_52w_low: bool
    H3_dist_below_52w_high: bool
    H4_no_close_below_sma50_last5: bool
    H5_earnings_clear: bool
    failing_rule: Optional[str] = None


class Stage2Result(BaseModel):
    is_stage2: bool
    close_gt_sma50_gt_sma200: bool
    sma50_slope_ok: bool
    sma200_slope_ok: bool
    low52w_mult_ok: bool
    high52w_mult_ok: bool


class ExtensionResult(BaseModel):
    severity: int
    chasing: bool
    flags: List[str]


class StrategyResult(BaseModel):
    minervini_pass: bool
    minervini_pass_count: int
    minervini_checks: Dict[str, bool]
    stine_pass: bool
    elder_pass: bool
    elder_color: str        # GREEN / BLUE / RED
    confluence_count: int
    confluence_ok: bool


class ScoreBreakdown(BaseModel):
    volume_subscore: float
    structure_subscore: float
    pattern_subscore: float
    rs_subscore: float
    composite_score: float
    final_score: float
    elder_weekly_points: float


# ─── Failed ticker ────────────────────────────────────────────────────────────

class TickerRejection(BaseModel):
    symbol: str
    rejection_stage: str            # hard_filter | stage2 | confluence | trade_geometry | score | error
    rejection_reason: str           # short code, e.g. H1_CLOSE_BELOW_SMA200
    detail: str                     # human-readable sentence
    composite_score: Optional[float] = None
    final_score: Optional[float] = None
    minervini_pass_count: Optional[int] = None
    elder_color: Optional[str] = None
    rs_rank: Optional[float] = None
    stine_pass: Optional[bool] = None
    volume_subscore: Optional[float] = None


# ─── Debug trace ──────────────────────────────────────────────────────────────

class TickerDebugTrace(BaseModel):
    symbol: str
    sector: str
    rs_rank: float
    hard_filter_pass: bool
    hard_filter_fail_reason: Optional[str] = None
    stage2_pass: bool
    confluence_pass: bool
    confluence_count: int
    close: Optional[float] = None
    sma50: Optional[float] = None
    sma200: Optional[float] = None
    sma50_slope_pct: Optional[float] = None
    rvol: Optional[float] = None
    elder_color: Optional[str] = None
    composite_score: Optional[float] = None
    final_score: Optional[float] = None
    volume_subscore: Optional[float] = None
    structure_subscore: Optional[float] = None
    pattern_subscore: Optional[float] = None
    rs_subscore: Optional[float] = None
    minervini_pass: Optional[bool] = None
    minervini_pass_count: Optional[int] = None
    stine_pass: Optional[bool] = None
    pattern_name: Optional[str] = None
    pattern_confirmed: Optional[bool] = None
    pattern_confidence: Optional[float] = None
    rejection_stage: str = "passed"
    rejection_reason: Optional[str] = None


# ─── Candidate ───────────────────────────────────────────────────────────────

class Candidate(BaseModel):
    symbol: str
    sector: str
    signal: str
    final_score: float
    composite_score: float
    stage: int
    pattern: Optional[PatternResult] = None
    strategies_passing: List[str]
    minervini_pass_count: int
    rs_rank: float
    rmv15: float
    rvol_today: float
    atr_14: float
    extension_severity: int
    chasing: bool
    entry_zone: List[float]
    stop: float
    risk_pct: float
    target_1: float
    target_2: float
    position_size_hint_pct_account: float
    thesis: str
    failed_reason: Optional[str] = None   # populated in relaxed mode when gates were bypassed
    hard_filters: Optional[HardFilterResult] = None
    stage2_detail: Optional[Stage2Result] = None
    extension_detail: Optional[ExtensionResult] = None
    strategy_detail: Optional[StrategyResult] = None
    score_breakdown: Optional[ScoreBreakdown] = None


# ─── Scan result ─────────────────────────────────────────────────────────────

class ScanResult(BaseModel):
    scan_id: str
    as_of: str
    horizon_days: int = 30
    config_hash: str
    market_regime: str
    spy_close: float
    spy_ema21: float
    universe_size_after_liquidity: int
    candidates_passing_all_gates: int
    candidates_returned: int
    api_calls_used: int
    results: List[Candidate]
    failed_tickers: List[TickerRejection] = Field(default_factory=list)
    debug_traces: Optional[List[TickerDebugTrace]] = None


# ─── Error / Health ───────────────────────────────────────────────────────────

class ErrorResponse(BaseModel):
    error_code: str
    message: str
    request_id: str
    partial_results_available: bool = False
    details: Dict[str, Any] = Field(default_factory=dict)


class HealthResponse(BaseModel):
    status: str
    as_of: str
