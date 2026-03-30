from datetime import datetime, timezone
from pydantic import BaseModel, field_serializer


class MarketDataResponse(BaseModel):
    symbol: str
    price: float
    volume_24h: float
    price_change_24h: float
    price_change_pct_24h: float
    high_24h: float
    low_24h: float
    source: str
    recorded_at: datetime

    model_config = {"from_attributes": True}

    @field_serializer("recorded_at")
    def serialize_dt(self, dt: datetime, _info) -> str:
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.isoformat()
