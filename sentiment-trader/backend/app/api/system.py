import json
from pathlib import Path

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.idea import Idea
from app.tasks.scheduler import last_scrape_times

router = APIRouter(prefix="/system", tags=["system"])
COSTS_FILE = Path("costs.jsonl")
KNOWLEDGE_FILE = Path("knowledge.md")


@router.get("/health")
async def health_check(db: AsyncSession = Depends(get_db)):
    total_ideas = (await db.execute(select(func.count()).select_from(Idea))).scalar() or 0
    latest_idea = (await db.execute(select(func.max(Idea.timestamp)))).scalar()

    # Get last time the scraper actually ran
    last_scrape = max(last_scrape_times.values()) if last_scrape_times else None

    return {
        "status": "healthy",
        "service": "cortex-ai",
        "total_ideas": total_ideas,
        "last_scrape_at": last_scrape.isoformat() if last_scrape else None,
        "latest_idea_at": latest_idea.isoformat() + "+00:00" if latest_idea else None,
    }


@router.get("/symbols")
async def get_symbols():
    """Get all configured symbols."""
    from app.registry import get_all_symbols
    return get_all_symbols()


@router.post("/symbols")
async def add_symbol_endpoint(body: dict):
    """Add a new symbol."""
    from app.registry import add_symbol
    try:
        config = add_symbol(
            ticker=body["ticker"],
            name=body["name"],
            asset_type=body["type"],
            exchange=body.get("exchange", ""),
            tradingview_symbol=body.get("tradingview_symbol", ""),
            provider_id=body.get("provider_id", ""),
        )
        return {"status": "added", "symbol": body["ticker"], "config": config}
    except ValueError as e:
        return {"status": "error", "message": str(e)}


@router.put("/symbols/{ticker}")
async def update_symbol_endpoint(ticker: str, body: dict):
    """Update a symbol's config."""
    from app.registry import update_symbol
    try:
        config = update_symbol(ticker, body)
        return {"status": "updated", "symbol": ticker, "config": config}
    except ValueError as e:
        return {"status": "error", "message": str(e)}


@router.delete("/symbols/{ticker}")
async def delete_symbol_endpoint(ticker: str):
    """Remove a symbol."""
    from app.registry import remove_symbol
    try:
        remove_symbol(ticker)
        return {"status": "removed", "symbol": ticker}
    except ValueError as e:
        return {"status": "error", "message": str(e)}


@router.get("/schedule")
async def get_schedule():
    """Get current cron schedules."""
    from app.config import get_schedules, DEFAULT_SCHEDULES
    return {"schedules": get_schedules(), "defaults": DEFAULT_SCHEDULES}


@router.put("/schedule")
async def update_schedule(body: dict):
    """Update cron schedules and hot-reload."""
    from app.config import get_schedules, save_schedules
    from app.tasks.scheduler import apply_schedules

    schedules = body.get("schedules", {})
    if not schedules:
        return {"error": "No schedules provided"}

    # Validate cron expressions
    for job_id, expr in schedules.items():
        parts = expr.strip().split()
        if len(parts) != 5:
            return {"error": f"Invalid cron for {job_id}: '{expr}' (need 5 parts: min hour day month weekday)"}

    # Merge with existing
    current = get_schedules()
    current.update(schedules)
    save_schedules(current)

    # Hot-reload
    applied = apply_schedules()
    return {"status": "updated", "schedules": applied}


