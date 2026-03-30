"""Telegram bot: command handler + conversational AI chat.

Commands are free (direct data lookups).
Free-form questions go to Claude (model from config) with full Cortex context.
"""

import asyncio
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import anthropic
import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org/bot{token}"
COSTS_FILE = Path("costs.jsonl")
KNOWLEDGE_FILE = Path("knowledge.md")
CHAT_PRICING_MAP = {
    "claude-haiku-4-5-20251001": {"input": 1.0, "output": 5.0},
    "claude-sonnet-4-6": {"input": 3.0, "output": 15.0},
    "claude-sonnet-4-20250514": {"input": 3.0, "output": 15.0},
    "claude-opus-4-6": {"input": 5.0, "output": 25.0},
    "claude-opus-4-20250514": {"input": 15.0, "output": 75.0},
}

SYSTEM_PROMPT = """You are Cortex AI, an AI-powered trading intelligence system. You analyze TradingView ideas for multiple assets (crypto and stocks), generate trade recommendations using episodic memory, and continuously learn from your past decisions.

You currently track these assets: {active_symbols}

Answer the user's question based on the context below. Be concise, specific, and trading-focused. Use numbers and price levels when relevant. If the user asks about a specific asset, focus on that one.

## MARKET DATA
{market_context}

## TRADE SIGNALS
{signals_context}

## COMMUNITY SENTIMENT
{sentiment_context}

## KNOWLEDGE
{knowledge}

## SYSTEM STATUS
{system_status}

Keep responses under 300 words. Use Telegram-friendly formatting (no markdown tables, use bullet points)."""


def _log_chat_cost(model: str, usage):
    input_tokens = getattr(usage, "input_tokens", 0)
    output_tokens = getattr(usage, "output_tokens", 0)
    pricing = CHAT_PRICING_MAP.get(model, {"input": 3.0, "output": 15.0})
    cost_usd = input_tokens * pricing["input"] / 1e6 + output_tokens * pricing["output"] / 1e6
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "idea_id": None,
        "model": model,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": input_tokens + output_tokens,
        "cost_usd": round(cost_usd, 6),
        "analysis_type": "telegram_chat",
    }
    with open(COSTS_FILE, "a") as f:
        f.write(json.dumps(entry) + "\n")


async def _get_market_context() -> str:
    try:
        from app.registry import get_active_symbols
        from app.market.router import get_market_provider
        lines = []
        for symbol in get_active_symbols():
            try:
                provider = get_market_provider(symbol)
                data = await provider.get_price(symbol)
                lines.append(f"{symbol}: ${data['price']:,.2f} ({data['price_change_pct_24h']:+.2f}%)")
            except Exception:
                pass
        return "\n".join(lines) if lines else "Market data unavailable"
    except Exception:
        return "Market data unavailable"


async def _get_signals_context() -> str:
    try:
        from app.database import async_session
        from app.models.recommendation import Recommendation
        from app.registry import get_active_symbols
        from sqlalchemy import select

        lines = []
        async with async_session() as db:
            for symbol in get_active_symbols():
                symbol_lines = []
                for tf in ("short", "medium", "long"):
                    stmt = (
                        select(Recommendation)
                        .where(Recommendation.symbol == symbol)
                        .where(Recommendation.timeframe == tf)
                        .order_by(Recommendation.created_at.desc())
                        .limit(1)
                    )
                    result = await db.execute(stmt)
                    rec = result.scalar_one_or_none()
                    if rec:
                        symbol_lines.append(f"  {tf}: {rec.action} ({rec.composite_score:+.2f})")
                if symbol_lines:
                    lines.append(f"{symbol}:\n" + "\n".join(symbol_lines))
        return "\n".join(lines) if lines else "No signals generated yet"
    except Exception:
        return "Signals unavailable"


