from __future__ import annotations

from pathlib import Path

from catalyst.agent_tools import CatalystAgentTools
from catalyst.session_store import SessionStore
from catalyst.settings import load_settings


REPO_ROOT = Path(__file__).resolve().parents[3]


def _agent() -> CatalystAgentTools:
    # Provider selection is independent of the materials store; use a sentinel
    # to keep this routing contract fast and isolated from dataset dependencies.
    return CatalystAgentTools(REPO_ROOT, object(), load_settings(REPO_ROOT))


def _response(label: str) -> dict:
    return {
        "session_id": "test",
        "assistant_message": {"id": "msg", "text": label, "citations": [], "actions": [], "ui_actions": [], "confidence": "partial"},
        "actions": [],
        "ui_actions": [],
        "candidate_results": None,
        "updated_context": {},
    }


def test_auto_prefers_codex_before_antigravity(monkeypatch) -> None:
    monkeypatch.setenv("CATALYST_AGENT_CORE", "auto")
    monkeypatch.setattr("catalyst.agent_tools_chat.codex_core_available", lambda _controller: True)
    monkeypatch.setattr("catalyst.agent_tools_chat.antigravity_core_available", lambda: True)
    monkeypatch.setattr("catalyst.agent_tools_chat.run_codex_agent_loop", lambda *_args, **_kwargs: _response("codex"))
    monkeypatch.setattr("catalyst.agent_tools_chat.run_antigravity_agent_loop", lambda *_args, **_kwargs: _response("antigravity"))
    session = SessionStore(REPO_ROOT).create_session(title="Codex routing test")
    result = _agent().local_chat(session_id=session["session_id"], message="hello", current_workspace={})
    assert result["assistant_message"]["text"] == "codex"


def test_auto_falls_back_to_antigravity_when_codex_fails(monkeypatch) -> None:
    monkeypatch.setenv("CATALYST_AGENT_CORE", "auto")
    monkeypatch.setattr("catalyst.agent_tools_chat.codex_core_available", lambda _controller: True)
    monkeypatch.setattr("catalyst.agent_tools_chat.antigravity_core_available", lambda: True)
    monkeypatch.setattr("catalyst.agent_tools_chat.run_codex_agent_loop", lambda *_args, **_kwargs: None)
    monkeypatch.setattr("catalyst.agent_tools_chat.run_antigravity_agent_loop", lambda *_args, **_kwargs: _response("antigravity"))
    session = SessionStore(REPO_ROOT).create_session(title="Fallback routing test")
    result = _agent().local_chat(session_id=session["session_id"], message="hello", current_workspace={})
    assert result["assistant_message"]["text"] == "antigravity"


def test_antigravity_mode_never_attempts_codex(monkeypatch) -> None:
    monkeypatch.setenv("CATALYST_AGENT_CORE", "antigravity")
    monkeypatch.setattr("catalyst.agent_tools_chat.codex_core_available", lambda _controller: (_ for _ in ()).throw(AssertionError("Codex called")))
    monkeypatch.setattr("catalyst.agent_tools_chat.antigravity_core_available", lambda: True)
    monkeypatch.setattr("catalyst.agent_tools_chat.run_antigravity_agent_loop", lambda *_args, **_kwargs: _response("antigravity"))
    session = SessionStore(REPO_ROOT).create_session(title="Antigravity routing test")
    result = _agent().local_chat(session_id=session["session_id"], message="hello", current_workspace={})
    assert result["assistant_message"]["text"] == "antigravity"
