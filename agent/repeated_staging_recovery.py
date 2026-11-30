"""Bounded recovery for AGY repeating whole-corpus scratch extraction.

This is a narrow progress heuristic, not a command sandbox or a tool block.
Normal edit/test cycles, different source globs, and other providers are excluded.
"""
from __future__ import annotations

import json
import logging
import re

logger = logging.getLogger("agent.conversation_loop")
_SOURCE = re.compile(r"""(?m)^\s*([A-Za-z_]\w*)\s*=\s*(['"])(/[^\n'"]+/knowledge-projects/[^\n'"]+)\2\s*$""")
_SCRIPT = re.compile(r"""^\s*python3?\s+-\s*<<\s*['"]?\w+['"]?\s*\n""")
_GLOB = re.compile(r"""glob\.glob\(\s*os\.path\.join\(\s*([A-Za-z_]\w*)\s*,\s*(['"])([^\n'"]+)\2\s*\)""")
_STAGE = re.compile(r"""['"](/[^\n'"]+/cache/scratch/[^\n'"]+)['"]""")
_READ = re.compile(r"\bopen\s*\([^\n]*\)\.read\s*\(")


def _fingerprint(command):
    if not isinstance(command, str) or not 500 <= len(command) <= 20000:
        return None
    if not _SCRIPT.match(command) or not _STAGE.search(command) or not _READ.search(command):
        return None
    source = _SOURCE.search(command)
    glob = _GLOB.search(command)
    if not source or not glob or source[1] != glob[1]:
        return None
    # Only repeated broad corpus selection, not individual files/partitions.
    if "*" not in glob[3] or "/" in glob[3]:
        return None
    return source[3], glob[3]


def repeated_staging_count(messages):
    """Count consecutive successful whole-corpus staging rounds, capped at six.

    Match each tool result with its own preceding assistant call by id.
    Any different action, user input, or failure ends the run.
    """
    count = 0
    first = None
    i = len(messages) - 1
    while i >= 1 and count < 6:
        result, msg = messages[i], messages[i - 1]
        if not isinstance(result, dict) or not isinstance(msg, dict):
            break
        if result.get("role") != "tool" or msg.get("role") != "assistant":
            break
        calls = msg.get("tool_calls") or []
        if len(calls) != 1 or not isinstance(calls[0], dict):
            break
        call = calls[0]
        fn = call.get("function") or {}
        if fn.get("name") != "terminal" or not call.get("id") or call["id"] != result.get("tool_call_id"):
            break
        try:
            args = fn.get("arguments")
            args = json.loads(args) if isinstance(args, str) else args
            payload = json.loads(str(result.get("content") or "").split("\n\n[Tool loop", 1)[0])
        except (ValueError, TypeError):
            break
        if not isinstance(args, dict) or not isinstance(payload, dict):
            break
        if payload.get("exit_code") != 0 or payload.get("error"):
            break
        signature = _fingerprint(args.get("command"))
        if signature is None or (first is not None and signature != first):
            break
        first = signature
        count += 1
        i -= 2
    return count


def recover_repeated_staging(agent, messages):
    if (getattr(agent, "provider", "") != "antigravity-cli"
            or getattr(agent, "_repeated_staging_fallback_attempted", False)
            or getattr(agent, "_interrupt_requested", False)
            or repeated_staging_count(messages) < 6):
        return False
    agent._repeated_staging_fallback_attempted = True
    if not agent._has_pending_fallback():
        return False
    from agent.error_classifier import FailoverReason
    if not agent._try_activate_fallback(reason=FailoverReason.tool_loop_stalled):
        return False
    logger.warning("Repeated whole-corpus scratch staging detected; continuing on fallback (session=%s)", getattr(agent, "session_id", None))
    agent._emit_diagnostic_status("⚠️ Repeated preparation of the same source corpus detected; switching model to continue using existing results.")
    return True
