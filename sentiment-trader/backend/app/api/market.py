import time
import logging
from datetime import datetime

import httpx
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.market_data import MarketData
from app.market.coingecko import CoinGeckoProvider, COINGECKO_IDS
from app.schemas.market import MarketDataResponse

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/market", tags=["market"])

# Simple in-memory cache: key -> (data, timestamp)
_cache: dict[str, tuple[dict, float]] = {}
CACHE_TTL = 60  # seconds


def _get_cached(key: str) -> dict | None:
    if key in _cache:
        data, ts = _cache[key]
        if time.time() - ts < CACHE_TTL:
            return data
    return None


def _set_cache(key: str, data: dict):
    _cache[key] = (data, time.time())


@router.get("/fear-greed/index")
async def get_fear_greed(symbol: str = Query("BTCUSD")):
    """Get Fear & Greed Index — crypto (alternative.me) or stocks (VIX)."""
    from app.registry import get_fgi_source

    fgi_source = get_fgi_source(symbol.upper())
    cache_key = f"fear_greed:{fgi_source}"
    cached = _get_cached(cache_key)
    if cached:
        return cached

    try:
        async with httpx.AsyncClient(timeout=10, headers={"User-Agent": "Mozilla/5.0"}) as client:
            if fgi_source == "vix":
                resp = await client.get(
                    "https://query1.finance.yahoo.com/v8/finance/chart/%5EVIX",
                    params={"interval": "1d", "range": "30d"},
                )
                resp.raise_for_status()
                chart = resp.json().get("chart", {}).get("result", [{}])[0]
                closes = chart.get("indicators", {}).get("quote", [{}])[0].get("close", [])
                timestamps = chart.get("timestamp", [])

                current_vix = closes[-1] if closes else 20
                current_value = max(0, min(100, int(100 - current_vix * 2)))
                if current_value <= 25: label = "Extreme Fear"
                elif current_value <= 45: label = "Fear"
                elif current_value <= 55: label = "Neutral"
                elif current_value <= 75: label = "Greed"
                else: label = "Extreme Greed"

                history = []
                for t, c in zip(timestamps, closes):
                    if c is not None:
                        v = max(0, min(100, int(100 - c * 2)))
                        history.append({"value": v, "label": "", "timestamp": t * 1000})

                result = {"current": {"value": current_value, "label": label}, "history": history, "source": "VIX"}

            else:  # alternative.me (crypto default)
                resp = await client.get("https://api.alternative.me/fng/?limit=30")
                resp.raise_for_status()
                raw = resp.json()
                entries = raw.get("data", [])
                result = {
                    "current": {
                        "value": int(entries[0]["value"]) if entries else 0,
                        "label": entries[0].get("value_classification", "Unknown") if entries else "Unknown",
                    },
                    "history": [
                        {"value": int(e["value"]), "label": e.get("value_classification", ""), "timestamp": int(e["timestamp"]) * 1000}
                        for e in entries
                    ],
                    "source": "Crypto FGI",
                }

        _set_cache(cache_key, result)
        return result

    except Exception:
        return {"current": {"value": 0, "label": "Unknown"}, "history": [], "source": "unknown"}


@router.get("/{symbol}", response_model=MarketDataResponse)
async def get_market_data(symbol: str, db: AsyncSession = Depends(get_db)):
    cache_key = f"price:{symbol.upper()}"
    cached = _get_cached(cache_key)
    if cached:
        return MarketDataResponse(**cached)

    from app.market.router import get_market_provider
    provider = get_market_provider(symbol.upper())
    data = await provider.get_price(symbol.upper())

    response = {
        "symbol": symbol.upper(),
        "price": data["price"],
        "volume_24h": data["volume_24h"],
        "price_change_24h": data["price_change_24h"],
        "price_change_pct_24h": data["price_change_pct_24h"],
        "high_24h": data["high_24h"],
        "low_24h": data["low_24h"],
        "source": data["source"],
        "recorded_at": datetime.utcnow(),
    }
    _set_cache(cache_key, response)

    # Store snapshot (don't save every cached hit)
    snapshot = MarketData(**{k: v for k, v in response.items() if k != "recorded_at"}, recorded_at=response["recorded_at"])
    db.add(snapshot)
    await db.commit()

    return MarketDataResponse(**response)


