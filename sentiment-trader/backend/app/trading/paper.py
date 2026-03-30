import logging
from datetime import datetime
from typing import Any

from app.trading.base import BaseExchange

logger = logging.getLogger(__name__)


class PaperExchange(BaseExchange):
    """Simulated trading for backtesting and validation."""

    def __init__(self, initial_balance: float = 100_000.0):
        self.balance = initial_balance
        self.positions: list[dict[str, Any]] = []
        self.orders: list[dict[str, Any]] = []

    async def place_order(self, symbol: str, side: str, amount: float) -> dict[str, Any]:
        order = {
            "id": len(self.orders) + 1,
            "symbol": symbol,
            "side": side,
            "amount": amount,
            "status": "filled",
            "timestamp": datetime.utcnow().isoformat(),
        }
        self.orders.append(order)

        if side == "buy":
            self.balance -= amount
            self.positions.append({"symbol": symbol, "amount": amount, "side": "long", "entry_time": order["timestamp"]})
        else:
            self.balance += amount
            self.positions = [p for p in self.positions if p["symbol"] != symbol]

        logger.info(f"Paper order: {side} {amount} {symbol} | Balance: {self.balance}")
        return order

    async def get_balance(self) -> dict[str, Any]:
        return {"total": self.balance, "available": self.balance}

    async def get_positions(self) -> list[dict[str, Any]]:
        return self.positions
