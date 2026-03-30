"""Yahoo Finance market data provider for stocks."""

import logging
from typing import Any

import httpx

from app.market.base import BaseMarketProvider

logger = logging.getLogger(__name__)

# Yahoo Finance v8 API (no auth needed)
YAHOO_BASE = "https://query1.finance.yahoo.com/v8/finance"


class YahooFinanceProvider(BaseMarketProvider):
    """Fetch stock prices from Yahoo Finance."""

    async def get_price(self, symbol: str = "MSFT") -> dict[str, Any]:
        """Get current price and 24h stats."""
        from app.registry import get_provider_id
        ticker = get_provider_id(symbol)

        try:
            async with httpx.AsyncClient(timeout=10, headers={"User-Agent": "Mozilla/5.0"}) as client:
                resp = await client.get(
                    f"{YAHOO_BASE}/chart/{ticker}",
                    params={"interval": "1d", "range": "2d"},
                )
                resp.raise_for_status()
                data = resp.json()

            result = data.get("chart", {}).get("result", [{}])[0]
            meta = result.get("meta", {})
            price = meta.get("regularMarketPrice", 0.0)
            prev_close = meta.get("previousClose", meta.get("chartPreviousClose", price))

            change = price - prev_close if prev_close else 0
            change_pct = (change / prev_close * 100) if prev_close else 0

            indicators = result.get("indicators", {}).get("quote", [{}])[0]
            volumes = indicators.get("volume", [0])
            highs = indicators.get("high", [0])
            lows = indicators.get("low", [0])

            volume = volumes[-1] if volumes else 0
            high = highs[-1] if highs else 0
            low = lows[-1] if lows else 0

            return {
                "symbol": symbol,
                "price": price,
                "volume_24h": volume or 0,
                "price_change_pct_24h": change_pct,
                "price_change_24h": change,
                "high_24h": high or 0,
                "low_24h": low or 0,
                "source": "yahoo",
            }

        except Exception as e:
            logger.error(f"Yahoo Finance error for {symbol}: {e}")
            return {
                "symbol": symbol,
                "price": 0.0,
                "volume_24h": 0.0,
                "price_change_pct_24h": 0.0,
                "price_change_24h": 0.0,
                "high_24h": 0.0,
                "low_24h": 0.0,
                "source": "yahoo",
            }
