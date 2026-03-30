from typing import Any


def compute_market_signal(market_data: dict[str, Any]) -> float:
    """Compute a market signal from price data. Returns -1.0 to 1.0."""
    pct_change = market_data.get("price_change_pct_24h", 0.0)

    # Normalize: ±10% maps to ±1.0
    signal = max(-1.0, min(1.0, pct_change / 10.0))
    return round(signal, 4)
