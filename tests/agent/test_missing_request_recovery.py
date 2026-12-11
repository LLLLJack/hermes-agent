from types import SimpleNamespace
from unittest.mock import MagicMock
from agent.missing_request_recovery import is_missing_request_reply, recover_missing_request_reply
from agent.error_classifier import FailoverReason

REQ = "请修改前面那篇文章，先给材料分类，再分析规律。"
REPLY = "当前这段对话的上下文已经过长，后半段内容被截断（目前只能看到前面的三个旧版本处），因此我没能看到您刚才发来的最新消息。为避免继续受上下文长度限制影响，建议您发送 /new 开启一个新对话，再把您刚才的需求发给我。"

def make_agent(provider="antigravity-cli", pending=True):
    return SimpleNamespace(provider=provider, _has_pending_fallback=MagicMock(return_value=pending),
                           _try_activate_fallback=MagicMock(return_value=True),
                           _emit_diagnostic_status=MagicMock())

def test_real_h4_shape_and_one_handoff():
    assert is_missing_request_reply(REPLY, REQ)
    agent=make_agent()
    messages=[{"role":"user","content":REQ}]
    assert recover_missing_request_reply(agent, REPLY, REQ, messages)
    assert not recover_missing_request_reply(agent, REPLY, REQ, messages)
    assert messages==[{"role":"user","content":REQ}]
    agent._try_activate_fallback.assert_called_once_with(reason=FailoverReason.incomplete_response)

def test_missing_request_or_other_provider_or_no_route():
    for agent, messages in [
        (make_agent(), [{"role":"assistant","content":REQ}]),
        (make_agent("openai-codex"), [{"role":"user","content":REQ}]),
        (make_agent(pending=False), [{"role":"user","content":REQ}]),
    ]:
        assert not recover_missing_request_reply(agent, REPLY, REQ, messages)
        agent._try_activate_fallback.assert_not_called()

def test_normal_and_user_diagnostic_replies_are_not_retried():
    assert not is_missing_request_reply("上下文有点长，但我已经看到最新问题。下面分类分析。", REQ)
    assert not is_missing_request_reply(REPLY, "上下文过长，没看到最新消息，为什么要 /new？")
    assert not is_missing_request_reply(REPLY+"正文"*400, REQ)

def test_english_shape():
    assert is_missing_request_reply("The conversation context is too long and was truncated. I cannot see your latest message. Please start a new chat.", "Please revise the article.")
