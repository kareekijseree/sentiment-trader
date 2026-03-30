"""Episodic memory recommendation engine powered by Claude Opus.

For each timeframe (short/medium/long):
1. Gathers current analyses grouped by timeframe
2. Checks price invalidation (stop loss broken, targets hit)
3. Reads past recommendations + their outcomes (episodic memory)
4. Reads knowledge.md (accumulated learnings)
5. Sends everything to Opus for a reasoned recommendation
6. Updates knowledge.md with new learnings
7. Evaluates past recommendations' outcomes
"""

import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import anthropic

from app.config import get_settings
from app.analyzers.sentiment import classify_timeframe, _recency_weight, HALF_LIVES

logger = logging.getLogger(__name__)

KNOWLEDGE_DIR = Path("knowledge")

def _knowledge_path(symbol: str) -> Path:
    """Get the knowledge file path for a symbol. Falls back to legacy knowledge.md only for BTCUSD."""
    KNOWLEDGE_DIR.mkdir(exist_ok=True)
    path = KNOWLEDGE_DIR / f"{symbol.upper()}.md"
    if not path.exists() and symbol.upper() == "BTCUSD" and Path("knowledge.md").exists():
        return Path("knowledge.md")
    return path
COSTS_FILE = Path("costs.jsonl")

# Pricing per 1M tokens (Haiku 4.5)
OPUS_PRICING = {
    "input": 1.0,
    "output": 5.0,
}

RECOMMENDATION_PROMPT = """You are a {asset_type_label} trading advisor with persistent memory. You learn from your past decisions and continuously improve.

## YOUR ACCUMULATED KNOWLEDGE
{knowledge}

## YOUR PAST RECOMMENDATIONS FOR {timeframe_label} ({timeframe})
{episodic_memory}

## CURRENT MARKET STATE
Symbol: {symbol}
Current Price: ${current_price:,.2f}
24h Change: {price_change_pct:.2f}%
Fear & Greed Index: {fgi_value} ({fgi_label})

## CURRENT IDEA ANALYSES ({timeframe_label})
{ideas_summary}

## INVALIDATED IDEAS
{invalidated_summary}

## TASKS

1. **Evaluate your past recommendations**: For each past recommendation, assess whether it was correct, incorrect, or mixed based on what happened to price. Be honest about mistakes.

2. **Generate recommendation for {timeframe_label} timeframe**:
   - Consider the weighted sentiment from current ideas
   - Factor in market momentum and Fear & Greed
   - Apply lessons from your knowledge and past mistakes
   - Account for invalidated ideas (broken stop losses, hit targets)

3. **Provide a trade setup** (if action is LONG or SHORT):
   - Specific entry price or zone
   - Stop loss level with reasoning
   - Take profit targets (up to 3 levels)
   - Confirmations to wait for before entering
   - Risk/reward ratio
   - If action is HOLD, explain what conditions would change your mind

4. **Reflect and learn**: What patterns do you see? What should you remember for future recommendations?

Respond in this exact JSON format:
{{
    "action": "LONG|SHORT|HOLD",
    "confidence": 0.0,
    "score": 0.0,
    "reasoning": "2-3 sentences explaining your recommendation",
    "trade_setup": {{
        "entry_zone": "e.g. 69500-70000",
        "stop_loss": "e.g. 68000",
        "take_profit": ["e.g. 72000", "74000", "77000"],
        "risk_reward": "e.g. 1:2.5",
        "confirmations": ["e.g. Break above 70.5k with volume", "RSI above 50"],
        "invalidation": "What would invalidate this setup",
        "notes": "Additional context for the trader"
    }},
    "supporting_factors": ["Factor 1", "Factor 2", "Factor 3"],
    "risk_factors": ["Risk 1", "Risk 2"],
    "reflection": "What you observe about your recent performance and current market",
    "past_evaluations": [
        {{"rec_id": 1, "outcome": "correct|incorrect|mixed", "note": "brief explanation"}}
    ],
    "knowledge_updates": {{
        "add": ["New insight to remember..."],
        "revise": ["Correction to a previous belief..."]
    }}
}}

Rules:
- score: -1.0 (extremely bearish) to 1.0 (extremely bullish)
- confidence: 0.0 to 1.0 (how profitable this call would be, considering risk/reward — NOT just accuracy)
- Be specific in reasoning — mention price levels, patterns, and what changed
- For trade_setup: use actual price numbers. If HOLD, set entry/SL/TP to null and explain in notes what you're waiting for
- supporting_factors: 3-5 reasons supporting your recommendation
- risk_factors: 2-3 things that could go wrong
- In reflection, be honest about biases and mistakes
- Knowledge updates should be durable insights, not transient observations
- Your knowledge entries will be tagged with [{timeframe}] — only write insights relevant to THIS timeframe
- If an insight applies to ALL timeframes, explicitly say so and it will be tagged [general]

IMPORTANT TRADING PRINCIPLES:
- Your performance is measured by EXPECTED VALUE (wins x gain - losses x loss), NOT accuracy percentage.
- A 55% accurate system with 2:1 R:R is excellent and highly profitable.
- Making a directional call that's wrong 40% of the time with good R:R generates MORE value than calling HOLD 95% of the time.
- If you identify a trade setup with specific entry/SL/TP, you MUST commit to LONG or SHORT. HOLD with a trade setup is a contradiction.
- HOLD is ONLY appropriate when signals genuinely conflict with no clear lean, or risk/reward is objectively poor at current levels.
- If your HOLD rate exceeds the target for this timeframe, you are failing as a trading advisor. Markets trend more than they range.
- Target HOLD rates: Short-term ~50%, Medium-term ~35%, Long-term ~25%. The rest should be directional calls.

EVALUATION RULES (how your recommendations are graded):
- Short-term: evaluated after 4 hours. Correct if price moved ±0.5% in predicted direction. HOLD is wrong if price moved >0.5% in either direction.
- Medium-term: evaluated after 48 hours. Correct if price moved ±1.5% in predicted direction. HOLD is wrong if price moved >1.5% in either direction.
- Long-term: evaluated after 7 days. Correct if price moved ±3.0% in predicted direction. HOLD is wrong if price moved >3.0% in either direction.
- Your signal has a cooldown: short 1h, medium 6h, long 24h — once you flip direction, it locks in.
- Make your directional calls count, but don't let cooldowns discourage you from making them.

{distribution_context}"""


