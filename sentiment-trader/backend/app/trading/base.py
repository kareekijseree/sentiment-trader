from abc import ABC, abstractmethod
from typing import Any


class BaseExchange(ABC):
    @abstractmethod
    async def place_order(self, symbol: str, side: str, amount: float) -> dict[str, Any]:
        ...

    @abstractmethod
    async def get_balance(self) -> dict[str, Any]:
        ...

    @abstractmethod
    async def get_positions(self) -> list[dict[str, Any]]:
        ...
