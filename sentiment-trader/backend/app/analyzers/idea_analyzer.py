import asyncio
import base64
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import anthropic

from app.config import get_settings

logger = logging.getLogger(__name__)

COSTS_FILE = Path("costs.jsonl")

# Pricing per 1M tokens (Haiku 4.5)
PRICING = {
    "input": 1.0,
    "output": 5.0,
    "thinking": 5.0,
}

ANALYSIS_PROMPT = """You are a {asset_type_label} trading analyst. Analyze the following TradingView idea and extract detailed trading intelligence.

**Title:** {title}
**Author:** {author}
**Description:** {description}
**Comments:** {comments}
**Likes:** {likes} | **Comments Count:** {comments_count}

{chart_instruction}

Extract the following:

1. **Key Price Levels**: Identify specific support zones and resistance zones the author mentions or implies. Include approximate price values when stated.

2. **Action Zones**: Where does the author plan to take action? Entry price, take-profit targets, stop-loss levels. What conditions trigger their trade?

3. **Trend Analysis**: What trend does the author see? (uptrend, downtrend, sideways, reversal). On what timeframe?

4. **Conditions & Triggers**: What specific conditions is the author watching for before acting? (e.g., "break above 70k", "retest of support", "volume confirmation", "close above MA")

5. **Patterns**: What chart patterns or formations does the author identify or expect? (e.g., head & shoulders, wedge, flag, double bottom, triangle, channel)

6. **Sentiment & Conviction**: Overall bullish/bearish/neutral. How confident is the author in their analysis?

Respond in this exact JSON format:
{{
    "sentiment": "bullish|bearish|neutral",
    "sentiment_score": 0.0,
    "confidence": 0.0,
    "key_levels": {{
        "support_zones": [],
        "resistance_zones": [],
        "entry_price": null,
        "take_profit_targets": [],
        "stop_loss": null
    }},
    "trend": {{
        "direction": "uptrend|downtrend|sideways|reversal",
        "timeframe": "",
        "strength": "strong|moderate|weak"
    }},
    "conditions": [],
    "patterns": [],
    "signals": {{
        "author_conviction": "strong|moderate|weak",
        "reasoning_quality": "high|medium|low",
        "community_agreement": "strong_agree|agree|mixed|disagree|strong_disagree",
        "key_points": []
    }},
    "summary": ""
}}

Rules:
- sentiment_score: -1.0 (extremely bearish) to 1.0 (extremely bullish)
- confidence: 0.0 to 1.0 (how confident YOU are in this analysis, based on the quality of the idea)
- For price levels, use numbers only (no $ sign). Use null if not mentioned.
- For conditions, list each as a short actionable string (e.g. "Break above 72000 with volume", "RSI oversold bounce")
- For patterns, list pattern names (e.g. "ascending triangle", "bull flag", "inverse head and shoulders")
- Keep summary to 2-3 sentences focusing on the author's core thesis"""

CHART_INSTRUCTION_WITH_IMAGE = "A chart image is attached. Use BOTH the chart image and the text description to form your analysis. The chart may show patterns, levels, and annotations not mentioned in the text."
CHART_INSTRUCTION_TEXT_ONLY = "No chart image is available. Analyze based on the text description only."


def _log_cost(idea_id: int | None, model: str, usage, analysis_type: str):
    """Append cost entry to costs.jsonl.

    With extended thinking enabled, output_tokens includes both
    thinking tokens and response tokens (SDK doesn't separate them).
    """
    input_tokens = getattr(usage, "input_tokens", 0)
    output_tokens = getattr(usage, "output_tokens", 0)  # includes thinking + response

    cost_usd = (
        input_tokens * PRICING["input"] / 1_000_000
        + output_tokens * PRICING["output"] / 1_000_000
    )

    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "idea_id": idea_id,
        "model": model,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": input_tokens + output_tokens,
        "cost_usd": round(cost_usd, 6),
        "analysis_type": analysis_type,
    }

    with open(COSTS_FILE, "a") as f:
        f.write(json.dumps(entry) + "\n")

    logger.info(f"  Cost: ${cost_usd:.4f} (in={input_tokens}, out={output_tokens})")


