"""The host running pytest can itself be a coding agent."""

import pytest


@pytest.fixture(autouse=True)
def default_output(monkeypatch: pytest.MonkeyPatch) -> None:
    """Start subprocess tests from the documented default unless they opt in."""
    for key in ("LOX_OUTPUT", "OPENCODE", "GEMINI_CLI", "CLAUDECODE", "CODEX_THREAD_ID"):
        monkeypatch.delenv(key, raising=False)
