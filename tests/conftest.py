"""The host running pytest can itself be a coding agent."""

import os
import signal
import subprocess
from contextlib import chdir
from pathlib import Path

import pytest
from loxodrome.rules.load import schema_at

# A script that starts pytest with & has Ctrl-C ignored, and each command of a test would inherit that.
signal.signal(signal.SIGINT, signal.default_int_handler)


@pytest.hookimpl(tryfirst=True)
def pytest_sessionstart(session: pytest.Session) -> None:
    """Prepare shared fixtures once, before collection imports any generated kinds."""
    # make test-flat builds hosts of its own and uses none of these fixtures.
    if hasattr(session.config, "workerinput") or session.config.args == ["tests/flat.py"]:
        return
    with chdir(session.config.rootpath):
        result = subprocess.run(["make", "-s", "--no-print-directory", "measures"])
        if result.returncode:
            raise pytest.UsageError("Cannot build test fixtures. Run make measures.")
        for folder in ("example/playground", "tests/park", "tests/survey"):
            schema_at(Path(folder))


@pytest.hookimpl(tryfirst=True)
def pytest_collection(session: pytest.Session) -> None:
    """Keep the launch directory until xdist has passed relative paths to workers."""
    os.chdir(session.config.rootpath)


@pytest.fixture(scope="session")
def page_engine(pytestconfig: pytest.Config) -> None:
    """Build the current engine of the page for the checks that run it in Node."""
    subprocess.run(["make", "-s", "--no-print-directory", "page/engine.wasm"], cwd=pytestconfig.rootpath, check=True)


@pytest.fixture(scope="session")
def rust_command(pytestconfig: pytest.Config) -> None:
    """Build the current lox-rs for the checks that compare it with the Python command."""
    subprocess.run(["make", "-s", "--no-print-directory", "cli-bin"], cwd=pytestconfig.rootpath, check=True)


@pytest.fixture(autouse=True)
def default_output(monkeypatch: pytest.MonkeyPatch) -> None:
    """Start subprocess tests from the documented default unless they opt in."""
    for key in ("LOX_OUTPUT", "OPENCODE", "GEMINI_CLI", "CLAUDECODE", "CODEX_THREAD_ID", "FORCE_COLOR", "COLUMNS"):
        monkeypatch.delenv(key, raising=False)
