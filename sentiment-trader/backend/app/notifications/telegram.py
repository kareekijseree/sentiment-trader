import logging
from typing import Any

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org/bot{token}/sendMessage"

ACTION_EMOJI = {
    "LONG": "🟢",
    "SHORT": "🔴",
    "HOLD": "🟡",
}

TF_LABELS = {
    "short": "Short-term (< 4H)",
    "medium": "Medium-term (1D–3D)",
    "long": "Long-term (1W+)",
}


def _format_recommendation(result: dict[str, Any], timeframe: str, current_price: float, symbol: str = "BTCUSD") -> str:
    """Format a recommendation as a Telegram message."""
    action = result.get("action", "HOLD")
    emoji = ACTION_EMOJI.get(action, "⚪")
    tf_label = TF_LABELS.get(timeframe, timeframe)
    score = result.get("score", 0)
    confidence = result.get("confidence", 0)
    reasoning = result.get("reasoning", "")

    lines = [
        f"{emoji} *{symbol} {action} Signal — {tf_label}*",
        "",
        f"Score: `{score:+.2f}` | Confidence: `{confidence:.0%}`",
        f"Price: `${current_price:,.2f}`",
    ]

    # Trade setup
    setup = result.get("trade_setup") or {}
    if setup and (setup.get("entry_zone") or setup.get("stop_loss")):
        lines.append("")
        lines.append("📊 *Trade Setup*")
        if setup.get("entry_zone"):
            lines.append(f"Entry: `${setup['entry_zone']}`")
        if setup.get("stop_loss"):
            lines.append(f"Stop Loss: `${setup['stop_loss']}`")
        if setup.get("take_profit"):
            targets = " → ".join(f"${t}" for t in setup["take_profit"])
            lines.append(f"Targets: `{targets}`")
        if setup.get("risk_reward"):
            lines.append(f"R:R: `{setup['risk_reward']}`")

    # Confirmations
    confirmations = setup.get("confirmations", [])
    if confirmations:
        lines.append("")
        lines.append("⚡ *Confirmations*")
        for c in confirmations[:4]:
            lines.append(f"  ▸ {c}")

    # Invalidation
    if setup.get("invalidation"):
        lines.append(f"❌ Invalidation: {setup['invalidation']}")

    # Supporting / Risk factors
    supporting = result.get("supporting_factors", [])
    risks = result.get("risk_factors", [])
    if supporting:
        lines.append("")
        lines.append("✅ *Supporting*")
        for f in supporting[:3]:
            lines.append(f"  + {f}")
    if risks:
        lines.append("")
        lines.append("⚠️ *Risks*")
        for f in risks[:3]:
            lines.append(f"  ! {f}")

    # Reasoning
    if reasoning:
        lines.append("")
        lines.append(f"💬 {reasoning}")

    # Reflection
    reflection = result.get("reflection", "")
    if reflection:
        lines.append("")
        lines.append(f"🧠 _{reflection}_")

    return "\n".join(lines)


async def send_recommendation_notification(
    result: dict[str, Any],
    timeframe: str,
    current_price: float,
    symbol: str = "BTCUSD",
) -> bool:
    """Send a recommendation notification to Telegram."""
    settings = get_settings()

    if not settings.telegram_enabled or not settings.telegram_bot_token or not settings.telegram_chat_id:
        return False

    message = _format_recommendation(result, timeframe, current_price, symbol)

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                TELEGRAM_API.format(token=settings.telegram_bot_token),
                json={
                    "chat_id": settings.telegram_chat_id,
                    "text": message,
                    "parse_mode": "Markdown",
                    "disable_web_page_preview": True,
                },
            )

            if resp.status_code == 200:
                logger.info(f"Telegram notification sent: {timeframe} {result.get('action')}")
                return True
            else:
                logger.error(f"Telegram API error: {resp.status_code} {resp.text}")
                return False

    except Exception as e:
        logger.error(f"Telegram notification failed: {e}")
        return False
