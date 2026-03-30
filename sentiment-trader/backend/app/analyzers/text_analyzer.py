import json
import logging
from typing import Any

import anthropic

from app.analyzers.base import BaseAnalyzer
from app.config import get_settings

logger = logging.getLogger(__name__)

TEXT_ANALYSIS_PROMPT = """You are a crypto trading analyst. Analyze the following TradingView idea and extract detailed trading intelligence.

**Title:** {title}
**Author's Label:** {label}
**Description:** {description}
**Comments:** {comments}
**Likes:** {likes} | **Comments Count:** {comments_count}

Extract the following from the idea:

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


class TextAnalyzer(BaseAnalyzer):
    """Analyze idea text and comments using Claude."""

    def __init__(self):
        settings = get_settings()
        self.client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        self.model = settings.claude_model

    async def analyze(self, data: dict[str, Any]) -> dict[str, Any]:
        title = data.get("title", "")
        description = data.get("description", "")
        if not title and not description:
            return self._empty_result()

        comments = data.get("comments_json", "No comments available")
        prompt = TEXT_ANALYSIS_PROMPT.format(
            title=title,
            label=data.get("label", "unknown"),
            description=description,
            comments=comments,
            likes=data.get("likes", 0),
            comments_count=data.get("comments_count", 0),
        )

        try:
            message = self.client.messages.create(
                model=self.model,
                max_tokens=2048,
                messages=[{"role": "user", "content": prompt}],
            )

            response_text = message.content[0].text
            result = self._parse_response(response_text)
            result["raw_response"] = response_text
            result["analysis_type"] = "text_sentiment"
            return result

        except Exception as e:
            logger.error(f"Text analysis failed: {e}")
            raise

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
            logger.warning(f"Failed to parse text analysis response: {e}")
            return {
                "sentiment": "neutral",
                "sentiment_score": 0.0,
                "confidence": 0.3,
                "signals": {},
                "summary": text[:500],
            }

    def _empty_result(self) -> dict[str, Any]:
        return {
            "analysis_type": "text_sentiment",
            "sentiment": "neutral",
            "sentiment_score": 0.0,
            "confidence": 0.0,
            "signals": {},
            "summary": "No text content available for analysis.",
            "raw_response": "",
        }