def _log_cost(timeframe: str, model: str, usage):
    """Log Opus recommendation cost."""
    input_tokens = getattr(usage, "input_tokens", 0)
    output_tokens = getattr(usage, "output_tokens", 0)

    cost_usd = (
        input_tokens * OPUS_PRICING["input"] / 1_000_000
        + output_tokens * OPUS_PRICING["output"] / 1_000_000
    )

    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "idea_id": None,
        "model": model,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": input_tokens + output_tokens,
        "cost_usd": round(cost_usd, 6),
        "analysis_type": f"recommendation_{timeframe}",
    }

    with open(COSTS_FILE, "a") as f:
        f.write(json.dumps(entry) + "\n")

    logger.info(f"  Recommendation cost ({timeframe}): ${cost_usd:.4f} (in={input_tokens}, out={output_tokens})")


def _read_knowledge(symbol: str = "BTCUSD", timeframe: str | None = None) -> str:
    """Read the knowledge file for a symbol, optionally filtered by timeframe.

    Returns entries tagged with the given timeframe + general/untagged entries.
    """
    path = _knowledge_path(symbol)
    if not path.exists():
        return "No accumulated knowledge yet. This is your first recommendation cycle."

    content = path.read_text(encoding="utf-8")

    if timeframe is None:
        if len(content) > 50_000:
            content = content[:50_000] + "\n\n...[knowledge truncated]"
        return content

    # Filter: keep lines tagged with this timeframe, general, or untagged (legacy)
    lines = content.split("\n")
    filtered = []
    for line in lines:
        stripped = line.strip()
        # Keep section headers
        if stripped.startswith("##"):
            filtered.append(line)
        # Keep entries tagged with this timeframe or general
        elif stripped.startswith("- ["):
            if f"[{timeframe}]" in stripped or "[general]" in stripped:
                filtered.append(line)
            # Keep legacy untagged entries (no [short]/[medium]/[long] tag)
            elif not any(f"[{tf}]" in stripped for tf in ("short", "medium", "long")):
                filtered.append(line)
        # Keep metadata/comments
        elif stripped.startswith("<!--") or stripped == "":
            filtered.append(line)

    result = "\n".join(filtered)

    # Cap knowledge to avoid blowing context window (~50k chars ≈ 12k tokens)
    max_chars = 50_000
    if len(result) > max_chars:
        result = result[:max_chars] + "\n\n...[knowledge truncated — keeping most recent entries]"

    return result