async def _get_sentiment_context() -> str:
    try:
        from app.database import async_session
        from app.models.analysis import Analysis
        from app.models.idea import Idea
        from app.analyzers.sentiment import aggregate_sentiment
        from app.registry import get_active_symbols
        from sqlalchemy import select

        lines = []
        async with async_session() as db:
            for symbol in get_active_symbols():
                stmt = (
                    select(Analysis, Idea.timestamp)
                    .join(Idea)
                    .where(Idea.symbol == symbol)
                    .order_by(Idea.timestamp.desc())
                    .limit(100)
                )
                result = await db.execute(stmt)
                rows = result.all()
                if rows:
                    analyses = [
                        {"sentiment": a.sentiment, "sentiment_score": a.sentiment_score,
                         "confidence": a.confidence, "analysis_type": a.analysis_type, "idea_timestamp": ts}
                        for a, ts in rows
                    ]
                    agg = aggregate_sentiment(analyses)
                    lines.append(f"{symbol}: {agg['overall_sentiment'].upper()} (B:{agg['bullish_count']} N:{agg['neutral_count']} Be:{agg['bearish_count']})")
        return "\n".join(lines) if lines else "No sentiment data yet"
    except Exception:
        return "Sentiment unavailable"


def _get_knowledge() -> str:
    from app.registry import get_active_symbols
    from app.engine.recommendation import _knowledge_path

    parts = []
    for symbol in get_active_symbols():
        path = _knowledge_path(symbol)
        if path.exists():
            content = path.read_text(encoding="utf-8")
            if len(content) > 1500:
                content = content[:1500] + "\n...[truncated]"
            parts.append(f"### {symbol}\n{content}")
    return "\n\n".join(parts) if parts else "No knowledge accumulated yet"


async def _get_system_status() -> str:
    try:
        from app.database import async_session
        from app.models.idea import Idea
        from sqlalchemy import select, func

        async with async_session() as db:
            total = (await db.execute(select(func.count()).select_from(Idea))).scalar() or 0
        return f"Total ideas: {total}"
    except Exception:
        return "Status unavailable"


# --- Command handlers ---

async def _handle_signal() -> str:
    ctx = await _get_signals_context()
    market = await _get_market_context()
    return f"📊 *Trade Signals*\n\n💰 *Prices*\n{market}\n\n📈 *Signals*\n{ctx}"


async def _handle_price() -> str:
    ctx = await _get_market_context()
    return f"💰 *Market Data*\n\n{ctx}"


async def _handle_sentiment() -> str:
    ctx = await _get_sentiment_context()
    return f"📈 *Community Sentiment*\n\n{ctx}"


async def _handle_status() -> str:
    from app.registry import get_active_symbols
    status = await _get_system_status()
    symbols = ", ".join(get_active_symbols())
    return f"🔧 *System Status*\n\n{status}\nActive assets: {symbols}"


async def _handle_costs() -> str:
    if not COSTS_FILE.exists():
        return "No costs recorded yet."
    entries = [json.loads(l) for l in COSTS_FILE.read_text().strip().split("\n") if l]
    total = sum(e.get("cost_usd", 0) for e in entries)
    calls = len(entries)
    return f"💵 *API Costs*\n\nTotal: ${total:.2f}\nCalls: {calls}\nAvg: ${total / calls:.4f}/call" if calls else "No costs yet."


async def _handle_memory() -> str:
    knowledge = _get_knowledge()
    if len(knowledge) > 3000:
        knowledge = knowledge[:3000] + "\n...[truncated]"
    return f"🧠 *AI Knowledge*\n\n{knowledge}"


async def _handle_help() -> str:
    from app.registry import get_active_symbols
    symbols = ", ".join(get_active_symbols())
    return (
        "🧠 *Cortex AI Commands*\n\n"
        "/signal — Trade signals (all assets)\n"
        "/price — Live prices (all assets)\n"
        "/sentiment — Community sentiment\n"
        "/status — System health\n"
        "/costs — API cost summary\n"
        "/memory — AI knowledge summary\n"
        "/help — This message\n\n"
        f"📊 Active assets: {symbols}\n\n"
        "Or just ask me anything! Examples:\n"
        "• _What's your view on MSFT?_\n"
        "• _Why are you holding on BTC?_\n"
        "• _Compare TSLA and MSFT sentiment_"
    )