class IdeaAnalyzer:
    """Unified analyzer: sends chart image + text to Claude in one call."""

    def __init__(self):
        settings = get_settings()
        self.client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        self.model = settings.claude_model

    async def analyze(self, idea_data: dict[str, Any], idea_id: int | None = None, symbol: str = "BTCUSD") -> dict[str, Any]:
        """Analyze a single idea. Sends chart + text together if screenshot exists."""
        from app.registry import get_asset_type
        asset_type = get_asset_type(symbol)
        asset_type_label = "cryptocurrency" if asset_type == "crypto" else "equity/stock"

        screenshot_path = idea_data.get("screenshot_path")
        has_chart = screenshot_path and Path(screenshot_path).exists()

        prompt = ANALYSIS_PROMPT.format(
            asset_type_label=asset_type_label,
            title=idea_data.get("title", ""),
            author=idea_data.get("author", "unknown"),
            description=idea_data.get("description", ""),
            comments=idea_data.get("comments_json", "No comments available"),
            likes=idea_data.get("likes", 0),
            comments_count=idea_data.get("comments_count", 0),
            chart_instruction=CHART_INSTRUCTION_WITH_IMAGE if has_chart else CHART_INSTRUCTION_TEXT_ONLY,
        )

        # Build message content
        content: list[dict] = []

        if has_chart:
            image_data = base64.standard_b64encode(Path(screenshot_path).read_bytes()).decode("utf-8")
            ext = Path(screenshot_path).suffix.lower()
            media_type = "image/webp" if ext == ".webp" else "image/png"
            content.append({
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": media_type,
                    "data": image_data,
                },
            })

        content.append({"type": "text", "text": prompt})

        analysis_type = "combined" if has_chart else "text_only"
        result = await asyncio.to_thread(self._call_claude, content, idea_id, analysis_type)
        result["analysis_type"] = analysis_type
        return result

    def _call_claude(self, content: list[dict], idea_id: int | None, analysis_type: str) -> dict[str, Any]:
        import time

        def _create():
            return self.client.messages.create(
                model=self.model,
                max_tokens=16000,
                thinking={
                    "type": "enabled",
                    "budget_tokens": 10000,
                },
                messages=[{"role": "user", "content": content}],
            )

        # Retry with backoff
        last_err = None
        for attempt in range(4):
            try:
                message = _create()
                break
            except Exception as e:
                last_err = e
                err_str = str(e)
                if any(code in err_str for code in ("429", "500", "502", "503", "overloaded", "rate_limit")):
                    delay = min(3 * (2 ** attempt), 30)
                    logger.warning(f"  Claude retry (idea {idea_id}, attempt {attempt+1}): {err_str[:80]}, waiting {delay}s")
                    time.sleep(delay)
                else:
                    raise
        else:
            raise last_err

        # Log cost
        _log_cost(idea_id, self.model, message.usage, analysis_type)

        # With thinking enabled, find the text block (skip thinking blocks)
        response_text = ""
        for block in message.content:
            if block.type == "text":
                response_text = block.text
                break

        result = self._parse_response(response_text)
        result["raw_response"] = response_text
        return result

    def _parse_response(self, text: str) -> dict[str, Any]:
        try:
            start = text.index("{")
            end = text.rindex("}") + 1
            parsed = json.loads(text[start:end])
            return {
                "sentiment": parsed.get("sentiment", "neutral"),
                "sentiment_score": float(parsed.get("sentiment_score", 0.0)),
                "confidence": float(parsed.get("confidence", 0.5)),
                "signals": {
                    "key_levels": parsed.get("key_levels", {}),
                    "trend": parsed.get("trend", {}),
                    "conditions": parsed.get("conditions", []),
                    "patterns": parsed.get("patterns", []),
                    "author_conviction": parsed.get("signals", {}).get("author_conviction", ""),
                    "reasoning_quality": parsed.get("signals", {}).get("reasoning_quality", ""),
                    "community_agreement": parsed.get("signals", {}).get("community_agreement", ""),
                    "key_points": parsed.get("signals", {}).get("key_points", []),
                },
                "summary": parsed.get("summary", ""),
            }
        except (ValueError, json.JSONDecodeError) as e:
            logger.warning(f"Failed to parse analysis response: {e}")
            return {
                "sentiment": "neutral",
                "sentiment_score": 0.0,
                "confidence": 0.3,
                "signals": {},
                "summary": text[:500],
            }
