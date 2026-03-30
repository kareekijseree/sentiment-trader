import base64
import json
import logging
from pathlib import Path
from typing import Any

import anthropic

from app.analyzers.base import BaseAnalyzer
from app.config import get_settings

logger = logging.getLogger(__name__)

CHART_ANALYSIS_PROMPT = """You are a crypto trading analyst. Analyze this cryptocurrency trading chart image and extract detailed trading intelligence.

Identify:

1. **Key Price Levels**: Support zones and resistance zones visible on the chart. Approximate price values.

2. **Action Zones**: Where would a trader likely enter, set targets, or place stop-losses based on this chart?

3. **Trend**: What is the current trend? (uptrend, downtrend, sideways, reversal). On what timeframe does this appear to be?

4. **Conditions & Triggers**: What breakout levels, retests, or confirmations would a trader watch for?

5. **Patterns**: What chart patterns or formations are visible? (head & shoulders, wedges, flags, triangles, channels, double tops/bottoms, etc.)

6. **Indicators**: Any visible indicators (RSI, MACD, moving averages, Bollinger Bands, volume profile) and what they suggest.

Respond in this exact JSON format:
{
    "sentiment": "bullish|bearish|neutral",
    "sentiment_score": 0.0,
    "confidence": 0.0,
    "key_levels": {
        "support_zones": [],
        "resistance_zones": [],
        "entry_price": null,
        "take_profit_targets": [],
        "stop_loss": null
    },
    "trend": {
        "direction": "uptrend|downtrend|sideways|reversal",
        "timeframe": "",
        "strength": "strong|moderate|weak"
    },
    "conditions": [],
    "patterns": [],
    "indicators": [],
    "summary": ""
}

Rules:
- sentiment_score: -1.0 (extremely bearish) to 1.0 (extremely bullish)
- confidence: 0.0 to 1.0
- For price levels, use numbers only. Use null if not identifiable.
- For conditions, list each as a short actionable string
- Keep summary to 2-3 sentences"""


class ChartAnalyzer(BaseAnalyzer):
    """Analyze chart screenshots using Claude Vision."""

    def __init__(self):
        settings = get_settings()
        self.client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        self.model = settings.claude_model

    async def analyze(self, data: dict[str, Any]) -> dict[str, Any]:
        screenshot_path = data.get("screenshot_path")
        if not screenshot_path or not Path(screenshot_path).exists():
            return self._no_chart_result()

        try:
            image_data = base64.standard_b64encode(Path(screenshot_path).read_bytes()).decode("utf-8")
            media_type = "image/png"

            message = self.client.messages.create(
                model=self.model,
                max_tokens=2048,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": media_type,
                                    "data": image_data,
                                },
                            },
                            {"type": "text", "text": CHART_ANALYSIS_PROMPT},
                        ],
                    }
                ],
            )

            response_text = message.content[0].text
            result = self._parse_response(response_text)
            result["raw_response"] = response_text
            result["analysis_type"] = "chart_vision"
            return result

        except Exception as e:
            logger.error(f"Chart analysis failed: {e}")
            return self._no_chart_result()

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
                    "indicators": parsed.get("indicators", []),
                },
                "summary": parsed.get("summary", ""),
            }
        except (ValueError, json.JSONDecodeError) as e:
            logger.warning(f"Failed to parse chart analysis response: {e}")
            return {
                "sentiment": "neutral",
                "sentiment_score": 0.0,
                "confidence": 0.3,
                "signals": {},
                "summary": text[:500],
            }

    def _no_chart_result(self) -> dict[str, Any]:
        return {
            "analysis_type": "chart_vision",
            "sentiment": "neutral",
            "sentiment_score": 0.0,
            "confidence": 0.0,
            "signals": {},
            "summary": "No chart image available for analysis.",
            "raw_response": "",
        }