@router.get("/{symbol}/chart")
async def get_price_chart(
    symbol: str,
    days: int = Query(7, ge=1, le=365),
):
    cache_key = f"chart:{symbol.upper()}:{days}"
    cached = _get_cached(cache_key)
    if cached:
        return cached

    from app.registry import get_provider_type, get_provider_id

    provider_type = get_provider_type(symbol.upper())
    provider_id = get_provider_id(symbol.upper())

    try:
        async with httpx.AsyncClient(timeout=10, headers={"User-Agent": "Mozilla/5.0"}) as client:
            if provider_type == "yahoo":
                resp = await client.get(
                    f"https://query1.finance.yahoo.com/v8/finance/chart/{provider_id}",
                    params={"interval": "1h" if days <= 7 else "1d", "range": f"{days}d"},
                )
                resp.raise_for_status()
                result_data = resp.json().get("chart", {}).get("result", [{}])[0]
                timestamps = result_data.get("timestamp", [])
                closes = result_data.get("indicators", {}).get("quote", [{}])[0].get("close", [])
                prices = [{"time": t * 1000, "price": round(c, 2)} for t, c in zip(timestamps, closes) if c]
            else:
                resp = await client.get(
                    f"https://api.coingecko.com/api/v3/coins/{provider_id}/market_chart",
                    params={"vs_currency": "usd", "days": days},
                )
                resp.raise_for_status()
                data = resp.json()
                prices = [{"time": p[0], "price": round(p[1], 2)} for p in data.get("prices", [])]

        result = {"symbol": symbol.upper(), "days": days, "prices": prices}
        _set_cache(cache_key, result)
        return result

    except Exception:
        return {"symbol": symbol.upper(), "days": days, "prices": []}


@router.get("/{symbol}/ohlc")
async def get_ohlc(
    symbol: str,
    days: int = Query(7, ge=1, le=365),
):
    cache_key = f"ohlc:{symbol.upper()}:{days}"
    cached = _get_cached(cache_key)
    if cached:
        return cached

    from app.registry import get_provider_type, get_provider_id

    provider_type = get_provider_type(symbol.upper())
    provider_id = get_provider_id(symbol.upper())

    try:
        async with httpx.AsyncClient(timeout=10, headers={"User-Agent": "Mozilla/5.0"}) as client:
            if provider_type == "yahoo":
                interval = "1h" if days <= 7 else "1d"
                resp = await client.get(
                    f"https://query1.finance.yahoo.com/v8/finance/chart/{provider_id}",
                    params={"interval": interval, "range": f"{days}d"},
                )
                resp.raise_for_status()
                result_data = resp.json().get("chart", {}).get("result", [{}])[0]
                timestamps = result_data.get("timestamp", [])
                quote = result_data.get("indicators", {}).get("quote", [{}])[0]
                opens = quote.get("open", [])
                highs = quote.get("high", [])
                lows = quote.get("low", [])
                closes = quote.get("close", [])
                candles = [
                    {"time": t * 1000, "open": o, "high": h, "low": l, "close": c}
                    for t, o, h, l, c in zip(timestamps, opens, highs, lows, closes)
                    if all(v is not None for v in (o, h, l, c))
                ]
            else:
                resp = await client.get(
                    f"https://api.coingecko.com/api/v3/coins/{provider_id}/ohlc",
                    params={"vs_currency": "usd", "days": days},
                )
                resp.raise_for_status()
                data = resp.json()
                candles = [
                    {"time": c[0], "open": c[1], "high": c[2], "low": c[3], "close": c[4]}
                    for c in data
                ]

        result = {"symbol": symbol.upper(), "days": days, "candles": candles}
        _set_cache(cache_key, result)
        return result

    except Exception:
        return {"symbol": symbol.upper(), "days": days, "candles": []}
