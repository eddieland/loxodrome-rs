"""The host running pytest can itself be a coding agent."""

import os
import signal
import subprocess
import sys
from collections.abc import Generator
from contextlib import chdir
from pathlib import Path

import loxodrome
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


INSTALLED = tuple(f"{path}{os.sep}" for path in (sys.prefix, sys.base_prefix, Path(loxodrome.__file__).parent))


def _forget_projects() -> Generator[None]:
    """Forget the kinds and rules loaded since. Another test may use their names in a temporary folder of its own."""
    path, modules = sys.path.copy(), sys.modules.copy()
    yield
    sys.path[:] = path
    new = {name: module for name, module in sys.modules.items() if modules.get(name) is not module}
    # A package without a file finds its folders through its parent, so look at all before any goes.
    places = {
        name: getattr(one, "__file__", None) or "".join(getattr(one, "__path__", [])) for name, one in new.items()
    }
    for name, place in places.items():
        if place and not place.startswith(INSTALLED):
            del sys.modules[name]


# Fixtures of a whole test file load projects too. Those stay until its last test.
forget_projects_of_a_file = pytest.fixture(scope="module", autouse=True)(_forget_projects)
forget_projects_of_a_test = pytest.fixture(autouse=True)(_forget_projects)


@pytest.fixture(autouse=True)
def default_output(monkeypatch: pytest.MonkeyPatch) -> None:
    """Start subprocess tests from the documented default unless they opt in."""
    for key in ("LOX_OUTPUT", "OPENCODE", "GEMINI_CLI", "CLAUDECODE", "CODEX_THREAD_ID", "COLUMNS"):
        monkeypatch.delenv(key, raising=False)
