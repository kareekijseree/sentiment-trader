"""Knowledge consolidation engine.

Runs daily to:
1. Archive raw knowledge to knowledge_archive/{date}.md
2. Send full knowledge to Opus for critical analysis and consolidation
3. Write back a lean, structured, bias-checked knowledge file

The consolidation prompt is the most important prompt in the system —
it has cascading effects on all future recommendations.
"""

import asyncio
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import anthropic

from app.config import get_settings

logger = logging.getLogger(__name__)

# Flag to prevent recommendation jobs from writing to knowledge during consolidation
consolidation_in_progress = False

KNOWLEDGE_DIR = Path("knowledge")
ARCHIVE_DIR = Path("knowledge_archive")


def _knowledge_path(symbol: str) -> Path:
    KNOWLEDGE_DIR.mkdir(exist_ok=True)
    path = KNOWLEDGE_DIR / f"{symbol.upper()}.md"
    if not path.exists() and symbol.upper() == "BTCUSD" and Path("knowledge.md").exists():
        return Path("knowledge.md")
    return path


def _archive_dir(symbol: str) -> Path:
    d = ARCHIVE_DIR / symbol.upper()
    d.mkdir(parents=True, exist_ok=True)
    return d
COSTS_FILE = Path("costs.jsonl")

OPUS_PRICING = {"input": 1.0, "output": 5.0}

CONSOLIDATION_PROMPT = """You are a meta-cognitive analyst reviewing the accumulated knowledge of an AI trading advisor called Cortex AI.

Your job is critically important: you must consolidate, validate, and correct this knowledge. Future trading recommendations will be based ENTIRELY on what you write here. Errors, biases, or redundancies you miss will compound into bad recommendations.

## RAW KNOWLEDGE TO CONSOLIDATE
{raw_knowledge}

## RECOMMENDATION PERFORMANCE DATA
{performance_summary}

## YOUR TASKS

### Task 1: Identify and Flag Biases
Examine the knowledge for self-reinforcing patterns. Common traps:
- **HOLD bias**: If the advisor calls HOLD excessively (>70% of the time), this is likely a bias, not genuine market insight. HOLD is the "safe" call that's easy to get right — it doesn't mean it's the best call.
- **Accuracy gaming**: If the advisor references its own accuracy rate as evidence for a strategy, this is circular reasoning. High accuracy on HOLD doesn't mean HOLD was the right call.
- **Confirmation bias**: Repeated entries saying the same thing ("patience works", "wait for confirmation") are not separate insights — they're the same belief echoed.
- **Anchoring**: Fixation on specific price levels or patterns ("decision box at $X") beyond their relevance period.

### Task 2: Validate Against Actual Outcomes
Cross-check claimed patterns against the performance data:
- Did directional calls (LONG/SHORT) actually underperform HOLD, or was the advisor just not making enough of them?
- Were there obvious directional moves that the advisor missed by calling HOLD?
- Are the "learned patterns" actually predictive, or just narrative fitting?

### Task 3: Consolidate into Structured Knowledge
Rewrite the knowledge into these EXACT sections with HARD LIMITS:

```
## Short-term Patterns (max 10 entries)
Patterns specific to < 4H timeframe (scalping, day trading).
Tag each entry with [short].

## Medium-term Patterns (max 10 entries)
Patterns specific to 1D-3D timeframe (swing trading).
Tag each entry with [medium].

## Long-term Patterns (max 10 entries)
Patterns specific to 1W+ timeframe (position trading).
Tag each entry with [long].

## General Patterns (max 10 entries)
Patterns confirmed across multiple timeframes.
Tag each entry with [general].

## Trading Rules (max 10 entries)
Concrete, actionable rules. State which timeframe they apply to.
Each rule should be falsifiable — state when it would be wrong.

## Biases & Blind Spots (max 10 entries)
Self-identified biases per timeframe.
Be brutally honest. If the advisor has been too conservative, say so.

## What Works (max 5 entries)
Strategies proven effective with evidence. State which timeframe.

## What Doesn't Work (max 5 entries)
Strategies tried and failed. Include why and which timeframe.

## Open Questions (max 5 entries)
Unresolved observations that need more data to confirm or deny.

## Performance Reality Check
Honest assessment per timeframe.
Include: action distribution, hit rates by action type per timeframe,
whether HOLD is being overused, missed opportunities.
```

### Task 4: Self-Validation
Before finalizing, ask yourself:
1. If a human trader read this knowledge, would they find it actionable?
2. Are there any insights that are just "common sense" dressed up as learned wisdom?
3. Is this knowledge specific enough to be useful, or so general it could apply to anything?
4. Would this knowledge lead to a balanced mix of LONG/SHORT/HOLD calls, or perpetuate a bias?
5. Are there any contradictions between entries?

Remove anything that fails these checks.

## RESPONSE FORMAT

Return the consolidated knowledge as a SINGLE markdown string in this JSON:
{{
    "consolidated_knowledge": "## Market Patterns\\n- ...\\n\\n## Trading Rules\\n- ...\\n...",
    "entries_removed": 0,
    "entries_kept": 0,
    "biases_identified": ["bias 1", "bias 2"],
    "key_corrections": ["correction 1", "correction 2"],
    "validation_notes": "Your honest assessment of the knowledge quality"
}}

CRITICAL RULES:
- Entries are tagged with [short], [medium], [long], or [general] — preserve these tags
- If an entry has no tag, assign the most appropriate one based on its content
- If a finding appears across multiple timeframes, promote it to [general]
- A finding that's true for short-term may NOT apply to long-term — keep them separate
- Maximum 80 entries total across all sections
- Every entry must be a unique, non-redundant insight
- Remove ALL self-referencing accuracy claims ("my HOLD accuracy is 100%")
- Remove ALL variations of "patience is good" unless backed by specific evidence
- Flag when HOLD percentage exceeds 60% as a potential bias issue
- Each entry should be ONE sentence, specific and actionable
- Preserve genuinely useful market observations even if they're uncomfortable
- Be skeptical of pattern claims — correlation is not causation"""


