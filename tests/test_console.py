"""Public command protocol and real shell adapters."""

import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest
from loxodrome.console import COMMANDS

LOX = Path(sys.executable).with_name("lox")


@pytest.fixture(autouse=True)
def clean(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", f"{LOX.parent}:{os.environ['PATH']}")


def invoke(args: str, code: int = 0, /, **env: str) -> subprocess.CompletedProcess[str]:
    result = subprocess.run([LOX, *shlex.split(args)], capture_output=True, text=True, env={**os.environ, **env})
    assert result.returncode == code, (args, result.stdout, result.stderr)
    assert "Traceback" not in result.stderr and "\x1b" not in result.stdout
    return result


def test_first_steps() -> None:
    assert invoke("").stdout == invoke("help").stdout
    assert "lox init" in invoke("").stdout
    assert invoke("--help").stdout.startswith("usage: lox [-h]")
    assert invoke("judge --help").stdout.startswith("usage: lox judge")
    for name in COMMANDS:
        help_text = invoke("help " + name).stdout
        assert help_text.startswith("Output: raw JSON" if name in ("said", "layout") else "Output: text")
        assert help_text.count("\n  lox ") >= 2
        assert "Exit 0" in help_text and "Next  lox " in help_text
    assert "judge" in invoke("jduge", 2).stderr
    assert "--map" in invoke("judge --mapp bad", 2).stderr
    refused = invoke("report --token secret", 2)
    assert "secret" not in refused.stdout + refused.stderr


def test_named_starter() -> None:
    assert "cd 'grain-bins sample' && lox check ." in invoke("init 'grain-bins sample'").stdout
    os.chdir("grain-bins sample")
    invoke("check .")
    assert "not empty" in invoke("init", 2).stderr
    os.chdir("rules")
    assert "ok    bin.fill" in invoke("check . bin.fill").stdout
