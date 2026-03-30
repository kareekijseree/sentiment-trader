from abc import ABC, abstractmethod
from typing import Any


class BaseScraper(ABC):
    @abstractmethod
    async def scrape(self, symbol: str, max_items: int = 20) -> list[dict[str, Any]]:
        """Scrape ideas/data for a given symbol."""
        ...
