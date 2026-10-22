"""A late messaging completion cannot tear a newer Agent Web model/provider pair."""
import json
from types import SimpleNamespace

from gateway.run_turn_prepare import GatewayTurnPrepareMixin
from hermes_state import SessionDB
from tui_gateway.server import _stored_session_runtime_overrides


def test_late_gateway_completion_preserves_explicit_web_runtime(tmp_path):
    db = SessionDB(db_path=tmp_path / "state.db")
    db.create_session("selected", source="api_server", model="google/gemini-3.8-flash")
    db.update_session_meta("selected", json.dumps({
        "model": "google/gemini-3.8-flash", "provider": "vertex",
        "base_url": "https://aiplatform.googleapis.com/v1beta1/projects/p/locations/global/endpoints/openapi",
        "api_mode": "chat_completions",
    }), "google/gemini-3.8-flash")
    runner = object.__new__(GatewayTurnPrepareMixin)
    runner._session_db = SimpleNamespace(_db=db)
    stale = SimpleNamespace(model="gpt-6.1-sol", provider="openai-codex",
                            base_url="https://chatgpt.com/backend-api/codex", api_mode="codex_responses")
    runner._sync_session_model_from_agent("selected", stale)
    row = db.get_session("selected")
    assert row["model"] == "google/gemini-3.8-flash"
    assert json.loads(row["model_config"])["gateway_runtime"]["provider"] == "openai-codex"
    restored = _stored_session_runtime_overrides(row)["model_override"]
    assert (restored["model"], restored["provider"], restored["api_mode"]) == (
        "google/gemini-3.8-flash", "vertex", "chat_completions")
    db.close()
