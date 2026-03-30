from datetime import datetime, timezone
from pydantic import BaseModel, field_serializer


class RecommendationResponse(BaseModel):
    id: int
    symbol: str
    action: str
    confidence: float
    composite_score: float
    chart_signal: float
    text_signal: float
    market_signal: float
    reasoning: str
    market_price: float | None
    ideas_analyzed: int
    created_at: datetime

    model_config = {"from_attributes": True}

    @field_serializer("created_at")
    def serialize_dt(self, dt: datetime, _info) -> str:
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.isoformat()


class GenerateRequest(BaseModel):
    symbol: str = "BTCUSD"


class GenerateResponse(BaseModel):
    status: str
    recommendation: RecommendationResponse
