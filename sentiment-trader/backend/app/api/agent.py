"""WebSocket + REST endpoints for Agent SDK chat and session management."""

import asyncio
import json
import logging
import queue
import sys
import threading
from datetime import datetime, timezone
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
from pydantic import BaseModel

from claude_agent_sdk import (
    query,
    ClaudeAgentOptions,
    AssistantMessage,
    ResultMessage,
    SystemMessage,
    TextBlock,
    ThinkingBlock,
    ToolUseBlock,
    ToolResultBlock,
    list_sessions,
    get_session_messages,
    rename_session,
    tag_session,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/agent", tags=["agent"])


# ── Pydantic models ──────────────────────────────────────────────

class SessionSummary(BaseModel):
    session_id: str
    title: str
    last_modified: str
    created_at: str

class RenameRequest(BaseModel):
    title: str


def _ms_to_iso(ts) -> str:
    """Convert a millisecond timestamp (int/float) or string to ISO 8601."""
    if isinstance(ts, (int, float)) and ts > 0:
        return datetime.fromtimestamp(ts / 1000, tz=timezone.utc).isoformat()
    if isinstance(ts, str) and ts:
        return ts
    return ""


# ── REST endpoints ───────────────────────────────────────────────

@router.get("/sessions", response_model=list[SessionSummary])
async def list_agent_sessions(limit: int = Query(50, ge=1, le=200)):
    """List non-archived sessions."""
    raw = await asyncio.to_thread(list_sessions, limit=limit)
    results = []
    for s in raw:
        if getattr(s, "tag", None) == "archived":
            continue
        results.append(SessionSummary(
            session_id=s.session_id,
            title=s.custom_title or s.first_prompt or s.summary or "Untitled",
            last_modified=_ms_to_iso(s.last_modified),
            created_at=_ms_to_iso(s.created_at or s.last_modified),
        ))
    return results


@router.get("/sessions/{session_id}")
async def get_session(session_id: str, limit: int = Query(200, ge=1, le=1000), offset: int = Query(0, ge=0)):
    """Load messages for a session, transformed into frontend block format."""
    raw = await asyncio.to_thread(get_session_messages, session_id, limit=limit, offset=offset)
    messages = []
    for m in raw:
        transformed = _transform_session_message(m)
        if transformed:
            messages.append(transformed)
    return {"session_id": session_id, "messages": messages}


@router.put("/sessions/{session_id}")
async def rename_agent_session(session_id: str, body: RenameRequest):
    """Rename a session."""
    await asyncio.to_thread(rename_session, session_id, body.title)
    return {"ok": True}


@router.delete("/sessions/{session_id}")
async def archive_agent_session(session_id: str):
    """Archive a session (soft delete)."""
    await asyncio.to_thread(tag_session, session_id, "archived")
    return {"ok": True}


# ── Message transform ────────────────────────────────────────────

def _transform_session_message(m) -> dict | None:
    """Convert SDK SessionMessage → frontend ChatMessage format.

    The SDK's get_session_messages() already filters out isMeta, isSidechain,
    and non-user/assistant types. Each SessionMessage.message is the raw
    Anthropic API message dict:
      - user:      {"role": "user", "content": "text"}
      - assistant: {"role": "assistant", "content": [...blocks...]}
    """
    raw = m.message
    if not isinstance(raw, dict):
        return None

    if m.type == "user":
        content = raw.get("content", "")
        if not isinstance(content, str) or not content.strip():
            return None
        return {"type": "user", "text": content}

    if m.type == "assistant":
        blocks = []
        for block in raw.get("content", []):
            if not isinstance(block, dict):
                continue
            btype = block.get("type", "")
            if btype == "text":
                blocks.append({"type": "text", "text": block.get("text", "")})
            elif btype == "thinking":
                blocks.append({"type": "thinking", "thinking": block.get("thinking", "")})
            elif btype == "tool_use":
                input_str = json.dumps(block.get("input", ""))
                if len(input_str) > 500:
                    input_str = input_str[:500] + "..."
                blocks.append({
                    "type": "tool_use",
                    "id": block.get("id", ""),
                    "name": block.get("name", ""),
                    "input": input_str,
                })
            elif btype == "tool_result":
                content_str = str(block.get("content", ""))
                if len(content_str) > 300:
                    content_str = content_str[:300] + "..."
                blocks.append({
                    "type": "tool_result",
                    "tool_use_id": block.get("tool_use_id", ""),
                    "content": content_str,
                    "is_error": block.get("is_error", False),
                })

        if blocks:
            return {"type": "assistant", "blocks": blocks}

    return None


# ── WebSocket streaming (existing) ──────────────────────────────

def _serialize_message(msg) -> dict | None:
    """Convert an Agent SDK message to a JSON-serializable dict for the frontend."""
    if isinstance(msg, AssistantMessage):
        blocks = []
        for block in (msg.content or []):
            if isinstance(block, TextBlock):
                blocks.append({"type": "text", "text": block.text})
            elif isinstance(block, ThinkingBlock):
                blocks.append({"type": "thinking", "thinking": block.thinking})
            elif isinstance(block, ToolUseBlock):
                # Truncate large inputs for display
                input_str = json.dumps(block.input) if block.input else ""
                if len(input_str) > 500:
                    input_str = input_str[:500] + "..."
                blocks.append({
                    "type": "tool_use",
                    "id": block.id,
                    "name": block.name,
                    "input": input_str,
                })
            elif isinstance(block, ToolResultBlock):
                content_str = str(block.content) if block.content else ""
                if len(content_str) > 300:
                    content_str = content_str[:300] + "..."
                blocks.append({
                    "type": "tool_result",
                    "tool_use_id": block.tool_use_id,
                    "content": content_str,
                    "is_error": block.is_error,
                })
        if blocks:
            return {"type": "assistant", "blocks": blocks}

    elif isinstance(msg, ResultMessage):
        return {
            "type": "result",
            "result": msg.result or "",
            "duration_ms": msg.duration_ms,
            "total_cost_usd": msg.total_cost_usd,
            "num_turns": msg.num_turns,
            "session_id": msg.session_id,
        }

    elif isinstance(msg, SystemMessage):
        if msg.subtype == "init":
            return {"type": "system", "subtype": "init", "session_id": msg.data.get("session_id", "")}

    return None


def _run_query_in_thread(prompt: str, opts: ClaudeAgentOptions, msg_queue: queue.Queue):
    """Run SDK query in a dedicated thread with its own ProactorEventLoop.

    On Windows, uvicorn's --reload uses SelectorEventLoop which can't spawn
    subprocesses. The SDK needs subprocess support, so we run the query in a
    thread with a ProactorEventLoop.
    """
    if sys.platform == "win32":
        loop = asyncio.ProactorEventLoop()
    else:
        loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    async def _gather():
        try:
            async for msg in query(prompt=prompt, options=opts):
                msg_queue.put(("msg", msg))
        except Exception as e:
            msg_queue.put(("error", e))
        finally:
            msg_queue.put(("done", None))

    try:
        loop.run_until_complete(_gather())
    except Exception as e:
        msg_queue.put(("error", e))
        msg_queue.put(("done", None))
    finally:
        loop.close()


@router.websocket("/chat")
async def agent_chat(ws: WebSocket):
    await ws.accept()

    try:
        while True:
            raw = await ws.receive_text()
            data = json.loads(raw)
            user_prompt = data.get("message", "")
            model = data.get("model", "claude-haiku-4-5-20251001")
            incoming_session_id = data.get("session_id")

            if not user_prompt:
                continue

            opts = ClaudeAgentOptions(
                model=model,
                allowed_tools=["Read", "Glob", "Grep", "Bash", "WebSearch", "WebFetch"],
                permission_mode="bypassPermissions",
                max_turns=30,
                setting_sources=["project"],
            )

            # Resume session only if frontend explicitly sends a session_id.
            # No session_id means "start a new session".
            if incoming_session_id:
                opts.resume = incoming_session_id

            msg_queue: queue.Queue = queue.Queue()
            thread = threading.Thread(
                target=_run_query_in_thread,
                args=(user_prompt, opts, msg_queue),
                daemon=True,
            )
            thread.start()

            try:
                while True:
                    # Poll queue from async context
                    try:
                        kind, payload = await asyncio.to_thread(msg_queue.get, timeout=120)
                    except Exception:
                        break

                    if kind == "done":
                        break

                    if kind == "error":
                        raise payload

                    serialized = _serialize_message(payload)
                    if serialized:
                        await ws.send_text(json.dumps(serialized))

            except Exception as e:
                logger.error(f"Agent error: {e}", exc_info=True)
                await ws.send_text(json.dumps({
                    "type": "error",
                    "message": str(e)[:500],
                }))

    except WebSocketDisconnect:
        logger.info("Agent WebSocket disconnected")
    except Exception as e:
        logger.error(f"Agent WebSocket error: {e}", exc_info=True)