COMMANDS = {
    "/signal": _handle_signal,
    "/price": _handle_price,
    "/sentiment": _handle_sentiment,
    "/status": _handle_status,
    "/costs": _handle_costs,
    "/memory": _handle_memory,
    "/help": _handle_help,
    "/start": _handle_help,
}


async def _handle_chat(question: str) -> str:
    """Handle free-form questions using Claude."""
    settings = get_settings()
    chat_model = settings.claude_model

    market = await _get_market_context()
    signals = await _get_signals_context()
    sentiment = await _get_sentiment_context()
    knowledge = _get_knowledge()
    status = await _get_system_status()

    from app.registry import get_active_symbols
    active = ", ".join(get_active_symbols())

    system = SYSTEM_PROMPT.format(
        active_symbols=active,
        market_context=market,
        signals_context=signals,
        sentiment_context=sentiment,
        knowledge=knowledge,
        system_status=status,
    )

    client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

    try:
        message = await asyncio.to_thread(
            lambda: client.messages.create(
                model=chat_model,
                max_tokens=1024,
                system=system,
                messages=[{"role": "user", "content": question}],
                timeout=30,
            )
        )

        _log_chat_cost(chat_model, message.usage)

        response = message.content[0].text
        # Truncate for Telegram (4096 char limit)
        if len(response) > 3800:
            response = response[:3800] + "\n\n...[truncated]"
        return response

    except Exception as e:
        logger.error(f"Chat failed: {e}")
        return f"Sorry, I couldn't process that. Error: {str(e)[:100]}"


async def _send_message(token: str, chat_id: str, text: str):
    """Send a message via Telegram."""
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(
                f"{TELEGRAM_API.format(token=token)}/sendMessage",
                json={
                    "chat_id": chat_id,
                    "text": text,
                    "parse_mode": "Markdown",
                    "disable_web_page_preview": True,
                },
            )
    except Exception as e:
        logger.error(f"Failed to send Telegram message: {e}")


async def _process_message(token: str, message: dict):
    """Process an incoming Telegram message."""
    chat_id = str(message.get("chat", {}).get("id", ""))
    text = message.get("text", "").strip()

    if not text or not chat_id:
        return

    # Check if it's a command
    cmd = text.split()[0].lower().split("@")[0]  # Handle "/signal@botname"
    if cmd in COMMANDS:
        response = await COMMANDS[cmd]()
    else:
        # Free-form question → Claude
        response = await _handle_chat(text)

    await _send_message(token, chat_id, response)


async def run_telegram_bot():
    """Long-polling loop for Telegram bot."""
    settings = get_settings()
    if not settings.telegram_enabled or not settings.telegram_bot_token:
        logger.info("Telegram bot disabled")
        return

    token = settings.telegram_bot_token
    offset = 0
    logger.info("Telegram bot started (long-polling)")

    while True:
        try:
            async with httpx.AsyncClient(timeout=35) as client:
                resp = await client.get(
                    f"{TELEGRAM_API.format(token=token)}/getUpdates",
                    params={"offset": offset, "timeout": 30},
                )
                if resp.status_code != 200:
                    await asyncio.sleep(5)
                    continue

                data = resp.json()
                for update in data.get("result", []):
                    offset = update["update_id"] + 1
                    if "message" in update:
                        await _process_message(token, update["message"])

        except asyncio.CancelledError:
            logger.info("Telegram bot stopping")
            break
        except Exception as e:
            logger.error(f"Telegram bot error: {e}")
            await asyncio.sleep(5)
