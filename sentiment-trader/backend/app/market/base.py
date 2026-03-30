from abc import ABC, abstractmethod
from typing import Any


class BaseMarketProvider(ABC):
    @abstractmethod
    async def get_price(self, symbol: str) -> dict[str, Any]:
        """Get current price data for a symbol."""
        ...
