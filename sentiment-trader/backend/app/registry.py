"""Symbol registry — central configuration for all tradeable assets.

Reads from symbols.json. Provides metadata, provider routing, timeframe configs.
Editable via Settings page API.
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

SYMBOLS_FILE = Path("symbols.json")

# Default timeframe configs per asset class
CRYPTO_TIMEFRAMES = {
    "short": {"label": "< 4H", "max_hours": 4, "eval_hours": 4, "correct_pct": 0.5, "hold_pct": 0.5, "cooldown_min": 60, "half_life_hours": 12},
    "medium": {"label": "1D-3D", "max_hours": 72, "eval_hours": 48, "correct_pct": 1.5, "hold_pct": 1.5, "cooldown_min": 360, "half_life_hours": 72},
    "long": {"label": "1W+", "max_hours": None, "eval_hours": 168, "correct_pct": 3.0, "hold_pct": 3.0, "cooldown_min": 1440, "half_life_hours": 336},
}

STOCK_TIMEFRAMES = {
    "short": {"label": "< 1D", "max_hours": 8, "eval_hours": 8, "correct_pct": 0.5, "hold_pct": 0.5, "cooldown_min": 120, "half_life_hours": 24},
    "medium": {"label": "1D-2W", "max_hours": 336, "eval_hours": 96, "correct_pct": 2.0, "hold_pct": 2.0, "cooldown_min": 720, "half_life_hours": 168},
    "long": {"label": "1M+", "max_hours": None, "eval_hours": 720, "correct_pct": 5.0, "hold_pct": 5.0, "cooldown_min": 2880, "half_life_hours": 720},
}

DEFAULT_SYMBOLS = {
    "BTCUSD": {
        "name": "Bitcoin",
        "type": "crypto",
        "active": True,
        "exchange": "BINANCE",
        "tradingview_symbol": "BTCUSD",
        "provider": "coingecko",
        "provider_id": "bitcoin",
        "fgi_source": "alternative.me",
        "market_hours": None,
        "timeframes": CRYPTO_TIMEFRAMES,
    },
}

# Pre-built templates for quick symbol addition
TEMPLATES = {
    "crypto": {
        "type": "crypto",
        "exchange": "BINANCE",
        "provider": "coingecko",
        "fgi_source": "alternative.me",
        "market_hours": None,
        "timeframes": CRYPTO_TIMEFRAMES,
    },
    "stock": {
        "type": "stock",
        "provider": "yahoo",
        "fgi_source": "vix",
        "market_hours": {"days": "mon-fri", "open_utc": 13.5, "close_utc": 20.0},
        "timeframes": STOCK_TIMEFRAMES,
    },
}

# Known provider IDs
COINGECKO_IDS = {
    "BTCUSD": "bitcoin",
    "ETHUSD": "ethereum",
    "SOLUSD": "solana",
    "BNBUSD": "binancecoin",
    "XRPUSD": "ripple",
    "DOGEUSD": "dogecoin",
    "ADAUSD": "cardano",
    "AVAXUSD": "avalanche-2",
    "DOTUSD": "polkadot",
    "LINKUSD": "chainlink",
}


def _load_symbols() -> dict[str, dict]:
    """Load symbols from file, merging with defaults."""
    if SYMBOLS_FILE.exists():
        try:
            data = json.loads(SYMBOLS_FILE.read_text(encoding="utf-8"))
            # Resolve "crypto_default" / "stock_default" timeframe references
            for symbol, config in data.items():
                if isinstance(config.get("timeframes"), str):
                    template_name = config["timeframes"]
                    if template_name == "crypto_default":
                        config["timeframes"] = dict(CRYPTO_TIMEFRAMES)
                    elif template_name == "stock_default":
                        config["timeframes"] = dict(STOCK_TIMEFRAMES)
            return data
        except (json.JSONDecodeError, Exception) as e:
            logger.error(f"Failed to load symbols.json: {e}")
    return dict(DEFAULT_SYMBOLS)


def _save_symbols(symbols: dict[str, dict]):
    """Save symbols to file."""
    SYMBOLS_FILE.write_text(json.dumps(symbols, indent=2, default=str), encoding="utf-8")


def get_all_symbols() -> dict[str, dict]:
    """Get all configured symbols."""
    return _load_symbols()


def get_active_symbols() -> list[str]:
    """Get list of active symbol tickers."""
    symbols = _load_symbols()
    return [s for s, cfg in symbols.items() if cfg.get("active", False)]


def get_symbol(symbol: str) -> dict | None:
    """Get config for a specific symbol."""
    symbols = _load_symbols()
    return symbols.get(symbol.upper())


def get_asset_type(symbol: str) -> str:
    """Get asset type: 'crypto' or 'stock'."""
    cfg = get_symbol(symbol)
    return cfg.get("type", "crypto") if cfg else "crypto"


def get_exchange(symbol: str) -> str:
    """Get exchange for scraper."""
    cfg = get_symbol(symbol)
    return cfg.get("exchange", "") if cfg else ""


def get_tradingview_symbol(symbol: str) -> str:
    """Get TradingView URL symbol (may include exchange prefix for stocks)."""
    cfg = get_symbol(symbol)
    return cfg.get("tradingview_symbol", symbol) if cfg else symbol


def get_provider_id(symbol: str) -> str:
    """Get provider-specific ID (CoinGecko coin ID or Yahoo ticker)."""
    cfg = get_symbol(symbol)
    if cfg:
        return cfg.get("provider_id", symbol)
    # Fallback for known crypto
    return COINGECKO_IDS.get(symbol.upper(), symbol.lower())


def get_provider_type(symbol: str) -> str:
    """Get provider type: 'coingecko' or 'yahoo'."""
    cfg = get_symbol(symbol)
    return cfg.get("provider", "coingecko") if cfg else "coingecko"


def get_fgi_source(symbol: str) -> str:
    """Get Fear & Greed source: 'alternative.me', 'vix', or 'none'."""
    cfg = get_symbol(symbol)
    return cfg.get("fgi_source", "alternative.me") if cfg else "alternative.me"


def get_timeframe_config(symbol: str, timeframe: str) -> dict:
    """Get timeframe-specific config (eval thresholds, cooldowns, etc.)."""
    cfg = get_symbol(symbol)
    if cfg and "timeframes" in cfg:
        tf_cfg = cfg["timeframes"].get(timeframe)
        if tf_cfg:
            return tf_cfg

    # Fallback to crypto defaults
    return CRYPTO_TIMEFRAMES.get(timeframe, CRYPTO_TIMEFRAMES["medium"])


def get_market_hours(symbol: str) -> dict | None:
    """Get market hours config. None = 24/7 (crypto)."""
    cfg = get_symbol(symbol)
    return cfg.get("market_hours") if cfg else None


def is_market_open(symbol: str) -> bool:
    """Check if the market is currently open for this symbol."""
    hours = get_market_hours(symbol)
    if hours is None:
        return True  # 24/7 (crypto)

    now = datetime.now(timezone.utc)

    # Check day
    days = hours.get("days", "mon-fri")
    day_names = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
    current_day = day_names[now.weekday()]

    if days == "mon-fri" and current_day in ("sat", "sun"):
        return False

    # Check time
    current_hour = now.hour + now.minute / 60.0
    open_hour = hours.get("open_utc", 0)
    close_hour = hours.get("close_utc", 24)

    return open_hour <= current_hour < close_hour


def add_symbol(ticker: str, name: str, asset_type: str, exchange: str = "",
               tradingview_symbol: str = "", provider_id: str = "") -> dict:
    """Add a new symbol to the registry."""
    symbols = _load_symbols()
    ticker = ticker.upper()

    if ticker in symbols:
        raise ValueError(f"Symbol {ticker} already exists")

    template = TEMPLATES.get(asset_type, TEMPLATES["crypto"])
    config = {
        "name": name,
        "active": True,
        "tradingview_symbol": tradingview_symbol or (f"{exchange.upper()}-{ticker}" if asset_type == "stock" and exchange else ticker),
        "provider_id": provider_id or (COINGECKO_IDS.get(ticker, ticker.lower()) if asset_type == "crypto" else ticker),
        **{k: v for k, v in template.items()},
    }
    if exchange:
        config["exchange"] = exchange

    symbols[ticker] = config
    _save_symbols(symbols)
    logger.info(f"Added symbol: {ticker} ({name}, {asset_type})")
    return config


def update_symbol(ticker: str, updates: dict) -> dict:
    """Update a symbol's configuration."""
    symbols = _load_symbols()
    ticker = ticker.upper()

    if ticker not in symbols:
        raise ValueError(f"Symbol {ticker} not found")

    symbols[ticker].update(updates)
    _save_symbols(symbols)
    logger.info(f"Updated symbol: {ticker}")
    return symbols[ticker]