def _log_cost(model: str, usage):
    """Log consolidation cost."""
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
        "analysis_type": "knowledge_consolidation",
    }
    with open(COSTS_FILE, "a") as f:
        f.write(json.dumps(entry) + "\n")
    logger.info(f"  Consolidation cost: ${cost_usd:.4f} (in={input_tokens}, out={output_tokens})")


def _get_performance_summary(db_path: str = "sentiment_trader.db") -> str:
    """Get recommendation performance stats for the consolidation prompt."""
    import sqlite3
    conn = sqlite3.connect(db_path)

    total = conn.execute("SELECT COUNT(*) FROM recommendations").fetchone()[0]
    if total == 0:
        return "No recommendations yet."

    lines = []

    # Action distribution
    dist = conn.execute(
        "SELECT action, COUNT(*) as cnt FROM recommendations GROUP BY action ORDER BY cnt DESC"
    ).fetchall()
    lines.append("Action distribution:")
    for action, cnt in dist:
        pct = cnt / total * 100
        lines.append(f"  {action}: {cnt} ({pct:.0f}%)")

    # By timeframe
    tf_dist = conn.execute(
        "SELECT timeframe, action, COUNT(*) FROM recommendations GROUP BY timeframe, action ORDER BY timeframe, action"
    ).fetchall()
    lines.append("\nBy timeframe:")
    for tf, action, cnt in tf_dist:
        lines.append(f"  {tf}/{action}: {cnt}")

    # Outcomes
    outcomes = conn.execute(
        "SELECT outcome, COUNT(*) FROM recommendations WHERE outcome != 'pending' GROUP BY outcome"
    ).fetchall()
    if outcomes:
        lines.append("\nOutcomes (evaluated only):")
        for outcome, cnt in outcomes:
            lines.append(f"  {outcome}: {cnt}")

    # Outcome by action
    action_outcomes = conn.execute("""
        SELECT action, outcome, COUNT(*)
        FROM recommendations
        WHERE outcome != 'pending'
        GROUP BY action, outcome
        ORDER BY action, outcome
    """).fetchall()
    if action_outcomes:
        lines.append("\nOutcomes by action:")
        for action, outcome, cnt in action_outcomes:
            lines.append(f"  {action}/{outcome}: {cnt}")

    # HOLD percentage warning
    hold_count = conn.execute("SELECT COUNT(*) FROM recommendations WHERE action='HOLD'").fetchone()[0]
    hold_pct = hold_count / total * 100 if total > 0 else 0
    if hold_pct > 60:
        lines.append(f"\n⚠️ WARNING: HOLD makes up {hold_pct:.0f}% of all recommendations. This is likely a bias issue.")

    conn.close()
    return "\n".join(lines)


