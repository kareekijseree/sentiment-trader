from abc import ABC, abstractmethod
from typing import Any


class BaseAnalyzer(ABC):
    @abstractmethod
    async def analyze(self, data: dict[str, Any]) -> dict[str, Any]:
        """Analyze data and return sentiment/signals."""
        ...
