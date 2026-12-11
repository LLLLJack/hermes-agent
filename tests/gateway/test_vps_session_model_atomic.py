"""A late messaging completion cannot tear a newer Agent Web model/provider pair."""
from types import SimpleNamespace

from gateway.run_turn_prepare import GatewayTurnPrepareMixin
from persistence.conversation.sessions import NewSession
from persistence_assembly import open_persistence, profile_scope
from tui_gateway.server import _stored_session_runtime_overrides


def test_late_gateway_completion_preserves_explicit_web_runtime(tmp_path):
    db = open_persistence(profile_scope(home=tmp_path))
    db.sessions.create(NewSession("selected", source="api_server", model="google/gemini-3.8-flash", model_config={
        "model": "google/gemini-3.8-flash", "provider": "vertex",
        "base_url": "https://aiplatform.googleapis.com/v1beta1/projects/p/locations/global/endpoints/openapi",
        "api_mode": "chat_completions",
    }))
    runner = object.__new__(GatewayTurnPrepareMixin)
    runner.persistence = db
    stale = SimpleNamespace(model="gpt-6.1-sol", provider="openai-codex",
                            base_url="https://chatgpt.com/backend-api/codex", api_mode="codex_responses")
    runner._sync_session_model_from_agent("selected", stale)
    row = db.sessions.get("selected")
    assert row.model == "google/gemini-3.8-flash"
    assert row.model_config["gateway_runtime"]["provider"] == "openai-codex"
    restored = _stored_session_runtime_overrides({"model": row.model, "model_config": row.model_config})["model_override"]
    assert (restored["model"], restored["provider"], restored["api_mode"]) == (
        "google/gemini-3.8-flash", "vertex", "chat_completions")
    db.close()
