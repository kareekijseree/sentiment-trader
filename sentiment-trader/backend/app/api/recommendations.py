import json
import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.recommendation import Recommendation
from app.models.analysis import Analysis
from app.models.idea import Idea
from app.analyzers.sentiment import classify_timeframe

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/recommendations", tags=["recommendations"])


@router.get("/signals")
async def get_signals(
    symbol: str = Query("BTCUSD"),
    db: AsyncSession = Depends(get_db),
):
    """Get latest recommendation for each timeframe."""
    result = {}
    for tf in ("short", "medium", "long"):
        stmt = (
            select(Recommendation)
            .where(Recommendation.symbol == symbol.upper())
            .where(Recommendation.timeframe == tf)
            .order_by(Recommendation.created_at.desc())
            .limit(1)
        )
        row = await db.execute(stmt)
        rec = row.scalar_one_or_none()
        if rec:
            result[tf] = {
                "action": rec.action,
                "confidence": rec.confidence,
                "score": rec.composite_score,
                "reasoning": rec.reasoning,
                "trade_setup": json.loads(rec.trade_setup_json) if rec.trade_setup_json else {},
                "supporting_factors": json.loads(rec.supporting_factors_json) if rec.supporting_factors_json else [],
                "risk_factors": json.loads(rec.risk_factors_json) if rec.risk_factors_json else [],
                "reflection": rec.reflection,
                "market_price": rec.market_price,
                "ideas_count": rec.ideas_count,
                "invalidated_count": rec.invalidated_count,
                "created_at": (rec.created_at.replace(tzinfo=__import__('datetime').timezone.utc) if rec.created_at and rec.created_at.tzinfo is None else rec.created_at).isoformat() if rec.created_at else None,
            }
        else:
            result[tf] = None

    return result


@router.get("/history")
async def get_history(
    symbol: str = Query("BTCUSD"),
    timeframe: str = Query("medium"),
    limit: int = Query(20, le=100),
    db: AsyncSession = Depends(get_db),
):
    """Get recommendation history for a timeframe."""
    stmt = (
        select(Recommendation)
        .where(Recommendation.symbol == symbol.upper())
        .where(Recommendation.timeframe == timeframe)
        .order_by(Recommendation.created_at.desc())
        .limit(limit)
    )
    result = await db.execute(stmt)
    recs = result.scalars().all()

    return [
        {
            "id": r.id,
            "action": r.action,
            "confidence": r.confidence,
            "score": r.composite_score,
            "reasoning": r.reasoning,
            "reflection": r.reflection,
            "market_price": r.market_price,
            "outcome": r.outcome,
            "ideas_count": r.ideas_count,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in recs
    ]
