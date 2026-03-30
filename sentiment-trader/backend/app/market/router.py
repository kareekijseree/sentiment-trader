"""Market provider router — selects the correct provider based on symbol registry."""

import logging
from typing import Any

from app.market.base import BaseMarketProvider
from app.market.coingecko import CoinGeckoProvider
from app.market.yahoo import YahooFinanceProvider
from app.registry import get_provider_type

logger = logging.getLogger(__name__)

_providers: dict[str, BaseMarketProvider] = {}


def get_market_provider(symbol: str) -> BaseMarketProvider:
    """Get the appropriate market data provider for a symbol."""
    provider_type = get_provider_type(symbol)

    if provider_type not in _providers:
        if provider_type == "yahoo":
            _providers[provider_type] = YahooFinanceProvider()
        else:
            _providers[provider_type] = CoinGeckoProvider()

    return _providers[provider_type]