def _update_knowledge(updates: dict, symbol: str = "BTCUSD", timeframe: str = "general"):
    """Append new learnings to per-symbol knowledge file. Skips if consolidation is in progress."""
    from app.engine.knowledge import consolidation_in_progress

    if consolidation_in_progress:
        logger.info("  Knowledge update skipped — consolidation in progress")
        return

    if not updates:
        return

    additions = updates.get("add", [])
    revisions = updates.get("revise", [])

    if not additions and not revisions:
        return

    content = _read_knowledge(symbol=symbol)
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    tag = timeframe  # "short", "medium", "long"

    section = f"## {tag.capitalize()}-term Patterns"
    if section not in content:
        content += f"\n\n{section}\n"

    if additions:
        for item in additions:
            content += f"\n- [{tag}] [{timestamp}] {item}"

    if revisions:
        revision_section = f"## {tag.capitalize()}-term Revisions"
        if revision_section not in content:
            content += f"\n\n{revision_section}\n"
        for item in revisions:
            content += f"\n- [{tag}] [{timestamp}] {item}"

    path = _knowledge_path(symbol)
    path.write_text(content, encoding="utf-8")
    logger.info(f"  Knowledge updated [{symbol}/{tag}]: {len(additions)} additions, {len(revisions)} revisions")


def _format_episodic_memory(past_recs: list, current_price: float) -> str:
    """Format past recommendations into readable context."""
    if not past_recs:
        return "No past recommendations for this timeframe yet."

    lines = []
    for rec in past_recs:
        age = datetime.now(timezone.utc) - rec.created_at.replace(tzinfo=timezone.utc) if rec.created_at.tzinfo is None else datetime.now(timezone.utc) - rec.created_at
        age_str = f"{age.total_seconds() / 3600:.0f}h ago"

        price_at = rec.market_price or 0
        if price_at > 0:
            price_change = ((current_price - price_at) / price_at) * 100
            direction = "up" if price_change > 0 else "down"
        else:
            price_change = 0
            direction = "flat"

        outcome_str = f"Outcome: {rec.outcome}" if rec.outcome != "pending" else f"Price went {direction} {abs(price_change):.1f}% since then"

        lines.append(
            f"- Rec #{rec.id} ({age_str}): {rec.action} at ${price_at:,.0f}, "
            f"confidence {rec.confidence:.0%}, score {rec.composite_score:.2f}\n"
            f"  {outcome_str}\n"
            f"  Reasoning: {rec.reasoning[:150]}"
        )

    return "\n".join(lines)


