from datetime import datetime, timezone
from pydantic import BaseModel, field_serializer


class IdeaBase(BaseModel):
    tradingview_id: str
    symbol: str
    title: str
    description: str = ""
    author: str = ""
    chart_url: str = ""
    idea_url: str = ""
    likes: int = 0
    comments_count: int = 0
    label: str = ""


class IdeaCreate(IdeaBase):
    pass


class IdeaResponse(IdeaBase):
    id: int
    screenshot_path: str | None = None
    comments_json: str | None = None
    timestamp: datetime
    scraped_at: datetime
    # Analysis summary (populated by API, not from ORM directly)
    ai_sentiment: str | None = None  # "bullish", "bearish", "neutral"
    ai_sentiment_score: float | None = None
    ai_confidence: float | None = None

    model_config = {"from_attributes": True}

    @field_serializer("timestamp", "scraped_at")
    def serialize_dt(self, dt: datetime, _info) -> str:
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.isoformat()


class IdeaWithAnalyses(IdeaResponse):
    analyses: list["AnalysisResponse"] = []


class ScrapeRequest(BaseModel):
    symbol: str = "BTCUSD"


class ScrapeResponse(BaseModel):
    status: str
    ideas_scraped: int
    symbol: str


# Forward ref
from app.schemas.analysis import AnalysisResponse
IdeaWithAnalyses.model_rebuild()
