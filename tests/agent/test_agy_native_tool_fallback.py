"""AGY native-tool policy denial: fail closed, move to another model/provider."""
import pytest
from agent.error_classifier import FailoverReason, classify_api_error


class AntigravityToolProtocolError(Exception):
    status_code = 400


class OtherProviderError(Exception):
    status_code = 400


NATIVE_DENIAL = ("Antigravity CLI invalid tool call arguments: "
                 "official agy attempted a disallowed native tool")


@pytest.mark.parametrize("model", ["gemini-4-argon-low", "gemini-3.8-flash-high"])
def test_official_agy_native_tool_denial_fails_over(model):
    verdict = classify_api_error(AntigravityToolProtocolError(NATIVE_DENIAL),
                                 provider="antigravity-cli", model=model)
    assert verdict.reason is FailoverReason.format_error
    assert verdict.status_code == 400
    assert verdict.retryable is False
    assert verdict.should_fallback is True


@pytest.mark.parametrize("provider,error", [
    ("vertex", AntigravityToolProtocolError(NATIVE_DENIAL)),
    ("antigravity-cli", OtherProviderError(NATIVE_DENIAL)),
    ("antigravity-cli", AntigravityToolProtocolError(
        "Antigravity CLI invalid tool call arguments: malformed Hermes tool schema")),
    ("openai-codex", OtherProviderError("invalid tool call arguments")),
])
def test_other_malformed_tool_args_still_abort_without_fallback(provider,error):
    verdict=classify_api_error(error,provider=provider,model="any")
    assert verdict.reason is FailoverReason.format_error
    assert verdict.retryable is False
    assert verdict.should_fallback is False