def _format_ideas_summary(analyses_with_ideas: list, current_price: float) -> tuple[str, str, int]:
    """Format current analyses into summary. Returns (ideas_summary, invalidated_summary, invalidated_count)."""
    if not analyses_with_ideas:
        return "No analyzed ideas for this timeframe.", "None.", 0

    valid_lines = []
    invalid_lines = []
    invalidated_count = 0

    for analysis, idea_timestamp, signals_json, title, likes, comments_count, screenshot_path in analyses_with_ideas:
        try:
            signals = json.loads(signals_json) if signals_json else {}
        except (json.JSONDecodeError, TypeError):
            signals = {}

        key_levels = signals.get("key_levels", {})
        stop_loss = key_levels.get("stop_loss")
        targets = key_levels.get("take_profit_targets", [])
        trend = signals.get("trend", {})

        # Check invalidation
        invalidated = False
        invalidation_reason = ""

        try:
            if stop_loss and current_price > 0:
                sl = float(stop_loss)
                if analysis.sentiment == "bullish" and current_price < sl:
                    invalidated = True
                    invalidation_reason = f"Price ${current_price:,.0f} broke below stop loss ${sl:,.0f}"
                elif analysis.sentiment == "bearish" and current_price > sl:
                    invalidated = True
                    invalidation_reason = f"Price ${current_price:,.0f} broke above stop loss ${sl:,.0f}"
        except (ValueError, TypeError):
            pass

        try:
            if targets and current_price > 0:
                numeric_targets = [float(t) for t in targets if str(t).replace('.', '').isdigit()]
                if numeric_targets:
                    all_hit = all(
                        (current_price >= t if analysis.sentiment == "bullish" else current_price <= t)
                        for t in numeric_targets
                    )
                    if all_hit:
                        invalidated = True
                        invalidation_reason = "All take profit targets hit"
        except (ValueError, TypeError):
            pass

        line = (
            f"- \"{title}\" | {analysis.sentiment} ({analysis.sentiment_score:.2f}) | "
            f"confidence: {analysis.confidence:.0%} | "
            f"trend: {trend.get('direction', '?')} ({trend.get('timeframe', '?')}) | "
            f"likes: {likes}"
        )

        if invalidated:
            invalid_lines.append(f"{line}\n  INVALIDATED: {invalidation_reason}")
            invalidated_count += 1
        else:
            valid_lines.append(line)

    ideas_summary = "\n".join(valid_lines) if valid_lines else "No valid ideas."
    invalidated_summary = "\n".join(invalid_lines) if invalid_lines else "None."

    return ideas_summary, invalidated_summary, invalidated_count


def _build_distribution_context(past_recs: list, timeframe: str) -> str:
    """Build a distribution summary for the AI to see its own bias."""
    TARGET_HOLD_RATES = {
        "short": 50,
        "medium": 35,
        "long": 25,
    }
    TARGET_DESCRIPTIONS = {
        "short": "~50% HOLD, ~25% LONG, ~25% SHORT",
        "medium": "~35% HOLD, ~35% LONG, ~30% SHORT",
        "long": "~25% HOLD, ~40% LONG, ~35% SHORT",
    }

    if not past_recs:
        return f"YOUR {timeframe.upper()}-TERM DISTRIBUTION: No history yet. Target: {TARGET_DESCRIPTIONS.get(timeframe, '40% HOLD, 30% LONG, 30% SHORT')}."

    total = len(past_recs)
    holds = len([r for r in past_recs if r.action == "HOLD"])
    longs = len([r for r in past_recs if r.action == "LONG"])
    shorts = len([r for r in past_recs if r.action == "SHORT"])

    hold_pct = holds / total * 100 if total > 0 else 0
    long_pct = longs / total * 100 if total > 0 else 0
    short_pct = shorts / total * 100 if total > 0 else 0

    target = TARGET_HOLD_RATES.get(timeframe, 40)
    target_desc = TARGET_DESCRIPTIONS.get(timeframe, "40% HOLD, 30% LONG, 30% SHORT")

    lines = [
        f"YOUR {timeframe.upper()}-TERM DISTRIBUTION:",
        f"Total: {total} recs. HOLD: {holds} ({hold_pct:.0f}%), LONG: {longs} ({long_pct:.0f}%), SHORT: {shorts} ({short_pct:.0f}%)",
    ]

    if hold_pct > target:
        lines.append(f"⚠️ Your {timeframe}-term HOLD rate ({hold_pct:.0f}%) EXCEEDS the target ({target}%). You are being too conservative.")
        lines.append(f"Target distribution: {target_desc}")
        lines.append("Actively counter this HOLD bias. If you see any directional lean, commit to it.")

    return "\n".join(lines)