def remove_symbol(ticker: str):
    """Remove a symbol from the registry."""
    symbols = _load_symbols()
    ticker = ticker.upper()

    if ticker not in symbols:
        raise ValueError(f"Symbol {ticker} not found")

    del symbols[ticker]
    _save_symbols(symbols)
    logger.info(f"Removed symbol: {ticker}")


def classify_timeframe(timeframe_str: str | None, symbol: str = "BTCUSD") -> str:
    """Classify a timeframe string to 'short', 'medium', or 'long' based on symbol's config."""
    import re

    if not timeframe_str:
        return "medium"

    tf = timeframe_str.strip().lower()
    cfg = get_symbol(symbol)
    timeframes = cfg.get("timeframes", CRYPTO_TIMEFRAMES) if cfg else CRYPTO_TIMEFRAMES

    # Parse hours from the timeframe string
    hours = None

    # Direct matches
    direct = {
        "1m": 1/60, "5m": 5/60, "15m": 0.25, "30m": 0.5,
        "1h": 1, "2h": 2, "4h": 4, "6h": 6, "8h": 8, "12h": 12,
        "1d": 24, "daily": 24, "2d": 48, "3d": 72,
        "1w": 168, "weekly": 168, "2w": 336,
        "1m": 720, "monthly": 720, "3m": 2160,
    }
    if tf in direct:
        hours = direct[tf]

    # Pattern match: "4 hours", "2 days", etc.
    if hours is None:
        match = re.match(r"(\d+)\s*(m|min|h|hr|hour|d|day|w|week|mo|month)", tf, re.IGNORECASE)
        if match:
            num, unit = int(match.group(1)), match.group(2).lower()
            if unit in ("m", "min"):
                hours = num / 60
            elif unit in ("h", "hr", "hour"):
                hours = num
            elif unit in ("d", "day"):
                hours = num * 24
            elif unit in ("w", "week"):
                hours = num * 168
            else:
                hours = num * 720

    if hours is None:
        return "medium"

    # Classify based on symbol's timeframe config
    short_max = timeframes.get("short", {}).get("max_hours", 4)
    medium_max = timeframes.get("medium", {}).get("max_hours", 72)

    if short_max and hours <= short_max:
        return "short"
    elif medium_max and hours <= medium_max:
        return "medium"
    else:
        return "long"