@router.get("/jobs")
async def get_jobs():
    """Get scheduled job status and history."""
    from app.tasks.scheduler import scheduler, job_history

    # Get current jobs with next run time
    jobs = []
    for job in scheduler.get_jobs():
        next_run = job.next_run_time
        jobs.append({
            "id": job.id,
            "name": job.name,
            "trigger": str(job.trigger),
            "next_run": next_run.isoformat() if next_run else None,
        })

    # Get history grouped by job name
    history_by_job: dict[str, list] = {}
    for entry in job_history:
        name = entry["job"]
        if name not in history_by_job:
            history_by_job[name] = []
        history_by_job[name].append(entry)

    # Map scheduler job IDs to history job names
    JOB_ID_MAP = {
        "rec_short": "recommendation_short",
        "rec_medium": "recommendation_medium",
        "rec_long": "recommendation_long",
        "scrape_ideas": "scrape",
        "scrape_ideas_startup": "scrape",
        "backfill_analyses": "backfill_analyses",
        "knowledge_consolidation": "knowledge_consolidation",
        "recommendations_startup": "recommendation_short",
    }

    # Build summary per job
    job_summaries = []
    for job in jobs:
        name = job["id"]
        mapped = JOB_ID_MAP.get(name, name)
        runs = history_by_job.get(mapped, []) + history_by_job.get(name, [])

        last_run = runs[-1] if runs else None
        success_count = len([r for r in runs if r["status"] == "success"])
        error_count = len([r for r in runs if r["status"] == "error"])

        job_summaries.append({
            "id": job["id"],
            "name": job["name"],
            "trigger": job["trigger"],
            "next_run": job["next_run"],
            "last_run": last_run,
            "total_runs": len(runs),
            "success_count": success_count,
            "error_count": error_count,
        })

    return {
        "jobs": job_summaries,
        "history": list(reversed(job_history[-100:])),
    }


@router.get("/memory/archive")
async def get_memory_archive(date: str = None):
    """List or read knowledge archive files."""
    archive_dir = Path("knowledge_archive")
    if not archive_dir.exists():
        return {"files": [], "content": None}

    files = sorted(
        [f.stem for f in archive_dir.glob("*.md")],
        reverse=True,
    )

    content = None
    if date:
        filepath = archive_dir / f"{date}.md"
        if filepath.exists():
            raw = filepath.read_text(encoding="utf-8")
            # Return summary stats instead of full content (too large)
            lines = raw.split("\n")
            entries = [l for l in lines if l.strip().startswith("- [")]
            content = {
                "date": date,
                "total_chars": len(raw),
                "total_lines": len(lines),
                "total_entries": len(entries),
                "preview": raw[:5000],
            }

    return {"files": files, "content": content}


@router.get("/memory")
async def get_memory(symbol: str = Query("BTCUSD"), db: AsyncSession = Depends(get_db)):
    """Get AI memory: knowledge file + recommendation history for a symbol."""
    from app.models.recommendation import Recommendation
    from app.engine.knowledge import _knowledge_path

    # Read per-symbol knowledge file
    knowledge = ""
    kpath = _knowledge_path(symbol.upper())
    if kpath.exists():
        knowledge = kpath.read_text(encoding="utf-8")

    # Get recommendation history with outcomes (filtered by symbol)
    stmt = (
        select(Recommendation)
        .where(Recommendation.symbol == symbol.upper())
        .order_by(Recommendation.created_at.desc())
        .limit(50)
    )
    result = await db.execute(stmt)
    recs = result.scalars().all()

    episodes = []
    for r in recs:
        created = r.created_at
        if created and created.tzinfo is None:
            from datetime import timezone as tz
            created = created.replace(tzinfo=tz.utc)
        episodes.append({
            "id": r.id,
            "timeframe": r.timeframe,
            "action": r.action,
            "confidence": r.confidence,
            "score": r.composite_score,
            "reasoning": r.reasoning,
            "reflection": r.reflection,
            "market_price": r.market_price,
            "outcome": r.outcome,
            "price_at_evaluation": r.price_at_evaluation,
            "created_at": created.isoformat() if created else None,
        })

    # Stats
    evaluated = [e for e in episodes if e["outcome"] != "pending"]
    correct = len([e for e in evaluated if e["outcome"] == "correct"])
    incorrect = len([e for e in evaluated if e["outcome"] == "incorrect"])
    mixed = len([e for e in evaluated if e["outcome"] == "mixed"])

    return {
        "knowledge": knowledge,
        "episodes": episodes,
        "stats": {
            "total_recommendations": len(episodes),
            "evaluated": len(evaluated),
            "correct": correct,
            "incorrect": incorrect,
            "mixed": mixed,
            "hit_rate": round(correct / len(evaluated) * 100, 1) if evaluated else 0,
        },
    }


