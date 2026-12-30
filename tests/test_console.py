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
    bare = invoke("", 2)
    assert bare.stdout == "" and bare.stderr.startswith("usage: lox [-h]")
    assert bare.stderr.endswith("lox: error: the following arguments are required: command\n")
    assert "lox init" in invoke("help").stdout
    assert "@rule" in invoke("help said").stdout
    profile = invoke("help profile").stdout
    assert "again" in profile and "across" in profile
    assert "lox init" in invoke("--help").stdout
    assert invoke("judge --help").stdout.startswith("usage: lox judge")
    for name in COMMANDS:
        help_text = invoke("help " + name).stdout
        assert help_text.startswith("Output: raw JSON" if name in ("said", "layout") else "Output: text")
        assert help_text.count("\n  lox ") >= 2
        assert "Exit 0" in help_text and "Next  lox " in help_text
    assert "invalid choice" in invoke("jduge", 2).stderr
    assert "unrecognized arguments: --mapp" in invoke("judge --mapp bad", 2).stderr
    assert invoke("check", 2).stderr.startswith("usage: lox check [-h] use [rule ...]")
    refused = invoke("report --token secret", 2)
    assert "secret" not in refused.stdout + refused.stderr


def test_terminal_welcome_and_suggestions() -> None:
    import pty

    master, slave = pty.openpty()
    try:
        subprocess.run([LOX], stdout=slave, check=True)
        assert b"lox init" in os.read(master, 4096)
        subprocess.run([LOX, "--he"], stdout=slave, check=True)
        assert b"usage: lox" in os.read(master, 4096)
        missing = subprocess.run([LOX, "judge", ".", "--map", "--help"], stdout=slave, stderr=subprocess.PIPE)
        assert missing.returncode == 2 and b"argument --map: expected one argument" in missing.stderr
        for args, target in [(["jduge"], "judge"), (["judge", "--mapp", "file"], "--map")]:
            result = subprocess.run([LOX, *args], stdout=slave, stderr=subprocess.PIPE, text=True)
            assert result.returncode == 2 and f"Did you mean {target}?" in result.stderr
    finally:
        os.close(master)
        os.close(slave)


def test_explicit_folders() -> None:
    assert "grain_bins" in invoke("init grain-bins", 2).stderr
    assert not Path("grain-bins").exists()
    assert "cd 'grain bins' && lox check ." in invoke("init 'grain bins'").stdout
    os.chdir("grain bins")
    invoke("check .")
    assert "not empty" in invoke("init", 2).stderr
    os.chdir("rules")
    assert "has no schema.toml" in invoke("check .", 2).stderr
    assert "containing rules/" in invoke("upgrade .", 2).stderr
    os.chdir("../..")
    Path("grain bins").rename("grain-bins")
    os.chdir("grain-bins")
    assert "Rename grain-bins" in invoke("check .", 2).stderr


def test_schema_examples() -> None:
    invoke("init")
    for command in ("describe", "types", "layout"):
        guide = invoke(f"help {command}").stdout
        for example in [line.strip() for line in guide.splitlines() if line.startswith("  lox ")]:
            subprocess.run(example, shell=True, check=True, capture_output=True)
