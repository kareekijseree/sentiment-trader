import json
import logging
from typing import Any

from app.config import get_settings
from app.engine.signals import compute_market_signal

logger = logging.getLogger(__name__)


def generate_recommendation(
    chart_analyses: list[dict[str, Any]],
    text_analyses: list[dict[str, Any]],
    market_data: dict[str, Any],
) -> dict[str, Any]:
    """Generate a trade recommendation from all signals."""
    settings = get_settings()

    # Compute chart signal (average of chart analysis scores)
    chart_scores = [a.get("sentiment_score", 0.0) for a in chart_analyses]
    chart_signal = sum(chart_scores) / len(chart_scores) if chart_scores else 0.0

    # Compute text signal
    text_scores = [a.get("sentiment_score", 0.0) for a in text_analyses]
    text_signal = sum(text_scores) / len(text_scores) if text_scores else 0.0

    # Compute market signal
    market_signal = compute_market_signal(market_data)

    # Weighted composite score
    composite = (
        chart_signal * settings.chart_analysis_weight
        + text_signal * settings.text_sentiment_weight
        + market_signal * settings.market_data_weight
    )

    # Average confidence
    all_confidences = [
        a.get("confidence", 0.0) for a in chart_analyses + text_analyses
    ]
    avg_confidence = (
        sum(all_confidences) / len(all_confidences) if all_confidences else 0.0
    )

    # Decision
    if composite > settings.long_threshold and avg_confidence >= settings.min_confidence:
        action = "LONG"
    elif composite < settings.short_threshold and avg_confidence >= settings.min_confidence:
        action = "SHORT"
    else:
        action = "HOLD"

    # Build reasoning
    reasoning_parts = []
    if chart_analyses:
        reasoning_parts.append(f"Chart analysis ({len(chart_analyses)} charts): signal={chart_signal:.2f}")
    if text_analyses:
        reasoning_parts.append(f"Text sentiment ({len(text_analyses)} ideas): signal={text_signal:.2f}")
    reasoning_parts.append(f"Market momentum: signal={market_signal:.2f}")
    reasoning_parts.append(f"Composite score: {composite:.3f} (threshold: ±{settings.long_threshold})")
    reasoning_parts.append(f"Average confidence: {avg_confidence:.2f} (min: {settings.min_confidence})")

    return {
        "symbol": market_data.get("symbol", "BTCUSD"),
        "action": action,
        "confidence": round(avg_confidence, 4),
        "composite_score": round(composite, 4),
        "chart_signal": round(chart_signal, 4),
        "text_signal": round(text_signal, 4),
        "market_signal": round(market_signal, 4),
        "reasoning": " | ".join(reasoning_parts),
        "market_price": market_data.get("price", 0.0),
        "ideas_analyzed": len(chart_analyses) + len(text_analyses),
    }