@router.post("/consolidate-knowledge")
async def consolidate_knowledge_endpoint():
    """Trigger knowledge consolidation manually."""
    from app.engine.knowledge import consolidate_knowledge
    result = await consolidate_knowledge()
    return result


@router.post("/test-telegram")
async def test_telegram():
    """Send a test notification to Telegram."""
    from app.notifications.telegram import send_recommendation_notification
    test_result = {
        "action": "LONG",
        "score": 0.55,
        "confidence": 0.65,
        "reasoning": "This is a test notification from Cortex AI.",
        "trade_setup": {
            "entry_zone": "69,500-70,000",
            "stop_loss": "68,000",
            "take_profit": ["72,000", "74,000"],
            "risk_reward": "1:2.5",
            "confirmations": ["Break above 70.5k with volume"],
            "invalidation": "Close below 68k",
        },
        "supporting_factors": ["Test factor 1", "Test factor 2"],
        "risk_factors": ["Test risk 1"],
        "reflection": "This is a test reflection.",
    }
    sent = await send_recommendation_notification(test_result, "medium", 69500.0)
    return {"sent": sent, "message": "Check your Telegram" if sent else "Telegram not configured. Set TELEGRAM_ENABLED=true, TELEGRAM_BOT_TOKEN, and TELEGRAM_CHAT_ID in .env"}


@router.get("/costs")
async def get_costs():
    """Get AI analysis cost summary from costs.jsonl."""
    if not COSTS_FILE.exists():
        return {"total_cost_usd": 0, "total_calls": 0, "entries": []}

    entries = []
    for line in COSTS_FILE.read_text().strip().split("\n"):
        if line:
            entries.append(json.loads(line))

    total_cost = sum(e.get("cost_usd", 0) for e in entries)
    total_input = sum(e.get("input_tokens", 0) for e in entries)
    total_output = sum(e.get("output_tokens", 0) for e in entries)

    # Group by model
    by_model: dict[str, dict] = {}
    for e in entries:
        model = e.get("model", "unknown")
        if model not in by_model:
            by_model[model] = {"calls": 0, "cost": 0.0, "input_tokens": 0, "output_tokens": 0}
        by_model[model]["calls"] += 1
        by_model[model]["cost"] += e.get("cost_usd", 0)
        by_model[model]["input_tokens"] += e.get("input_tokens", 0)
        by_model[model]["output_tokens"] += e.get("output_tokens", 0)

    model_breakdown = [
        {"model": m, "calls": v["calls"], "cost": round(v["cost"], 4),
         "input_tokens": v["input_tokens"], "output_tokens": v["output_tokens"]}
        for m, v in by_model.items()
    ]

    # Group by type
    by_type: dict[str, dict] = {}
    for e in entries:
        atype = e.get("analysis_type", "unknown")
        # Normalize recommendation types
        if atype.startswith("recommendation_"):
            atype = "recommendation"
        if atype not in by_type:
            by_type[atype] = {"calls": 0, "cost": 0.0}
        by_type[atype]["calls"] += 1
        by_type[atype]["cost"] += e.get("cost_usd", 0)

    type_breakdown = [
        {"type": t, "calls": v["calls"], "cost": round(v["cost"], 4)}
        for t, v in by_type.items()
    ]

    return {
        "total_cost_usd": round(total_cost, 4),
        "total_calls": len(entries),
        "total_input_tokens": total_input,
        "total_output_tokens": total_output,
        "avg_cost_per_call": round(total_cost / len(entries), 4) if entries else 0,
        "model_breakdown": model_breakdown,
        "type_breakdown": type_breakdown,
        "entries": entries,
    }