async def _send_consolidation_notification(result: dict):
    """Send a Telegram notification with consolidation summary."""
    import httpx
    from app.config import get_settings

    settings = get_settings()
    if not settings.telegram_enabled or not settings.telegram_bot_token:
        return

    kept = result.get("entries_kept", "?")
    removed = result.get("entries_removed", "?")
    biases = result.get("biases_identified", [])
    corrections = result.get("key_corrections", [])
    notes = result.get("validation_notes", "")

    lines = [
        "🧠 *Knowledge Consolidation Complete*",
        "",
        f"Entries: `{kept}` kept, `{removed}` removed",
    ]

    if biases:
        lines.append("")
        lines.append("⚠️ *Biases Identified*")
        for b in biases[:5]:
            lines.append(f"  • {b}")

    if corrections:
        lines.append("")
        lines.append("🔧 *Key Corrections*")
        for c in corrections[:5]:
            lines.append(f"  • {c}")

    if notes:
        lines.append("")
        lines.append(f"📝 _{notes[:300]}_")

    message = "\n".join(lines)

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(
                f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage",
                json={
                    "chat_id": settings.telegram_chat_id,
                    "text": message,
                    "parse_mode": "Markdown",
                    "disable_web_page_preview": True,
                },
            )
            logger.info("Consolidation notification sent to Telegram")
    except Exception as e:
        logger.error(f"Failed to send consolidation notification: {e}")


async def consolidate_knowledge(symbol: str = "BTCUSD") -> dict[str, Any]:
    """Run the daily knowledge consolidation for a specific symbol."""
    global consolidation_in_progress
    settings = get_settings()
    consolidation_in_progress = True
    logger.info(f"Consolidation started for {symbol} — knowledge updates paused")

    try:
        return await _run_consolidation(settings, symbol)
    finally:
        consolidation_in_progress = False
        logger.info(f"Consolidation finished for {symbol} — knowledge updates resumed")


async def consolidate_all_symbols() -> dict[str, Any]:
    """Consolidate knowledge for all active symbols."""
    from app.registry import get_active_symbols
    results = {}
    for symbol in get_active_symbols():
        try:
            results[symbol] = await consolidate_knowledge(symbol)
        except Exception as e:
            logger.error(f"Consolidation failed for {symbol}: {e}")
            results[symbol] = {"status": "error", "reason": str(e)}
    return results


def _preprocess_knowledge(raw: str) -> str:
    """Group semantically similar entries with occurrence counts.

    Converts 1300 raw entries into ~100-200 grouped entries,
    small enough for the API while preserving signal (counts show fixation/bias).
    """
    from difflib import SequenceMatcher

    lines = raw.split("\n")
    entries = []
    non_entries = []

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("- ["):
            # Extract content after timestamp
            try:
                idx = stripped.index("]", 3)
                content = stripped[idx + 1:].strip()
                timestamp = stripped[2:idx]
                entries.append({"content": content, "timestamp": timestamp, "raw": stripped})
            except ValueError:
                non_entries.append(line)
        else:
            non_entries.append(line)

    if len(entries) <= 100:
        return raw  # Small enough, no need to compress

    # Group similar entries (>80% similar text)
    groups: list[dict] = []
    used = set()

    for i, entry in enumerate(entries):
        if i in used:
            continue

        group = {
            "representative": entry["content"],
            "count": 1,
            "first_seen": entry["timestamp"],
            "last_seen": entry["timestamp"],
        }
        used.add(i)

        for j in range(i + 1, len(entries)):
            if j in used:
                continue
            # Quick length check before expensive comparison
            if abs(len(entry["content"]) - len(entries[j]["content"])) > len(entry["content"]) * 0.5:
                continue
            ratio = SequenceMatcher(None, entry["content"][:100], entries[j]["content"][:100]).ratio()
            if ratio > 0.7:
                group["count"] += 1
                group["last_seen"] = entries[j]["timestamp"]
                used.add(j)

        groups.append(group)

    # Sort by count descending
    groups.sort(key=lambda g: g["count"], reverse=True)

    # Build compressed output
    output_lines = [
        f"## Pre-processed Knowledge Summary",
        f"Original: {len(entries)} entries, compressed to {len(groups)} unique groups.\n",
    ]

    # High-frequency entries (likely biases)
    high_freq = [g for g in groups if g["count"] >= 5]
    if high_freq:
        output_lines.append(f"### High-Frequency Entries (appeared 5+ times — potential biases)")
        for g in high_freq:
            output_lines.append(
                f"- [{g['count']}x, {g['first_seen']} to {g['last_seen']}] {g['representative']}"
            )
        output_lines.append("")

    # Medium-frequency
    mid_freq = [g for g in groups if 2 <= g["count"] < 5]
    if mid_freq:
        output_lines.append(f"### Repeated Entries (2-4 times)")
        for g in mid_freq:
            output_lines.append(
                f"- [{g['count']}x] {g['representative']}"
            )
        output_lines.append("")

    # Unique entries (appeared once — likely genuine insights)
    unique = [g for g in groups if g["count"] == 1]
    if unique:
        output_lines.append(f"### Unique Entries (appeared once)")
        for g in unique:
            output_lines.append(f"- {g['representative']}")

    result = "\n".join(output_lines)
    return result


