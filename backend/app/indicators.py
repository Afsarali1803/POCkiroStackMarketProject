"""
All technical indicator math — pure functions on pandas DataFrames.
No look-ahead: every function operates only on bars up to as_of.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
from typing import List, Dict, Tuple


# ─── Bar normalisation ────────────────────────────────────────────────────────

def bars_to_df(bars: List[Dict]) -> pd.DataFrame:
    """Convert raw API bar list to a clean DataFrame indexed by date."""
    if not bars:
        return pd.DataFrame()
    df = pd.DataFrame(bars)
    # Polygon uses 't' (epoch ms), 'o','h','l','c','v'
    df["date"] = pd.to_datetime(df["t"], unit="ms", utc=True).dt.tz_convert("America/New_York").dt.date
    df = df.sort_values("date").drop_duplicates("date").reset_index(drop=True)
    df = df.rename(columns={"o": "open", "h": "high", "l": "low", "c": "close", "v": "volume"})
    for col in ["open", "high", "low", "close", "volume"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df[["date", "open", "high", "low", "close", "volume"]]


# ─── Moving averages ──────────────────────────────────────────────────────────

def sma(series: pd.Series, window: int) -> pd.Series:
    return series.rolling(window, min_periods=window).mean()


def ema(series: pd.Series, span: int) -> pd.Series:
    return series.ewm(span=span, adjust=False, min_periods=span).mean()


def sma_slope(series: pd.Series, window: int, lookback: int = 21) -> pd.Series:
    """Slope = (MA_today - MA_N_bars_ago) / MA_N_bars_ago."""
    ma = sma(series, window)
    shifted = ma.shift(lookback)
    return (ma - shifted) / shifted.replace(0, np.nan)


# ─── Weekly resampling ────────────────────────────────────────────────────────

def resample_weekly(df: pd.DataFrame) -> pd.DataFrame:
    """ISO-week Monday-open, Friday-close OHLCV resampling."""
    if df.empty:
        return df
    df2 = df.copy()
    df2["date"] = pd.to_datetime(df2["date"])
    df2 = df2.set_index("date")
    weekly = df2.resample("W-FRI").agg(
        open=("open", "first"),
        high=("high", "max"),
        low=("low", "min"),
        close=("close", "last"),
        volume=("volume", "sum"),
    ).dropna(subset=["close"])
    weekly.index.name = "date"
    return weekly.reset_index()


# ─── ATR ─────────────────────────────────────────────────────────────────────

def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Wilder's ATR."""
    high = df["high"]
    low = df["low"]
    prev_close = df["close"].shift(1)
    tr = pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low - prev_close).abs(),
    ], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()


# ─── Volume metrics ───────────────────────────────────────────────────────────

def vol_avg(df: pd.DataFrame, window: int = 20) -> pd.Series:
    return df["volume"].rolling(window, min_periods=window).mean()


def rvol(df: pd.DataFrame, window: int = 20) -> pd.Series:
    avg = vol_avg(df, window)
    return df["volume"] / avg.replace(0, np.nan)


# ─── 52-week high/low ─────────────────────────────────────────────────────────

def rolling_high(series: pd.Series, window: int = 252) -> pd.Series:
    return series.rolling(window, min_periods=1).max()


def rolling_low(series: pd.Series, window: int = 252) -> pd.Series:
    return series.rolling(window, min_periods=1).min()


# ─── RS line & rank ───────────────────────────────────────────────────────────

def rs_line(stock_close: pd.Series, spy_close: pd.Series) -> pd.Series:
    """Relative strength ratio: stock / SPY (aligned by index)."""
    aligned_spy = spy_close.reindex(stock_close.index, method="ffill")
    return stock_close / aligned_spy.replace(0, np.nan)


def return_63d(close: pd.Series) -> float:
    """63-trading-day return for RS rank computation."""
    if len(close) < 64:
        return 0.0
    return float(close.iloc[-1] / close.iloc[-64] - 1)


# ─── RMV15 ────────────────────────────────────────────────────────────────────

def rmv15(df: pd.DataFrame, lookback: int = 60) -> float:
    """
    Rolling 15-bar stdev of log returns, percentile-ranked against
    the ticker's own prior `lookback` bars of stdev values. 0=tightest, 100=widest.
    """
    if len(df) < 15 + lookback:
        return 50.0  # neutral default
    log_ret = np.log(df["close"] / df["close"].shift(1)).dropna()
    stdevs = log_ret.rolling(15).std().dropna()
    if len(stdevs) < lookback + 1:
        return 50.0
    history = stdevs.iloc[-(lookback + 1):-1].values
    current = float(stdevs.iloc[-1])
    pct = float(np.sum(history < current) / len(history) * 100)
    return round(pct, 1)


