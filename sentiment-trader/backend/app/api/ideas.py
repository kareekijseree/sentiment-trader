from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.database import get_db
from app.models.idea import Idea
from app.schemas.idea import IdeaResponse, IdeaWithAnalyses, ScrapeRequest, ScrapeResponse
from app.scrapers.tradingview_ideas import TradingViewIdeasScraper
from app.tasks.scheduler import _persist_ideas

router = APIRouter(prefix="/ideas", tags=["ideas"])


@router.get("")
async def list_ideas(
    symbol: str | None = Query(None),
    sort: str = Query("recent"),  # "recent" or "hot"
    limit: int = Query(20, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import func
    from sqlalchemy.orm import selectinload
    from app.models.analysis import Analysis

    # Base filter
    base = select(Idea)
    if symbol:
        base = base.where(Idea.symbol == symbol.upper())

    # Count total
    count_result = await db.execute(select(func.count()).select_from(base.subquery()))
    total = count_result.scalar() or 0

    # Sort
    if sort == "hot":
        stmt = base.order_by((Idea.likes + Idea.comments_count).desc())
    else:
        stmt = base.order_by(Idea.timestamp.desc())

    stmt = stmt.options(selectinload(Idea.analyses)).offset(offset).limit(limit)
    result = await db.execute(stmt)
    ideas = result.scalars().all()

    # Build response with analysis summary
    items = []
    for idea in ideas:
        resp = IdeaResponse.model_validate(idea)
        if idea.analyses:
            # Use the most recent analysis
            latest = sorted(idea.analyses, key=lambda a: a.created_at, reverse=True)[0]
            resp.ai_sentiment = latest.sentiment
            resp.ai_sentiment_score = latest.sentiment_score
            resp.ai_confidence = latest.confidence
        items.append(resp)

    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/{idea_id}", response_model=IdeaWithAnalyses)
async def get_idea(idea_id: int, db: AsyncSession = Depends(get_db)):
    stmt = select(Idea).where(Idea.id == idea_id).options(selectinload(Idea.analyses))
    result = await db.execute(stmt)
    idea = result.scalar_one_or_none()
    if not idea:
        raise HTTPException(status_code=404, detail="Idea not found")
    return idea


@router.post("/scrape", response_model=ScrapeResponse)
async def scrape_ideas(req: ScrapeRequest, db: AsyncSession = Depends(get_db)):
    from app.registry import get_exchange, get_tradingview_symbol

    settings = get_settings()
    exchange = get_exchange(req.symbol)
    tv_symbol = get_tradingview_symbol(req.symbol)
    scraper = TradingViewIdeasScraper(exchange=exchange)

    # Get watermark from DB
    from sqlalchemy import func
    from app.models.idea import Idea as IdeaModel
    result = await db.execute(
        select(func.max(IdeaModel.timestamp)).where(IdeaModel.symbol == req.symbol.upper())
    )
    watermark = result.scalar_one_or_none()

    raw_ideas = await scraper.scrape(
        symbol=tv_symbol,
        watermark=watermark,
        initial_pages=settings.scrape_initial_pages,
        max_pages=settings.scrape_max_pages,
        sort=settings.scrape_sort,
        scrape_comments=settings.scrape_comments,
    )

    new_count, _skipped = await _persist_ideas(db, raw_ideas, req.symbol)

    return ScrapeResponse(
        status="success",
        ideas_scraped=new_count,
        symbol=req.symbol,
    )