async def _run_consolidation(settings, symbol: str = "BTCUSD") -> dict[str, Any]:
    KNOWLEDGE_FILE = _knowledge_path(symbol)
    if not KNOWLEDGE_FILE.exists():
        logger.info("No knowledge file to consolidate")
        return {"status": "skipped", "reason": "no knowledge file"}

    raw_knowledge = KNOWLEDGE_FILE.read_text(encoding="utf-8")
    if len(raw_knowledge.strip()) < 100:
        logger.info("Knowledge file too small to consolidate")
        return {"status": "skipped", "reason": "too small"}

    # 1. Archive full raw knowledge
    sym_archive = _archive_dir(symbol)
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    archive_path = sym_archive / f"{date_str}.md"
    archive_path.write_text(raw_knowledge, encoding="utf-8")
    logger.info(f"Archived raw knowledge for {symbol} to {archive_path} ({len(raw_knowledge):,} chars)")

    # 2. Pre-process: group similar entries with counts
    processed_knowledge = _preprocess_knowledge(raw_knowledge)
    logger.info(f"Pre-processed: {len(raw_knowledge):,} -> {len(processed_knowledge):,} chars")

    # 3. Get performance data
    performance = _get_performance_summary()

    # 4. Build prompt
    prompt = CONSOLIDATION_PROMPT.format(
        raw_knowledge=processed_knowledge,
        performance_summary=performance,
    )

    # 4. Call Opus with high thinking budget (same pattern as recommendation engine)
    client = anthropic.Anthropic(api_key=settings.anthropic_api_key)

    logger.info(f"Calling Opus for knowledge consolidation ({len(prompt)} chars)...")

    def _call():
        return client.messages.create(
            model=settings.recommendation_model,
            max_tokens=16000,
            thinking={
                "type": "enabled",
                "budget_tokens": settings.recommendation_thinking_budget,
            },
            messages=[{"role": "user", "content": prompt}],
            timeout=600,
        )

    def _call_with_retry():
        import time
        last_err = None
        for attempt in range(4):
            try:
                return _call()
            except Exception as e:
                last_err = e
                err_str = str(e)
                if any(code in err_str for code in ("429", "500", "502", "503", "overloaded", "rate_limit", "Connection")):
                    delay = min(3 * (2 ** attempt), 30)
                    logger.warning(f"  Consolidation retry ({symbol}, attempt {attempt+1}): {err_str[:80]}, waiting {delay}s")
                    time.sleep(delay)
                else:
                    raise
        raise last_err

    message = await asyncio.to_thread(_call_with_retry)

    _log_cost(settings.recommendation_model, message.usage)

    # 5. Parse response
    response_text = ""
    for block in message.content:
        if block.type == "text":
            response_text = block.text
            break

    try:
        start = response_text.index("{")
        end = response_text.rindex("}") + 1
        result = json.loads(response_text[start:end])
    except (ValueError, json.JSONDecodeError) as e:
        logger.error(f"Failed to parse consolidation response: {e}")
        return {"status": "error", "reason": str(e)}

    # 6. Write consolidated knowledge
    consolidated = result.get("consolidated_knowledge", "")
    if consolidated and len(consolidated) > 50:
        # Add metadata header
        header = f"<!-- Consolidated on {date_str} by Opus -->\n"
        header += f"<!-- Entries: {result.get('entries_kept', '?')} kept, {result.get('entries_removed', '?')} removed -->\n"
        header += f"<!-- Biases flagged: {', '.join(result.get('biases_identified', []))} -->\n\n"

        KNOWLEDGE_FILE.write_text(header + consolidated, encoding="utf-8")

        logger.info(
            f"Knowledge consolidated: {result.get('entries_kept', '?')} kept, "
            f"{result.get('entries_removed', '?')} removed, "
            f"{len(result.get('biases_identified', []))} biases flagged"
        )
        # Send Telegram notification
        await _send_consolidation_notification(result)

    else:
        logger.warning("Consolidation returned empty knowledge — keeping original")

    return {
        "status": "success",
        "entries_kept": result.get("entries_kept"),
        "entries_removed": result.get("entries_removed"),
        "biases_identified": result.get("biases_identified", []),
        "key_corrections": result.get("key_corrections", []),
        "validation_notes": result.get("validation_notes", ""),
    }
