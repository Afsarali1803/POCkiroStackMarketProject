"""
Async Massive/Polygon REST client.
- Retry with exponential backoff (tenacity)
- Concurrency cap via asyncio.Semaphore
- Local disk cache keyed by (ticker, date)
"""
from __future__ import annotations
import asyncio, json, logging, os, time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from app.config import settings

log = logging.getLogger(__name__)

_semaphore: asyncio.Semaphore | None = None
_api_call_counter: int = 0


def get_semaphore() -> asyncio.Semaphore:
    global _semaphore
    if _semaphore is None:
        _semaphore = asyncio.Semaphore(settings.concurrency_limit)
    return _semaphore


def reset_call_counter():
    global _api_call_counter
    _api_call_counter = 0


def get_call_count() -> int:
    return _api_call_counter


# ─── Cache helpers ────────────────────────────────────────────────────────────

def _cache_path(key: str) -> Path:
    p = Path(settings.cache_dir) / f"{key}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _cache_read(key: str) -> Optional[Any]:
    p = _cache_path(key)
    if p.exists():
        try:
            return json.loads(p.read_text())
        except Exception:
            pass
    return None


def _cache_write(key: str, data: Any):
    _cache_path(key).write_text(json.dumps(data))


# ─── HTTP client factory ──────────────────────────────────────────────────────

def _headers() -> Dict[str, str]:
    return {"Authorization": f"Bearer {settings.polygon_token}"}


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, httpx.TimeoutException):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in (429, 500, 502, 503, 504)
    return False


@retry(
    stop=stop_after_attempt(4),
    wait=wait_exponential(multiplier=2, min=1, max=16),
    retry=retry_if_exception_type((httpx.TimeoutException, httpx.HTTPStatusError)),
    reraise=True,
)
async def _get(client: httpx.AsyncClient, url: str, params: Dict = None) -> Dict:
    global _api_call_counter
    async with get_semaphore():
        _api_call_counter += 1
        r = await client.get(url, params=params or {}, headers=_headers(), timeout=10.0)
        if r.status_code == 429:
            # Raise so tenacity retries with backoff
            raise httpx.HTTPStatusError("rate limited", request=r.request, response=r)
        r.raise_for_status()
        return r.json()


# ─── Tickers reference ────────────────────────────────────────────────────────

async def fetch_active_tickers(client: httpx.AsyncClient) -> List[Dict]:
    """Paginate through all active US common stocks."""
    cache_key = f"tickers_active_{datetime.utcnow().strftime('%Y%m%d')}"
    cached = _cache_read(cache_key)
    if cached:
        return cached

    results = []
    url = f"{settings.massive_base_url}/v3/reference/tickers"
    params = {"market": "stocks", "type": "CS", "active": "true", "limit": 1000}
    while url:
        data = await _get(client, url, params)
        results.extend(data.get("results", []))
        next_url = data.get("next_url")
        if next_url:
            url = next_url
            params = {}   # next_url already contains all params
        else:
            break

    _cache_write(cache_key, results)
    return results


# ─── Daily bars ───────────────────────────────────────────────────────────────

async def fetch_daily_bars(
    client: httpx.AsyncClient,
    ticker: str,
    from_date: str,
    to_date: str,
) -> List[Dict]:
    """
    Fetch adjusted daily OHLCV bars.
    Returns list of dicts with keys: t (epoch ms), o, h, l, c, v, vw.
    Uses local cache; fetches only the delta.
    """
    cache_key = f"bars_{ticker}_{from_date}_{to_date}"
    cached = _cache_read(cache_key)
    if cached:
        return cached

    url = (
        f"{settings.massive_base_url}/v2/aggs/ticker/{ticker}/range/1/day"
        f"/{from_date}/{to_date}"
    )
    params = {"adjusted": "true", "sort": "asc", "limit": 50000}
    try:
        data = await _get(client, url, params)
        bars = data.get("results", [])
        if bars:
            _cache_write(cache_key, bars)
        return bars
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            log.warning("No data for %s", ticker)
            return []
        raise


# ─── Grouped daily (for universe liquidity snap) ──────────────────────────────

async def fetch_grouped_daily(client: httpx.AsyncClient, date_str: str) -> List[Dict]:
    cache_key = f"grouped_{date_str}"
    cached = _cache_read(cache_key)
    if cached:
        return cached

    url = f"{settings.massive_base_url}/v2/aggs/grouped/locale/us/market/stocks/{date_str}"
    params = {"adjusted": "true"}
    try:
        data = await _get(client, url, params)
        results = data.get("results", [])
        _cache_write(cache_key, results)
        return results
    except Exception as e:
        log.error("Grouped daily fetch failed for %s: %s", date_str, e)
        return []


# ─── Ticker detail (sector) ───────────────────────────────────────────────────

async def fetch_ticker_detail(client: httpx.AsyncClient, ticker: str) -> Dict:
    cache_key = f"detail_{ticker}"
    cached = _cache_read(cache_key)
    if cached:
        return cached

    url = f"{settings.massive_base_url}/v3/reference/tickers/{ticker}"
    try:
        data = await _get(client, url)
        result = data.get("results", {})
        _cache_write(cache_key, result)
        return result
    except Exception:
        return {}


# ─── Earnings calendar (best-effort) ─────────────────────────────────────────

async def fetch_upcoming_earnings(
    client: httpx.AsyncClient, ticker: str, from_date: str, to_date: str
) -> List[str]:
    """Returns list of earnings date strings. Empty list = none found (not error)."""
    cache_key = f"earnings_{ticker}_{from_date}_{to_date}"
    cached = _cache_read(cache_key)
    if cached is not None:
        return cached

    url = f"{settings.massive_base_url}/vX/reference/financials"
    params = {"ticker": ticker, "filing_date.gte": from_date, "filing_date.lte": to_date, "limit": 10}
    try:
        data = await _get(client, url, params)
        dates = [r.get("filing_date", "") for r in data.get("results", []) if r.get("filing_date")]
        _cache_write(cache_key, dates)
        return dates
    except Exception as e:
        log.warning("Earnings fetch failed for %s: %s", ticker, e)
        return []
