from datetime import datetime, timezone
from sqlalchemy import String, Text, DateTime, Float, Integer, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class Analysis(Base):
    __tablename__ = "analyses"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    idea_id: Mapped[int] = mapped_column(ForeignKey("ideas.id"), index=True)
    analysis_type: Mapped[str] = mapped_column(String(50))  # "chart_vision", "text_sentiment"
    sentiment: Mapped[str] = mapped_column(String(20))  # "bullish", "bearish", "neutral"
    sentiment_score: Mapped[float] = mapped_column(Float)  # -1.0 to 1.0
    confidence: Mapped[float] = mapped_column(Float)  # 0.0 to 1.0
    signals_json: Mapped[str] = mapped_column(Text, default="{}")  # JSON string of detected signals
    summary: Mapped[str] = mapped_column(Text, default="")
    raw_response: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    idea: Mapped["Idea"] = relationship(back_populates="analyses")
