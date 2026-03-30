import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, cast, Date
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.analysis import Analysis
from app.models.idea import Idea
from app.schemas.analysis import AnalysisResponse, AggregatedSentiment
from app.analyzers.sentiment import aggregate_sentiment

router = APIRouter(prefix="/analyses", tags=["analyses"])


@router.post("/analyze/{idea_id}")
async def analyze_idea(idea_id: int):
    """Trigger AI analysis for a single idea. Replaces any existing analysis."""
    from app.tasks.scheduler import analyze_single_idea
    try:
        result = await analyze_single_idea(idea_id)
        return {"status": "success", "idea_id": idea_id, "result": result}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Analysis failed: {e}")


@router.get("/aggregate", response_model=AggregatedSentiment)
async def get_aggregated_sentiment(
    symbol: str = Query("BTCUSD"),
    db: AsyncSession = Depends(get_db),
):
    from datetime import datetime, timedelta, timezone

    cutoff = datetime.now(timezone.utc) - timedelta(days=7)

    # Get analyses for ideas published in last 7 days, sorted by idea publish time
    stmt = (
        select(Analysis, Idea.timestamp)
        .join(Idea)
        .where(Idea.symbol == symbol.upper())
        .where(Idea.timestamp >= cutoff)
        .order_by(Idea.timestamp.desc())
    )
    result = await db.execute(stmt)
    rows = result.all()

    # If less than 100 within 7 days, fall back to last 100 by publish time
    if len(rows) < 100:
        stmt = (
            select(Analysis, Idea.timestamp)
            .join(Idea)
            .where(Idea.symbol == symbol.upper())
            .order_by(Idea.timestamp.desc())
            .limit(100)
        )
        result = await db.execute(stmt)
        rows = result.all()

    analyses_dicts = [
        {
            "sentiment": a.sentiment,
            "sentiment_score": a.sentiment_score,
            "confidence": a.confidence,
            "analysis_type": a.analysis_type,
            "idea_timestamp": ts,
        }
        for a, ts in rows
    ]

    agg = aggregate_sentiment(analyses_dicts)
    agg["symbol"] = symbol.upper()
    return AggregatedSentiment(**agg)


@router.get("/sentiment-history")
async def get_sentiment_history(
    symbol: str = Query("BTCUSD"),
    days: int = Query(30, ge=7, le=90),
    db: AsyncSession = Depends(get_db),
):
    """Daily sentiment breakdown: bullish/bearish/neutral counts per day."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)

    # Group analyses by idea publish date and sentiment
    stmt = (
        select(
            func.date(Idea.timestamp).label("day"),
            Analysis.sentiment,
            func.count().label("count"),
        )
        .join(Idea)
        .where(Idea.symbol == symbol.upper())
        .where(Idea.timestamp >= cutoff)
        .group_by(func.date(Idea.timestamp), Analysis.sentiment)
        .order_by(func.date(Idea.timestamp))
    )
    result = await db.execute(stmt)
    rows = result.all()

    # Build day map
    day_map: dict[str, dict] = {}
    for day, sentiment, count in rows:
        d = str(day)
        if d not in day_map:
            day_map[d] = {"date": d, "bullish": 0, "bearish": 0, "neutral": 0}
        if sentiment in ("bullish", "bearish", "neutral"):
            day_map[d][sentiment] = count

    return {"symbol": symbol.upper(), "days": days, "data": list(day_map.values())}
