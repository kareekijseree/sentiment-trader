import asyncio
import json
import logging
from datetime import datetime, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select, func

from app.config import get_settings

logger = logging.getLogger(__name__)
scheduler = AsyncIOScheduler()

# Track last scrape time (in-memory, not persisted)
last_scrape_times: dict[str, datetime] = {}

# Job history tracking — persisted to jobs.jsonl
from pathlib import Path as _Path
_JOBS_FILE = _Path("jobs.jsonl")
job_history: list[dict] = []
MAX_HISTORY = 500


def _load_job_history():
    """Load job history from file on startup."""
    global job_history
    if _JOBS_FILE.exists():
        lines = _JOBS_FILE.read_text(encoding="utf-8").strip().split("\n")
        job_history = [json.loads(l) for l in lines[-MAX_HISTORY:] if l.strip()]


def _job_start(job_name: str) -> dict:
    entry = {"job": job_name, "started": datetime.now(timezone.utc).isoformat(), "finished": None, "status": "running", "duration_ms": None, "detail": ""}
    job_history.append(entry)
    if len(job_history) > MAX_HISTORY:
        job_history.pop(0)
    return entry


def _job_end(entry: dict, status: str = "success", detail: str = ""):
    now = datetime.now(timezone.utc)
    entry["finished"] = now.isoformat()
    entry["status"] = status
    entry["detail"] = detail
    started = datetime.fromisoformat(entry["started"])
    entry["duration_ms"] = int((now - started).total_seconds() * 1000)
    # Persist to file
    with open(_JOBS_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


# Load history on import
_load_job_history()


async def _get_watermark(db, symbol: str) -> datetime | None:
    """Get the latest published timestamp for a symbol — this is our watermark."""
    from app.models.idea import Idea

    result = await db.execute(
        select(func.max(Idea.timestamp)).where(Idea.symbol == symbol.upper())
    )
    return result.scalar_one_or_none()


async def _persist_ideas(db, raw_ideas: list[dict], symbol: str) -> tuple[int, int]:
    """Persist scraped ideas, skipping duplicates (by tradingview_id).

    Returns (new_count, skipped_count).
    """
    from app.models.idea import Idea

    new_count = 0
    skipped = 0

    for raw in raw_ideas:
        tv_id = raw["tradingview_id"]
        existing = await db.execute(
            select(Idea.id).where(Idea.tradingview_id == tv_id)
        )
        if existing.scalar_one_or_none() is not None:
            skipped += 1
            continue

        ts = raw["timestamp"]
        if isinstance(ts, str):
            ts = datetime.fromisoformat(ts)

        idea = Idea(
            tradingview_id=tv_id,
            symbol=symbol.upper(),
            title=raw["title"],
            description=raw["description"],
            author=raw["author"],
            chart_url=raw["chart_url"],
            idea_url=raw["idea_url"],
            likes=raw["likes"],
            comments_count=raw["comments_count"],
            comments_json=raw.get("comments_json"),
            screenshot_path=raw.get("screenshot_path"),
            label=raw["label"],
            timestamp=ts,
            scraped_at=datetime.now(timezone.utc),
        )
        db.add(idea)
        new_count += 1

    if new_count:
        await db.commit()

    return new_count, skipped


async def scheduled_scrape():
    """Periodic scrape job — scrapes all configured symbols."""
    entry = _job_start("scrape")
    try:
        await _do_scrape()
        _job_end(entry, "success")
    except Exception as e:
        _job_end(entry, "error", str(e))
        raise


async def _do_scrape():
    from app.registry import get_active_symbols

    symbols = get_active_symbols()
    if not symbols:
        logger.info("No active symbols to scrape")
        return

    # Scrape all symbols (with small delay between to avoid rate limits)
    for symbol in symbols:
        try:
            await _scrape_one_symbol(symbol)
        except Exception as e:
            logger.error(f"Scrape failed for {symbol}: {e}")
        await asyncio.sleep(1)


async def _scrape_one_symbol(symbol: str):
    from app.database import async_session
    from app.scrapers.tradingview_ideas import TradingViewIdeasScraper
    from app.registry import get_exchange, get_tradingview_symbol

    settings = get_settings()

    try:
        async with async_session() as db:
            watermark = await _get_watermark(db, symbol)

        if watermark:
            logger.info(f"Scraping {symbol} from watermark: {watermark.isoformat()}")
        else:
            logger.info(f"No watermark for {symbol} — initial scrape")

        exchange = get_exchange(symbol)
        tv_symbol = get_tradingview_symbol(symbol)
        scraper = TradingViewIdeasScraper(exchange=exchange)
        raw_ideas = await scraper.scrape(
            symbol=tv_symbol,
            watermark=watermark,
            initial_pages=settings.scrape_initial_pages,
            max_pages=settings.scrape_max_pages,
            sort=settings.scrape_sort,
            scrape_comments=False,
        )

        last_scrape_times[symbol] = datetime.now(timezone.utc)

        if not raw_ideas:
            logger.info(f"Scheduled scrape: 0 new ideas for {symbol}")
            return

        async with async_session() as db:
            new, skipped = await _persist_ideas(db, raw_ideas, symbol)
            new_watermark = await _get_watermark(db, symbol)
            logger.info(
                f"Scheduled scrape [{symbol}]: {new} new, {skipped} skipped "
                f"(fetched: {len(raw_ideas)}, watermark: {new_watermark.isoformat() if new_watermark else 'none'})"
            )

        if settings.analyze_after_scrape and new > 0:
            await analyze_unanalyzed_ideas()

    except Exception as e:
            logger.error(f"Scheduled scrape failed for {symbol}: {e}", exc_info=True)


async def analyze_unanalyzed_ideas(limit: int = 50):
    """Analyze ideas that don't have an analysis yet."""
    import json as json_mod
    from app.database import async_session
    from app.models.idea import Idea
    from app.models.analysis import Analysis
    from app.analyzers.idea_analyzer import IdeaAnalyzer

    analyzer = IdeaAnalyzer()

    async with async_session() as db:
        # Find ideas with no analysis
        stmt = (
            select(Idea)
            .outerjoin(Analysis)
            .where(Analysis.id.is_(None))
            .order_by(Idea.timestamp.desc())
            .limit(limit)
        )
        result = await db.execute(stmt)
        ideas = result.scalars().all()

        if not ideas:
            logger.info("No unanalyzed ideas found")
            return

        logger.info(f"Analyzing {len(ideas)} unanalyzed ideas (parallel, batch=10)...")

        BATCH_SIZE = 10

        async def _analyze_one(idea):
            idea_data = {
                "title": idea.title,
                "author": idea.author,
                "description": idea.description,
                "comments_json": idea.comments_json or "No comments",
                "likes": idea.likes,
                "comments_count": idea.comments_count,
                "screenshot_path": idea.screenshot_path,
                "label": idea.label,
            }
            result = await analyzer.analyze(idea_data, idea_id=idea.id)
            return idea, result

        # Process in batches of BATCH_SIZE
        for i in range(0, len(ideas), BATCH_SIZE):
            batch = ideas[i:i + BATCH_SIZE]
            tasks = [_analyze_one(idea) for idea in batch]
            results = await asyncio.gather(*tasks, return_exceptions=True)

            for res in results:
                if isinstance(res, Exception):
                    logger.error(f"  Analysis failed: {res}")
                    continue

                idea, result = res
                try:
                    analysis = Analysis(
                        idea_id=idea.id,
                        analysis_type=result.get("analysis_type", "combined"),
                        sentiment=result["sentiment"],
                        sentiment_score=result["sentiment_score"],
                        confidence=result["confidence"],
                        signals_json=json_mod.dumps(result.get("signals", {})),
                        summary=result.get("summary", ""),
                        raw_response=result.get("raw_response", ""),
                    )
                    db.add(analysis)
                except Exception as e:
                    logger.error(f"  Save failed for idea {idea.id}: {e}")

            await db.commit()
            logger.info(f"  Batch {i // BATCH_SIZE + 1}: analyzed {len([r for r in results if not isinstance(r, Exception)])} ideas")


async def analyze_single_idea(idea_id: int) -> dict:
    """Analyze a single idea by ID. Used for testing/iteration."""
    import json as json_mod
    from app.database import async_session
    from app.models.idea import Idea
    from app.models.analysis import Analysis
    from app.analyzers.idea_analyzer import IdeaAnalyzer

    analyzer = IdeaAnalyzer()

    async with async_session() as db:
        result = await db.execute(select(Idea).where(Idea.id == idea_id))
        idea = result.scalar_one_or_none()
        if not idea:
            raise ValueError(f"Idea {idea_id} not found")

        idea_data = {
            "title": idea.title,
            "author": idea.author,
            "description": idea.description,
            "comments_json": idea.comments_json or "No comments",
            "likes": idea.likes,
            "comments_count": idea.comments_count,
            "screenshot_path": idea.screenshot_path,
            "label": idea.label,
        }

        analysis_result = await analyzer.analyze(idea_data, idea_id=idea_id)

        # Delete existing analyses for this idea (for re-iteration)
        existing = await db.execute(
            select(Analysis).where(Analysis.idea_id == idea_id)
        )
        for old in existing.scalars().all():
            await db.delete(old)

        analysis = Analysis(
            idea_id=idea.id,
            analysis_type=analysis_result.get("analysis_type", "combined"),
            sentiment=analysis_result["sentiment"],
            sentiment_score=analysis_result["sentiment_score"],
            confidence=analysis_result["confidence"],
            signals_json=json_mod.dumps(analysis_result.get("signals", {})),
            summary=analysis_result.get("summary", ""),
            raw_response=analysis_result.get("raw_response", ""),
        )
        db.add(analysis)
        await db.commit()

        logger.info(
            f"Analyzed idea {idea_id}: {analysis_result['sentiment']} "
            f"({analysis_result['sentiment_score']:.2f})"
        )

        return analysis_result


async def backfill_analyses():
    """One-time job: analyze all ideas that don't have an analysis yet."""
    entry = _job_start("backfill_analyses")
    try:
        logger.info("Backfill: checking for unanalyzed ideas...")
        await analyze_unanalyzed_ideas(limit=200)
        _job_end(entry, "success")
    except Exception as e:
        _job_end(entry, "error", str(e))
        raise


async def generate_recommendation(timeframe: str):
    """Generate recommendations for a specific timeframe across all active symbols in parallel."""
    from app.registry import get_active_symbols, is_market_open
    entry = _job_start(f"recommendation_{timeframe}")
    try:
        # Long-term recs don't need real-time market data — always run all symbols
        if timeframe == "long":
            symbols = get_active_symbols()
            skipped = []
        else:
            symbols = [s for s in get_active_symbols() if is_market_open(s)]
            skipped = [s for s in get_active_symbols() if not is_market_open(s)]

        for s in skipped:
            logger.info(f"  Skipping {s} {timeframe} — market closed")

        success_count = 0
        fail_count = 0
        for s in symbols:
            try:
                await _do_generate_recommendation(s, timeframe)
                success_count += 1
            except Exception as e:
                logger.error(f"  Rec failed for {s} {timeframe}: {e}")
                fail_count += 1
            await asyncio.sleep(5)  # Delay between symbols to avoid CoinGecko/Anthropic rate limits

        detail = f"{success_count} ok, {fail_count} failed, {len(skipped)} skipped"
        _job_end(entry, "success" if fail_count == 0 else "partial", detail)
    except Exception as e:
        _job_end(entry, "error", str(e))
        raise


async def _do_generate_recommendation(symbol: str, timeframe: str):
    import json as json_mod
    import httpx
    from app.database import async_session
    from app.models.idea import Idea
    from app.models.analysis import Analysis
    from app.models.recommendation import Recommendation
    from app.registry import classify_timeframe, get_timeframe_config, get_fgi_source
    from app.engine.recommendation import RecommendationEngine
    from app.market.router import get_market_provider

    settings = get_settings()
    logger.info(f"Generating {symbol} {timeframe} recommendation...")

    try:
        # 1. Get current price
        provider = get_market_provider(symbol)
        market = await provider.get_price(symbol)
        current_price = market["price"]
        price_change_pct = market["price_change_pct_24h"]

        if current_price <= 0:
            logger.warning(f"  {symbol}: price unavailable (${current_price}), skipping {timeframe} rec")
            return

        # 2. Get Fear & Greed (source depends on asset type)
        fgi_value, fgi_label = 0, "Unknown"
        fgi_source = get_fgi_source(symbol)
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                if fgi_source == "alternative.me":
                    resp = await client.get("https://api.alternative.me/fng/?limit=1")
                    if resp.status_code == 200:
                        fgi_data = resp.json().get("data", [])
                        if fgi_data:
                            fgi_value = int(fgi_data[0]["value"])
                            fgi_label = fgi_data[0].get("value_classification", "Unknown")
                elif fgi_source == "vix":
                    # VIX as stock fear/greed proxy via Yahoo
                    resp = await client.get(
                        "https://query1.finance.yahoo.com/v8/finance/chart/%5EVIX",
                        params={"interval": "1d", "range": "1d"},
                        headers={"User-Agent": "Mozilla/5.0"},
                    )
                    if resp.status_code == 200:
                        vix_data = resp.json().get("chart", {}).get("result", [{}])[0].get("meta", {})
                        vix_val = vix_data.get("regularMarketPrice", 20)
                        fgi_value = max(0, min(100, int(100 - vix_val * 2)))  # Invert: high VIX = fear
                        if fgi_value <= 25: fgi_label = "Extreme Fear"
                        elif fgi_value <= 45: fgi_label = "Fear"
                        elif fgi_value <= 55: fgi_label = "Neutral"
                        elif fgi_value <= 75: fgi_label = "Greed"
                        else: fgi_label = "Extreme Greed"
        except Exception:
            pass

        # 3. Get analyses for this timeframe
        async with async_session() as db:
            # Get analyses joined with idea data
            stmt = (
                select(
                    Analysis,
                    Idea.timestamp,
                    Analysis.signals_json,
                    Idea.title,
                    Idea.likes,
                    Idea.comments_count,
                    Idea.screenshot_path,
                )
                .join(Idea)
                .where(Idea.symbol == symbol)
                .order_by(Idea.timestamp.desc())
                .limit(75)
            )
            result = await db.execute(stmt)
            all_rows = result.all()

            # Filter by timeframe
            tf_rows = []
            for row in all_rows:
                analysis = row[0]
                try:
                    signals = json.loads(analysis.signals_json) if analysis.signals_json else {}
                except (json.JSONDecodeError, TypeError):
                    signals = {}
                trend_tf = signals.get("trend", {}).get("timeframe", "")
                if classify_timeframe(trend_tf, symbol) == timeframe:
                    tf_rows.append(row)

            # If not enough ideas in this timeframe, use all for this symbol
            if len(tf_rows) < 5:
                tf_rows = all_rows[:30]

            # Skip if no ideas at all for this symbol
            if not all_rows:
                logger.info(f"  No ideas for {symbol} — skipping {timeframe} recommendation")
                return

            # 4. Get past recommendations for episodic memory
            # Get last 10 for episodic memory
            past_stmt = (
                select(Recommendation)
                .where(Recommendation.symbol == symbol)
                .where(Recommendation.timeframe == timeframe)
                .order_by(Recommendation.created_at.desc())
                .limit(10)
            )
            past_result = await db.execute(past_stmt)
            past_recs = list(past_result.scalars().all())

            # Get all recs for distribution context
            all_recs_stmt = (
                select(Recommendation)
                .where(Recommendation.symbol == symbol)
                .where(Recommendation.timeframe == timeframe)
            )
            all_recs_result = await db.execute(all_recs_stmt)
            all_recs_for_distribution = list(all_recs_result.scalars().all())

            # 5. Evaluate past recommendations' outcomes (thresholds from registry)
            tf_config = get_timeframe_config(symbol, timeframe)
            eval_cfg = {
                "min_age_hours": tf_config.get("eval_hours", 4),
                "correct_pct": tf_config.get("correct_pct", 0.5),
                "hold_pct": tf_config.get("hold_pct", 0.5),
            }

            for rec in past_recs:
                if rec.outcome == "pending" and rec.market_price and rec.market_price > 0:
                    created = rec.created_at
                    if created and created.tzinfo is None:
                        created = created.replace(tzinfo=timezone.utc)
                    age_hours = (datetime.now(timezone.utc) - created).total_seconds() / 3600 if created else 0

                    # Skip if too young to evaluate
                    if age_hours < eval_cfg["min_age_hours"]:
                        continue

                    price_change = ((current_price - rec.market_price) / rec.market_price) * 100
                    threshold = eval_cfg["correct_pct"]
                    hold_threshold = eval_cfg["hold_pct"]

                    if rec.action == "LONG":
                        rec.outcome = "correct" if price_change > threshold else ("incorrect" if price_change < -threshold else "mixed")
                    elif rec.action == "SHORT":
                        rec.outcome = "correct" if price_change < -threshold else ("incorrect" if price_change > threshold else "mixed")
                    else:  # HOLD
                        rec.outcome = "correct" if abs(price_change) < hold_threshold else "mixed"
                    rec.price_at_evaluation = current_price
            await db.commit()

            # 6. Call Opus
            engine = RecommendationEngine()
            result = await engine.generate_for_timeframe(
                symbol=symbol,
                timeframe=timeframe,
                current_price=current_price,
                price_change_pct=price_change_pct,
                fgi_value=fgi_value,
                fgi_label=fgi_label,
                analyses_with_ideas=tf_rows,
                past_recommendations=past_recs,
                all_recommendations=all_recs_for_distribution,
            )

            # 7. Update past recommendation outcomes from Opus's evaluation
            for eval_item in result.get("past_evaluations", []):
                rec_id = eval_item.get("rec_id")
                outcome = eval_item.get("outcome")
                if rec_id and outcome:
                    for rec in past_recs:
                        if rec.id == rec_id and rec.outcome == "pending":
                            rec.outcome = outcome
                            rec.price_at_evaluation = current_price

            # 8. Cooldown check — prevent whipsawing
            cooldown_minutes = tf_config.get("cooldown_min", 60)
            last_rec = past_recs[0] if past_recs else None

            if last_rec and last_rec.action != result["action"]:
                last_created = last_rec.created_at
                if last_created and last_created.tzinfo is None:
                    last_created = last_created.replace(tzinfo=timezone.utc)
                age_minutes = (datetime.now(timezone.utc) - last_created).total_seconds() / 60 if last_created else 9999
                remaining = cooldown_minutes - age_minutes

                if remaining > 0:
                    original_action = result["action"]
                    result["action"] = last_rec.action
                    result["reasoning"] = (
                        f"[Cooldown {int(remaining)}m remaining] Signal suggests {original_action} "
                        f"but locked to {last_rec.action}. {result['reasoning']}"
                    )
                    logger.info(
                        f"  Cooldown active: wanted {original_action} but locked to {last_rec.action} "
                        f"({int(remaining)}m remaining)"
                    )

            # 9. Save new recommendation
            new_rec = Recommendation(
                symbol=symbol,
                timeframe=timeframe,
                action=result["action"],
                confidence=result["confidence"],
                composite_score=result["score"],
                sentiment_signal=result["score"],
                market_signal=price_change_pct / 10,
                reasoning=result["reasoning"],
                trade_setup_json=json.dumps(result.get("trade_setup", {})),
                supporting_factors_json=json.dumps(result.get("supporting_factors", [])),
                risk_factors_json=json.dumps(result.get("risk_factors", [])),
                reflection=result.get("reflection", ""),
                market_price=current_price,
                ideas_count=result.get("ideas_count", 0),
                invalidated_count=result.get("invalidated_count", 0),
            )
            db.add(new_rec)
            await db.commit()

            logger.info(
                f"  {timeframe} recommendation: {result['action']} "
                f"(score={result['score']:.2f}, confidence={result['confidence']:.0%})"
            )

            # Send Telegram notification only if action changed
            from app.notifications.telegram import send_recommendation_notification
            previous_action = past_recs[0].action if past_recs else None
            if result["action"] != previous_action:
                await send_recommendation_notification(result, timeframe, current_price, symbol)
                logger.info(f"  Telegram sent: {previous_action} → {result['action']}")
            else:
                logger.info(f"  Telegram skipped: action unchanged ({result['action']})")

    except Exception as e:
        logger.error(f"Recommendation generation failed for {symbol} {timeframe}: {e}", exc_info=True)
        raise


async def generate_short_recommendation():
    await generate_recommendation("short")

async def generate_medium_recommendation():
    await generate_recommendation("medium")

async def generate_long_recommendation():
    await generate_recommendation("long")

async def generate_all_recommendations():
    """Generate all 3 timeframe recommendations."""
    for tf in ("short", "medium", "long"):
        await generate_recommendation(tf)


async def daily_knowledge_consolidation():
    """Daily job: consolidate knowledge for all active symbols."""
    entry = _job_start("knowledge_consolidation")
    from app.engine.knowledge import consolidate_all_symbols
    try:
        results = await consolidate_all_symbols()
        detail = ", ".join(f"{s}={r.get('status')}" for s, r in results.items())
        logger.info(f"Knowledge consolidation: {detail}")
        _job_end(entry, "success", detail)
    except Exception as e:
        logger.error(f"Knowledge consolidation failed: {e}", exc_info=True)
        _job_end(entry, "error", str(e))


def _parse_cron(expr: str) -> dict:
    """Parse a cron expression into APScheduler cron kwargs.

    Supports: minute hour day_of_month month day_of_week
    """
    parts = expr.strip().split()
    if len(parts) != 5:
        raise ValueError(f"Invalid cron expression: {expr} (expected 5 parts)")

    fields = ["minute", "hour", "day", "month", "day_of_week"]
    kwargs = {}
    for field, value in zip(fields, parts):
        if value != "*":
            kwargs[field] = value
    return kwargs


async def agent_analysis_job():
    """Periodic job: run analysis loop for all active agent symbols."""
    entry = _job_start("agent_analysis")
    try:
        from app.agent_trader.analysis_loop import run_analysis_loop
        await run_analysis_loop()
        _job_end(entry, "success")
    except Exception as e:
        _job_end(entry, "error", str(e))
        logger.error("Agent analysis job failed: %s", e)


async def agent_execution_job():
    """Periodic job: run execution loop for all active agent symbols."""
    entry = _job_start("agent_execution")
    try:
        from app.agent_trader.execution_loop import run_execution_loop
        await run_execution_loop()
        _job_end(entry, "success")
    except Exception as e:
        _job_end(entry, "error", str(e))
        logger.error("Agent execution job failed: %s", e)


JOB_FUNCTIONS = {
    "scrape": scheduled_scrape,
    "rec_short": generate_short_recommendation,
    "rec_medium": generate_medium_recommendation,
    "rec_long": generate_long_recommendation,
    "knowledge_consolidation": daily_knowledge_consolidation,
    "agent_analysis": agent_analysis_job,
    "agent_execution": agent_execution_job,
}


def apply_schedules():
    """Apply schedules from schedule.json. Can be called to hot-reload."""
    from app.config import get_schedules

    schedules = get_schedules()

    for job_id, cron_expr in schedules.items():
        func = JOB_FUNCTIONS.get(job_id)
        if not func:
            logger.warning(f"Unknown job ID in schedule: {job_id}")
            continue

        try:
            cron_kwargs = _parse_cron(cron_expr)

            # Remove existing job if present
            existing = scheduler.get_job(job_id)
            if existing:
                scheduler.remove_job(job_id)

            # Allow execution job to coalesce missed runs but never overlap
            extra_kwargs = {}
            if job_id == "agent_execution":
                extra_kwargs["misfire_grace_time"] = 120  # 2 min grace
                extra_kwargs["max_instances"] = 1
                extra_kwargs["coalesce"] = True

            scheduler.add_job(
                func,
                "cron",
                id=job_id,
                replace_existing=True,
                **cron_kwargs,
                **extra_kwargs,
            )
            logger.info(f"  Job '{job_id}' scheduled: {cron_expr}")
        except Exception as e:
            logger.error(f"  Failed to schedule '{job_id}' with '{cron_expr}': {e}")

    return schedules


def start_scheduler():
    settings = get_settings()

    # Startup jobs
    if settings.scrape_on_startup:
        scheduler.add_job(
            scheduled_scrape,
            "date",
            id="scrape_ideas_startup",
            replace_existing=True,
        )

    if settings.analyze_after_scrape:
        scheduler.add_job(
            backfill_analyses,
            "date",
            id="backfill_analyses",
            replace_existing=True,
        )

    scheduler.add_job(
        generate_all_recommendations,
        "date",
        id="recommendations_startup",
        replace_existing=True,
    )

    # Apply cron schedules from schedule.json
    schedules = apply_schedules()

    # Agent trader cron jobs
    if settings.agent_trader_enabled:
        logger.info("Agent trader enabled — registering cron jobs")

    scheduler.start()
    logger.info(f"Scheduler started with cron schedules: {schedules}")


def stop_scheduler():
    scheduler.shutdown(wait=False)