# ─── MACD weekly ─────────────────────────────────────────────────────────────

def macd_histogram(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.Series:
    fast_ema = close.ewm(span=fast, adjust=False).mean()
    slow_ema = close.ewm(span=slow, adjust=False).mean()
    macd_line = fast_ema - slow_ema
    signal_line = macd_line.ewm(span=signal, adjust=False).mean()
    return macd_line - signal_line


# ─── Elder Weekly Impulse ─────────────────────────────────────────────────────

def elder_weekly_impulse(weekly_df: pd.DataFrame) -> Tuple[str, str]:
    """
    Returns (current_color, prior_color): GREEN / RED / BLUE.
    GREEN = EMA13 rising AND MACD hist rising.
    RED   = both falling.
    BLUE  = mixed.
    """
    if len(weekly_df) < 30:
        return "BLUE", "BLUE"
    close = weekly_df["close"]
    ema13 = ema(close, 13)
    hist = macd_histogram(close)

    def color(i: int) -> str:
        ema_rising = ema13.iloc[i] > ema13.iloc[i - 1]
        hist_rising = hist.iloc[i] > hist.iloc[i - 1]
        if ema_rising and hist_rising:
            return "GREEN"
        if not ema_rising and not hist_rising:
            return "RED"
        return "BLUE"

    current = color(-1)
    prior = color(-2)
    return current, prior


# ─── Compute all indicators for a ticker df ───────────────────────────────────

def compute_indicators(df: pd.DataFrame, spy_df: pd.DataFrame) -> Dict:
    """
    Returns a flat dict of latest indicator values.
    All computed strictly on rows up to and including the last row (as_of).
    """
    if df.empty or len(df) < 20:
        return {}

    close = df["close"]
    idx = len(df) - 1  # latest bar index

    sma10_s  = sma(close, 10)
    sma20_s  = sma(close, 20)
    sma50_s  = sma(close, 50)
    sma150_s = sma(close, 150)
    sma200_s = sma(close, 200)

    vol20 = vol_avg(df, 20)
    atr14 = atr(df, 14)

    high52 = rolling_high(close, 252)
    low52  = rolling_low(close, 252)

    weekly_df = resample_weekly(df)
    elder_cur, elder_prior = elder_weekly_impulse(weekly_df)

    # Weekly EMA13 (last value)
    weekly_ema13 = ema(weekly_df["close"], 13) if len(weekly_df) >= 13 else pd.Series([np.nan])

    # SPY EMA21 is computed by the scanner; pass None-safe defaults here
    spy_close_aligned = spy_df["close"] if spy_df is not None and not spy_df.empty else pd.Series(dtype=float)

    rs_ratio = rs_line(close, spy_close_aligned.reindex(range(len(close)), fill_value=np.nan)) if not spy_close_aligned.empty else pd.Series([np.nan] * len(close))

    return {
        "close":        float(close.iloc[idx]),
        "sma10":        float(sma10_s.iloc[idx])  if not np.isnan(sma10_s.iloc[idx])  else None,
        "sma20":        float(sma20_s.iloc[idx])  if not np.isnan(sma20_s.iloc[idx])  else None,
        "sma50":        float(sma50_s.iloc[idx])  if not np.isnan(sma50_s.iloc[idx])  else None,
        "sma150":       float(sma150_s.iloc[idx]) if not np.isnan(sma150_s.iloc[idx]) else None,
        "sma200":       float(sma200_s.iloc[idx]) if not np.isnan(sma200_s.iloc[idx]) else None,
        "sma50_slope":  float(sma_slope(close, 50).iloc[idx])  if idx >= 21 else 0.0,
        "sma200_slope": float(sma_slope(close, 200).iloc[idx]) if idx >= 21 else 0.0,
        "sma20_slope":  float(sma_slope(close, 20).iloc[idx])  if idx >= 21 else 0.0,
        "sma150_slope": float(sma_slope(close, 150).iloc[idx]) if idx >= 21 else 0.0,
        "vol_avg20":    float(vol20.iloc[idx]) if not np.isnan(vol20.iloc[idx]) else None,
        "rvol_today":   float(rvol(df).iloc[idx]),
        "atr_14":       float(atr14.iloc[idx]) if not np.isnan(atr14.iloc[idx]) else None,
        "high_52w":     float(high52.iloc[idx]),
        "low_52w":      float(low52.iloc[idx]),
        "rmv15":        rmv15(df),
        "elder_color":  elder_cur,
        "elder_prior":  elder_prior,
        "weekly_df":    weekly_df,
        "sma10_series": sma10_s,
        "sma20_series": sma20_s,
        "sma50_series": sma50_s,
        "sma150_series":sma150_s,
        "sma200_series":sma200_s,
        "vol20_series": vol20,
        "close_series": close,
        "df":           df,
    }
