"""
Central configuration — all thresholds live here, no magic numbers in business logic.
"""
from pydantic_settings import BaseSettings
from pydantic import Field
import hashlib, json


class ScoringConfig:
    # Composite score weights
    weight_volume: float = 0.40
    weight_structure: float = 0.30
    weight_pattern: float = 0.20
    weight_rs: float = 0.10

    # Final ranking score weights
    final_weight_composite: float = 0.40
    final_weight_minervini: float = 0.20
    final_weight_rmv15: float = 0.15
    final_weight_rs_rank: float = 0.15
    final_weight_elder: float = 0.10

    # Signal thresholds
    signal_buy_threshold: int = 70
    signal_watch_threshold: int = 50

    # RS rank thresholds
    rs_rank_tier1: int = 80   # → 10 pts
    rs_rank_tier2: int = 70   # → 7 pts
    rs_rank_tier3: int = 50   # → 4 pts

    # Pattern confidence minimum
    pattern_min_confidence: float = 0.4

    # Extension/chase thresholds
    chase_5d_pct: float = 0.10
    chase_10d_pct: float = 0.15
    chase_above_sma20_pct: float = 0.10
    chase_above_sma50_pct: float = 0.15
    chase_above_pivot_pct: float = 0.05
    chase_score_penalty: int = 20

    # Entry/stop/target
    entry_lower_offset: float = 0.001   # pivot + 0.1%
    entry_upper_offset: float = 0.02    # pivot × 1.02
    stop_atr_multiplier: float = 2.0
    stop_sma50_buffer: float = 0.999
    risk_per_trade_max: float = 0.07    # 7%
    target1_multiplier: float = 1.0
    target2_multiplier: float = 1.5
    account_risk_pct: float = 0.01      # 1% per trade

    # Stage 2 thresholds
    stage2_sma50_slope_min: float = 0.003   # +0.3%
    stage2_sma200_slope_min: float = 0.0
    stage2_low52w_mult: float = 1.30
    stage2_high52w_mult: float = 0.75

    # Hard filter
    h2_dist_above_52w_low: float = 0.50
    h3_dist_below_52w_high: float = 0.35

    # Regime overlay
    regime_penalty_multiplier: float = 0.65
    regime_ema_lookback: int = 5

    # Universe / liquidity
    min_price: float = 10.0
    min_avg_dollar_volume_m: float = 20.0   # $20M
    min_history_days: int = 150

    # Portfolio cap
    portfolio_cap_pct: float = 0.12

    # Minervini
    minervini_min_pass: int = 6
    minervini_rs_rank_min: int = 70

    # Stine
    stine_high52w_pct_from_high_max: float = 0.25

    # VCP
    vcp_min_bars: int = 30
    vcp_max_contractions: int = 3
    vcp_min_contraction_depth: float = 0.10
    vcp_volume_confirm_mult: float = 2.0

    # Flat Base
    flat_base_min_bars: int = 20
    flat_base_max_bars: int = 120
    flat_base_range_pct_max: float = 0.15
    flat_base_volume_confirm_mult: float = 1.5

    # Darvas
    darvas_prior_advance_min: float = 0.08
    darvas_min_bars: int = 3
    darvas_max_bars: int = 40
    darvas_max_depth: float = 0.15
    darvas_volume_confirm_mult: float = 1.5

    # Tight Flag
    flag_pole_min_pct: float = 0.08
    flag_pole_lookback: int = 15
    flag_max_retrace: float = 0.50
    flag_max_bars: int = 20
    flag_volume_confirm_mult: float = 1.5


class Settings(BaseSettings):
    polygon_token: str = Field(default="", env="POLYGON_TOKEN")
    concurrency_limit: int = Field(default=5, env="CONCURRENCY_LIMIT")
    cache_dir: str = Field(default=".cache", env="CACHE_DIR")
    log_level: str = Field(default="INFO", env="LOG_LEVEL")
    massive_base_url: str = "https://api.polygon.io"  # swap to https://api.massive.com when live

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
scoring = ScoringConfig()


def get_config_hash() -> str:
    """SHA-256 of the active scoring config for reproducibility."""
    d = {k: v for k, v in vars(ScoringConfig).items() if not k.startswith("_")}
    return "sha256:" + hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()[:16]
