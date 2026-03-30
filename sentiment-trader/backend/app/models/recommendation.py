from datetime import datetime, timezone
from sqlalchemy import String, Text, DateTime, Float, Integer
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class Recommendation(Base):
    __tablename__ = "recommendations"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(String(20), index=True)
    timeframe: Mapped[str] = mapped_column(String(20), index=True)  # "short", "medium", "long"
    action: Mapped[str] = mapped_column(String(10))  # "LONG", "SHORT", "HOLD"
    confidence: Mapped[float] = mapped_column(Float)
    composite_score: Mapped[float] = mapped_column(Float)  # -1.0 to 1.0
    sentiment_signal: Mapped[float] = mapped_column(Float, default=0.0)
    market_signal: Mapped[float] = mapped_column(Float, default=0.0)
    reasoning: Mapped[str] = mapped_column(Text, default="")
    trade_setup_json: Mapped[str] = mapped_column(Text, default="{}")  # JSON: entry, SL, TP, confirmations
    supporting_factors_json: Mapped[str] = mapped_column(Text, default="[]")
    risk_factors_json: Mapped[str] = mapped_column(Text, default="[]")
    reflection: Mapped[str] = mapped_column(Text, default="")  # self-evaluation of past performance
    market_price: Mapped[float] = mapped_column(Float, nullable=True)
    ideas_count: Mapped[int] = mapped_column(Integer, default=0)
    invalidated_count: Mapped[int] = mapped_column(Integer, default=0)
    # Outcome tracking (filled in by next recommendation cycle)
    outcome: Mapped[str] = mapped_column(String(20), default="pending")  # "correct", "incorrect", "mixed", "pending"
    price_at_evaluation: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
