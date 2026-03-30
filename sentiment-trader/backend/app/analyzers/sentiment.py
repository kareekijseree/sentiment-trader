import logging
import math
import re
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)

# Half-lives per timeframe bucket (in hours)
HALF_LIVES = {
    "short": 12,
    "medium": 72,
    "long": 336,
}

# Timeframe string → bucket
TIMEFRAME_MAP = {
    "1m": "short", "5m": "short", "15m": "short", "30m": "short",
    "1h": "short", "2h": "short", "4h": "short",
    "1d": "medium", "2d": "medium", "3d": "medium", "daily": "medium",
    "1w": "long", "2w": "long", "weekly": "long",
    "1m": "long", "monthly": "long", "3m": "long",
}


def classify_timeframe(timeframe_str: str | None) -> str:
    """Normalize a timeframe string to 'short', 'medium', or 'long'."""
    if not timeframe_str:
        return "medium"

    tf = timeframe_str.strip().lower()

    # Direct match
    if tf in TIMEFRAME_MAP:
        return TIMEFRAME_MAP[tf]

    # Pattern match: "4 hours", "1 day", "weekly", etc.
    tf_clean = tf.replace(" ", "").replace("-", "")
    for key, bucket in TIMEFRAME_MAP.items():
        if key in tf_clean:
            return bucket

    # Try to extract number + unit
    match = re.match(r"(\d+)\s*(m|min|h|hr|hour|d|day|w|week|mo|month)", tf, re.IGNORECASE)
    if match:
        num, unit = int(match.group(1)), match.group(2).lower()
        if unit in ("m", "min"):
            return "short"
        elif unit in ("h", "hr", "hour"):
            return "short" if num <= 4 else "medium"
        elif unit in ("d", "day"):
            return "medium" if num <= 3 else "long"
        else:
            return "long"

    return "medium"


def _recency_weight(idea_timestamp: datetime | None, timeframe_bucket: str = "medium") -> float:
    """Exponential decay with timeframe-appropriate half-life."""
    if not idea_timestamp:
        return 0.5

    if idea_timestamp.tzinfo is None:
        idea_timestamp = idea_timestamp.replace(tzinfo=timezone.utc)

    age_hours = (datetime.now(timezone.utc) - idea_timestamp).total_seconds() / 3600
    half_life = HALF_LIVES.get(timeframe_bucket, 72)
    return math.exp(-age_hours / half_life)


def aggregate_sentiment(analyses: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate analysis results with weighting by recency and confidence."""
    if not analyses:
        return {
            "overall_sentiment": "neutral",
            "overall_score": 0.0,
            "average_confidence": 0.0,
            "bullish_count": 0,
            "bearish_count": 0,
            "neutral_count": 0,
            "total_analyses": 0,
            "chart_avg_score": 0.0,
            "text_avg_score": 0.0,
        }

    chart_scores = []
    text_scores = []
    sentiment_counts = {"bullish": 0, "bearish": 0, "neutral": 0}

    weighted_scores = []
    weighted_confidences = []
    total_weight = 0.0

    for a in analyses:
        sentiment = a.get("sentiment", "neutral")
        sentiment_counts[sentiment] = sentiment_counts.get(sentiment, 0) + 1

        score = a.get("sentiment_score", 0.0)
        confidence = a.get("confidence", 0.5)
        recency = _recency_weight(a.get("idea_timestamp"))

        # Combined weight: confidence * recency
        weight = confidence * recency
        total_weight += weight

        weighted_scores.append(score * weight)
        weighted_confidences.append(confidence * weight)

        if a.get("analysis_type") == "chart_vision":
            chart_scores.append(score)
        else:
            text_scores.append(score)

    chart_avg = sum(chart_scores) / len(chart_scores) if chart_scores else 0.0
    text_avg = sum(text_scores) / len(text_scores) if text_scores else 0.0

    # Weighted average
    overall_score = sum(weighted_scores) / total_weight if total_weight > 0 else 0.0
    avg_confidence = sum(weighted_confidences) / total_weight if total_weight > 0 else 0.0

    if overall_score > 0.15:
        overall_sentiment = "bullish"
    elif overall_score < -0.15:
        overall_sentiment = "bearish"
    else:
        overall_sentiment = "neutral"

    return {
        "overall_sentiment": overall_sentiment,
        "overall_score": round(overall_score, 4),
        "average_confidence": round(avg_confidence, 4),
        "bullish_count": sentiment_counts["bullish"],
        "bearish_count": sentiment_counts["bearish"],
        "neutral_count": sentiment_counts["neutral"],
        "total_analyses": len(analyses),
        "chart_avg_score": round(chart_avg, 4),
        "text_avg_score": round(text_avg, 4),
    }
