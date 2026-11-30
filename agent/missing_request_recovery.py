"""Recover a narrow class of AGY clean-stop replies that mistakenly deny a present user request."""
from __future__ import annotations

import logging
import re

logger = logging.getLogger("agent.conversation_loop")

_CONTEXT = re.compile(r"上下文.{0,35}(?:过长|太长|截断|长度限制)|(?:context|conversation|history).{0,70}(?:too long|truncat|context limit|context window)", re.I | re.S)
_MISSING = re.compile(r"(?:没能|未能|无法|不能|没有|看不到).{0,25}(?:看到|收到|读取|访问)?(?:您|你)?(?:刚才|最新|当前|最后).{0,16}(?:消息|请求|需求|问题)|(?:cannot|can't|could not|couldn't|unable to|did not|don't).{0,45}(?:see|receive|access|read).{0,55}(?:latest|last|current|most recent).{0,20}(?:message|request|question)", re.I | re.S)
_NEW = re.compile(r"/new\b|(?:开启|开一个|新建|开始|另开).{0,15}(?:新对话|新会话|新聊天)|(?:start|open|create).{0,24}(?:new chat|new conversation|new session)", re.I | re.S)


def is_missing_request_reply(text, request):
    """Only brief first-person context-loss reports, not quoted errors or substantive answers."""
    if not isinstance(text, str) or not isinstance(request, str):
        return False
    text = text.strip()
    if not text or len(text) > 650 or not request.strip():
        return False
    if _CONTEXT.search(request) and (_MISSING.search(request) or _NEW.search(request)):
        return False
    return bool(_CONTEXT.search(text[:220]) and _MISSING.search(text) and _NEW.search(text))


def recover_missing_request_reply(agent, text, request, api_messages):
    """One handoff when the current user text demonstrably reached the outgoing transcript.

    No edits to user history or replay of tool side effects. Ordinary context overflow and
    policy failures still use their existing recovery path.
    """
    if (getattr(agent, "provider", "") not in {"antigravity-cli", "muse-agy-jam", "muse-agy-jd2"}
            or getattr(agent, "_missing_request_fallback_attempted", False)
            or getattr(agent, "_interrupt_requested", False)
            or not is_missing_request_reply(text, request)):
        return False
    if not any(isinstance(m, dict) and m.get("role") == "user"
               and isinstance(m.get("content"), str) and request.strip() in m["content"]
               for m in (api_messages or [])):
        return False
    agent._missing_request_fallback_attempted = True
    if not agent._has_pending_fallback():
        return False
    from agent.error_classifier import FailoverReason
    if not agent._try_activate_fallback(reason=FailoverReason.incomplete_response):
        return False
    logger.warning("AGY claimed current request missing although present in outbound history; continuing on fallback (session=%s)", getattr(agent, "session_id", None))
    agent._emit_diagnostic_status("⚠️ The model could not use the current conversation context; switching model to continue the same request.")
    return True