class RecommendationEngine:
    """Opus-powered recommendation engine with episodic memory."""

    def __init__(self):
        settings = get_settings()
        self.client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        self.model = settings.recommendation_model

    async def generate_for_timeframe(
        self,
        symbol: str,
        timeframe: str,
        current_price: float,
        price_change_pct: float,
        fgi_value: int,
        fgi_label: str,
        analyses_with_ideas: list,
        past_recommendations: list,
        all_recommendations: list | None = None,
    ) -> dict[str, Any]:
        """Generate a recommendation for a single timeframe."""

        from app.registry import get_asset_type, get_timeframe_config

        asset_type = get_asset_type(symbol)
        asset_type_label = "cryptocurrency" if asset_type == "crypto" else "equity/stock"

        # Get timeframe labels from registry
        tf_config = get_timeframe_config(symbol, timeframe)
        timeframe_label = f"{timeframe.capitalize()}-term ({tf_config.get('label', timeframe)})"

        knowledge = _read_knowledge(symbol=symbol, timeframe=timeframe)
        episodic = _format_episodic_memory(past_recommendations, current_price)
        ideas_summary, invalidated_summary, invalidated_count = _format_ideas_summary(
            analyses_with_ideas, current_price
        )

        distribution_context = _build_distribution_context(all_recommendations or past_recommendations, timeframe)

        prompt = RECOMMENDATION_PROMPT.format(
            asset_type_label=asset_type_label,
            knowledge=knowledge,
            timeframe=timeframe,
            timeframe_label=timeframe_label,
            symbol=symbol,
            current_price=current_price,
            price_change_pct=price_change_pct,
            fgi_value=fgi_value,
            fgi_label=fgi_label,
            ideas_summary=ideas_summary,
            invalidated_summary=invalidated_summary,
            episodic_memory=episodic,
            distribution_context=distribution_context,
        )

        result = await asyncio.to_thread(self._call_opus, prompt, timeframe)

        # Update knowledge file with new learnings tagged by timeframe
        _update_knowledge(result.get("knowledge_updates", {}), symbol=symbol, timeframe=timeframe)

        result["ideas_count"] = len(analyses_with_ideas)
        result["invalidated_count"] = invalidated_count
        result["market_price"] = current_price

        return result

    def _call_opus(self, prompt: str, timeframe: str) -> dict[str, Any]:
        import asyncio
        from app.utils.retry import retry_with_backoff

        settings = get_settings()

        def _create():
            return self.client.messages.create(
                model=self.model,
                max_tokens=16000,
                thinking={
                    "type": "enabled",
                    "budget_tokens": settings.recommendation_thinking_budget,
                },
                messages=[{"role": "user", "content": prompt}],
                timeout=600,
            )

        # Retry with backoff (sync, runs in thread)
        last_err = None
        for attempt in range(4):
            try:
                message = _create()
                break
            except Exception as e:
                last_err = e
                err_str = str(e)
                if any(code in err_str for code in ("429", "500", "502", "503", "overloaded", "rate_limit")):
                    import time
                    delay = min(3 * (2 ** attempt), 30)
                    logger.warning(f"  Opus retry ({timeframe}, attempt {attempt+1}): {err_str[:80]}, waiting {delay}s")
                    time.sleep(delay)
                else:
                    raise
        else:
            raise last_err

        _log_cost(timeframe, self.model, message.usage)

        # Extract text block (skip thinking)
        response_text = ""
        for block in message.content:
            if block.type == "text":
                response_text = block.text
                break

        return self._parse_response(response_text)

    def _parse_response(self, text: str) -> dict[str, Any]:
        try:
            start = text.index("{")
            end = text.rindex("}") + 1
            parsed = json.loads(text[start:end])
            return {
                "action": parsed.get("action", "HOLD"),
                "confidence": float(parsed.get("confidence", 0.5)),
                "score": float(parsed.get("score", 0.0)),
                "reasoning": parsed.get("reasoning", ""),
                "trade_setup": parsed.get("trade_setup", {}),
                "supporting_factors": parsed.get("supporting_factors", []),
                "risk_factors": parsed.get("risk_factors", []),
                "reflection": parsed.get("reflection", ""),
                "past_evaluations": parsed.get("past_evaluations", []),
                "knowledge_updates": parsed.get("knowledge_updates", {}),
            }
        except (ValueError, json.JSONDecodeError) as e:
            logger.warning(f"Failed to parse recommendation response: {e}")
            return {
                "action": "HOLD",
                "confidence": 0.3,
                "score": 0.0,
                "reasoning": text[:500],
                "trade_setup": {},
                "supporting_factors": [],
                "risk_factors": [],
                "reflection": "",
                "past_evaluations": [],
                "knowledge_updates": {},
            }
