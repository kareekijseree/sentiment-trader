"""Trade reflection: AI-driven post-trade analysis and lesson extraction.

Triggered immediately when a trade closes. Uses Opus via Agent SDK
to analyze what happened and extract actionable lessons.
"""

import asyncio
import json
import logging
import queue
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path

from app.agent_trader.models import TradeLesson, AgentTrade
from app.database import async_session

logger = logging.getLogger(__name__)


def _build_reflection_prompt(
    trade: dict,
    strategist_rec: str,
    indicators_at_entry: dict,
    current_indicators: dict,
    existing_lessons: list[str],
) -> str:
    """Build reflection prompt for Opus."""

    lessons_text = "\n".join(f"- {l}" for l in existing_lessons) if existing_lessons else "No existing lessons"

    return f"""A trade just closed. Analyze what happened and extract a lesson for future trades.

TRADE DETAILS:
Symbol: {trade['symbol']}
Side: {trade['side'].upper()}
Entry: ${trade['entry_price']:,.2f}
Exit: ${trade['exit_price']:,.2f}
Stop Loss was: ${trade['stop_loss']:,.2f}
Take Profit was: ${trade['take_profit']:,.2f}
PnL: ${trade['pnl']:+.2f} ({trade['pnl_pct']:+.2f}%)
Duration: {trade['duration_min']} minutes
Status: {trade['status']}
Entry reason: {trade['entry_reason']}
Exit reason: {trade['exit_reason']}

STRATEGIST RECOMMENDATION AT ENTRY TIME:
{strategist_rec}

INDICATORS AT ENTRY:
{json.dumps(indicators_at_entry, indent=2)}

CURRENT INDICATORS (at close):
{json.dumps(current_indicators, indent=2)}

EXISTING LESSONS (don't repeat these, add new insights):
{lessons_text}

Use web search to find what happened in the BTC/crypto market during this trade's timeframe if it would help explain the outcome.

Think about:
1. Was the entry timing good or bad?
2. Was the stop loss too tight or well-placed?
3. Did the strategist's recommendation make sense in hindsight?
4. What market conditions contributed to the outcome?
5. What specific, actionable lesson should the executor learn?

Respond with ONLY a JSON object:
{{
    "lesson": "One clear, specific, actionable sentence about what to do or avoid",
    "mistake_pattern": "brief tag, e.g. 'tight_sl', 'counter_trend', 'low_volume_entry', 'good_setup'",
    "market_context": "What was happening in the market (news, events, conditions)",
    "what_happened": "Brief narrative of how the trade played out",
    "confidence": 0.0
}}

The lesson should be specific enough that it can prevent the same mistake or replicate the same success."""


def _run_reflection_query(prompt: str, msg_queue: queue.Queue):
    """Run Agent SDK query for reflection in a dedicated thread."""
    from claude_agent_sdk import query, ClaudeAgentOptions, ResultMessage, AssistantMessage, TextBlock

    if sys.platform == "win32":
        loop = asyncio.ProactorEventLoop()
    else:
        loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    opts = ClaudeAgentOptions(
        model="claude-opus-4-6",
        allowed_tools=["WebSearch", "WebFetch"],
        permission_mode="bypassPermissions",
        max_turns=3,
    )

    async def _gather():
        try:
            result_text = ""
            cost = 0.0
            async for msg in query(prompt=prompt, options=opts):
                if isinstance(msg, AssistantMessage):
                    for block in msg.content:
                        if isinstance(block, TextBlock):
                            result_text = block.text
                elif isinstance(msg, ResultMessage):
                    cost = msg.total_cost_usd or 0
                    if msg.result:
                        result_text = msg.result
            msg_queue.put(("done", result_text, cost))
        except Exception as e:
            msg_queue.put(("error", str(e), 0))

    try:
        loop.run_until_complete(_gather())
    except Exception as e:
        msg_queue.put(("error", str(e), 0))
    finally:
        loop.close()


