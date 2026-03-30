from pydantic_settings import BaseSettings
from functools import lru_cache
import json
from pathlib import Path


SCHEDULE_FILE = Path("schedule.json")

DEFAULT_SCHEDULES = {
    "scrape": "0,30 * * * *",
    "rec_short": "5,35 * * * *",
    "rec_medium": "0 4,8,12,16,20,0 * * *",
    "rec_long": "0 3,15 * * *",
    "knowledge_consolidation": "0 13 * * *",
}


def get_schedules() -> dict[str, str]:
    """Read schedules from schedule.json, falling back to defaults."""
    if SCHEDULE_FILE.exists():
        try:
            data = json.loads(SCHEDULE_FILE.read_text(encoding="utf-8"))
            # Merge with defaults for any missing keys
            return {**DEFAULT_SCHEDULES, **data}
        except (json.JSONDecodeError, Exception):
            pass
    return dict(DEFAULT_SCHEDULES)


def save_schedules(schedules: dict[str, str]):
    """Save schedules to schedule.json."""
    SCHEDULE_FILE.write_text(json.dumps(schedules, indent=2), encoding="utf-8")


class Settings(BaseSettings):
    database_url: str = "sqlite+aiosqlite:///./sentiment_trader.db"
    anthropic_api_key: str = ""

    # Scraping
    tradingview_base_url: str = "https://www.tradingview.com"
    scrape_initial_pages: int = 5
    scrape_max_pages: int = 50
    scrape_sort: str = "recent"
    scrape_exchange: str = "BINANCE"
    scrape_symbols: str = "BTCUSD"
    scrape_on_startup: bool = True
    scrape_comments: bool = True
    analyze_after_scrape: bool = False

    # Analysis weights
    chart_analysis_weight: float = 0.4
    text_sentiment_weight: float = 0.35
    market_data_weight: float = 0.25

    # Decision thresholds
    long_threshold: float = 0.3
    short_threshold: float = -0.3
    min_confidence: float = 0.5

    # Market data
    default_symbol: str = "BTCUSD"

    # Claude models
    claude_model: str = "claude-haiku-4-5-20251001"
    recommendation_model: str = "claude-haiku-4-5-20251001"
    recommendation_thinking_budget: int = 15000

    # Cooldown: minimum time before signal can flip
    recommendation_short_cooldown: int = 60    # minutes (1 hour)
    recommendation_medium_cooldown: int = 360   # minutes (6 hours)
    recommendation_long_cooldown: int = 1440    # minutes (24 hours)

    # Telegram notifications
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    telegram_enabled: bool = False

    # CORS
    cors_origins: str = "http://localhost:5173"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
