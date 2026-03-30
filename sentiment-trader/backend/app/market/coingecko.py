import logging
from typing import Any
import httpx

from app.market.base import BaseMarketProvider
from app.utils.retry import retry_with_backoff

logger = logging.getLogger(__name__)

COINGECKO_IDS = {
    "BTCUSD": "bitcoin",
    "ETHUSD": "ethereum",
    "SOLUSD": "solana",
    "BNBUSD": "binancecoin",
}


class CoinGeckoProvider(BaseMarketProvider):
    BASE_URL = "https://api.coingecko.com/api/v3"

    async def get_price(self, symbol: str = "BTCUSD") -> dict[str, Any]:
        from app.registry import get_provider_id
        coin_id = get_provider_id(symbol)

        async def _fetch():
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(
                    f"{self.BASE_URL}/simple/price",
                    params={
                        "ids": coin_id,
                        "vs_currencies": "usd",
                        "include_24hr_vol": "true",
                        "include_24hr_change": "true",
                    },
                )
                resp.raise_for_status()
                return resp.json().get(coin_id, {})

        try:
            data = await retry_with_backoff(_fetch, max_retries=3, base_delay=3.0, name=f"CoinGecko/{symbol}")
            price = data.get("usd", 0.0)
            return {
                "symbol": symbol,
                "price": price,
                "volume_24h": data.get("usd_24h_vol", 0.0),
                "price_change_pct_24h": data.get("usd_24h_change", 0.0),
                "price_change_24h": price * data.get("usd_24h_change", 0.0) / 100,
                "high_24h": 0.0,
                "low_24h": 0.0,
                "source": "coingecko",
            }
        except Exception as e:
            logger.error(f"CoinGecko API error for {symbol} (after retries): {e}")
            return self._fallback(symbol)

    def _fallback(self, symbol: str) -> dict[str, Any]:
        return {
            "symbol": symbol,
            "price": 0.0,
            "volume_24h": 0.0,
            "price_change_pct_24h": 0.0,
            "price_change_24h": 0.0,
            "high_24h": 0.0,
            "low_24h": 0.0,
            "source": "coingecko_fallback",
        }
