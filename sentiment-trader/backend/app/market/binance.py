import logging
from typing import Any
import httpx

from app.market.base import BaseMarketProvider

logger = logging.getLogger(__name__)


class BinanceProvider(BaseMarketProvider):
    BASE_URL = "https://api.binance.com/api/v3"

    def _to_binance_symbol(self, symbol: str) -> str:
        # BTCUSD -> BTCUSDT
        s = symbol.upper().replace("USD", "USDT")
        if not s.endswith("USDT"):
            s += "USDT"
        return s

    async def get_price(self, symbol: str = "BTCUSD") -> dict[str, Any]:
        binance_sym = self._to_binance_symbol(symbol)

        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.get(
                    f"{self.BASE_URL}/ticker/24hr",
                    params={"symbol": binance_sym},
                )
                resp.raise_for_status()
                data = resp.json()

            price = float(data.get("lastPrice", 0))
            return {
                "symbol": symbol,
                "price": price,
                "volume_24h": float(data.get("quoteVolume", 0)),
                "price_change_24h": float(data.get("priceChange", 0)),
                "price_change_pct_24h": float(data.get("priceChangePercent", 0)),
                "high_24h": float(data.get("highPrice", 0)),
                "low_24h": float(data.get("lowPrice", 0)),
                "source": "binance",
            }
        except Exception as e:
            logger.error(f"Binance API error: {e}")
            return {
                "symbol": symbol,
                "price": 0.0,
                "volume_24h": 0.0,
                "price_change_24h": 0.0,
                "price_change_pct_24h": 0.0,
                "high_24h": 0.0,
                "low_24h": 0.0,
                "source": "binance_fallback",
            }