async def reflect_on_trade(trade: AgentTrade, symbol: str):
    """Run post-trade reflection and store lesson.

    Called immediately after a trade closes in the execution loop.
    """
    logger.info("Starting trade reflection for #%d %s", trade.id, symbol)

    try:
        # Skip if a lesson already exists for this trade (defense against concurrent runs)
        from sqlalchemy import select as _sel
        async with async_session() as db:
            existing = (await db.execute(
                _sel(TradeLesson.id).where(TradeLesson.trade_id == trade.id)
            )).scalar_one_or_none()
            if existing:
                logger.info("Lesson already exists for trade #%d, skipping", trade.id)
                return

        # Build trade dict
        trade_data = {
            "symbol": symbol,
            "side": trade.side,
            "entry_price": trade.entry_price,
            "exit_price": trade.exit_price or trade.entry_price,
            "stop_loss": trade.stop_loss,
            "take_profit": trade.take_profit,
            "pnl": trade.pnl or 0,
            "pnl_pct": trade.pnl_pct or 0,
            "duration_min": (trade.duration_seconds or 0) // 60,
            "status": trade.status,
            "entry_reason": trade.entry_reason or "",
            "exit_reason": trade.exit_reason or "",
        }

        # Get strategist rec context
        from app.agent_trader.haiku_check import get_recommendation
        from app.agent_trader.models import AgentConfig
        from sqlalchemy import select

        async with async_session() as db:
            config = (await db.execute(
                select(AgentConfig).where(AgentConfig.symbol == symbol)
            )).scalar_one_or_none()
            trading_tf = config.trading_timeframe if config else "short"

        rec = await get_recommendation(symbol, trading_tf)
        rec_text = json.dumps(rec, indent=2, default=str) if rec else "No recommendation available"

        # Get indicators
        indicators_at_entry = {}
        try:
            indicators_at_entry = json.loads(trade.indicators_json) if trade.indicators_json else {}
        except (json.JSONDecodeError, TypeError):
            pass

        from app.agent_trader.haiku_check import fetch_indicators, TIMEFRAME_MAP
        tf_config = TIMEFRAME_MAP.get(trading_tf, TIMEFRAME_MAP["short"])
        current_indicators = await fetch_indicators(symbol, tf_config["timing"])

        # Get existing lessons to avoid repeats
        existing = []
        async with async_session() as db:
            from sqlalchemy import desc
            result = await db.execute(
                select(TradeLesson)
                .where(TradeLesson.symbol == symbol)
                .order_by(desc(TradeLesson.created_at))
                .limit(10)
            )
            for l in result.scalars().all():
                existing.append(l.lesson_text)

        # Build prompt
        system = (
            "You are the self-improvement engine of Cortex AI trading system. "
            "Analyze closed trades and extract specific, actionable lessons. "
            "You can search the web for market context. Be honest and specific."
        )
        user_prompt = _build_reflection_prompt(
            trade_data, rec_text, indicators_at_entry, current_indicators, existing
        )
        full_prompt = f"{system}\n\n{user_prompt}"

        # Run Agent SDK
        msg_queue: queue.Queue = queue.Queue()
        thread = threading.Thread(
            target=_run_reflection_query,
            args=(full_prompt, msg_queue),
            daemon=True,
        )
        thread.start()

        try:
            kind, result_text, cost = await asyncio.to_thread(
                msg_queue.get, timeout=90
            )
        except Exception:
            logger.error("Trade reflection timed out")
            return

        if kind == "error":
            logger.error("Trade reflection error: %s", result_text)
            return

        # Log cost
        if cost > 0:
            try:
                entry = {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "idea_id": None,
                    "model": "claude-opus-4-6",
                    "input_tokens": 0, "output_tokens": 0,
                    "thinking_tokens": 0, "total_tokens": 0,
                    "cost_usd": round(cost, 6),
                    "analysis_type": "trade_reflection",
                }
                with open(Path("costs.jsonl"), "a") as f:
                    f.write(json.dumps(entry) + "\n")
            except Exception:
                pass

        # Parse result
        parsed = _parse_reflection(result_text)
        if not parsed:
            logger.warning("Could not parse reflection result")
            return

        # Store lesson
        async with async_session() as db:
            lesson = TradeLesson(
                trade_id=trade.id,
                symbol=symbol,
                side=trade.side,
                outcome="win" if (trade.pnl or 0) > 0 else "loss",
                pnl=trade.pnl or 0,
                pnl_pct=trade.pnl_pct or 0,
                lesson_text=parsed.get("lesson", ""),
                mistake_pattern=parsed.get("mistake_pattern", ""),
                market_context=parsed.get("market_context", ""),
                strategist_said=rec_text[:500],
                what_happened=parsed.get("what_happened", ""),
                confidence=float(parsed.get("confidence", 0.5)),
            )
            db.add(lesson)
            await db.commit()

        logger.info(
            "Trade reflection #%d: [%s] %s",
            trade.id, parsed.get("mistake_pattern", ""), parsed.get("lesson", "")[:100],
        )

    except Exception as e:
        logger.error("Trade reflection failed for #%d: %s", trade.id, e, exc_info=True)


def _parse_reflection(text: str) -> dict | None:
    """Parse reflection JSON from Opus response."""
    if not text:
        return None
    try:
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0].strip()
        elif "```" in text:
            text = text.split("```")[1].split("```")[0].strip()

        start = text.find("{")
        end = text.rfind("}") + 1
        if start >= 0 and end > start:
            return json.loads(text[start:end])
    except (json.JSONDecodeError, ValueError) as e:
        logger.error("Failed to parse reflection: %s", e)
    return None
