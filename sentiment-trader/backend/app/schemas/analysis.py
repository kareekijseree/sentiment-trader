from datetime import datetime, timezone
from pydantic import BaseModel, field_serializer


class AnalysisResponse(BaseModel):
    id: int
    idea_id: int
    analysis_type: str
    sentiment: str
    sentiment_score: float
    confidence: float
    signals_json: str
    summary: str
    created_at: datetime

    model_config = {"from_attributes": True}

    @field_serializer("created_at")
    def serialize_dt(self, dt: datetime, _info) -> str:
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.isoformat()


class AggregatedSentiment(BaseModel):
    symbol: str
    overall_sentiment: str
    overall_score: float
    average_confidence: float
    bullish_count: int
    bearish_count: int
    neutral_count: int
    total_analyses: int
    chart_avg_score: float
    text_avg_score: float
