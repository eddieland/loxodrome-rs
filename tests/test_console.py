"""Public command protocol and real shell adapters."""

import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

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


def machine(args: str, code: int = 0, /, **env: str) -> dict[str, Any]:
    data = dict(json.loads(invoke(args, code, **env).stdout))
    cli = data["cli"]
    assert cli["version"] and cli["next"].startswith("lox ")
    assert cli["exit"] == code and cli["ok"] == (code == 0)
    for problem in cli["problems"]:
        assert {"rule", "file", "line", "action", "message"} <= problem.keys()
    return data


def test_first_steps() -> None:
    assert invoke("").stdout == invoke("--help").stdout
    assert "lox init" in invoke("").stdout
    for name in COMMANDS:
        help_text = invoke(name + " --help").stdout
        assert help_text.startswith("Output: raw JSON" if name in ("said", "layout") else "Output: text")
        assert help_text.count("\n  lox ") >= 2
        assert "Exit 0" in help_text and "Next  lox " in help_text
    assert "judge" in invoke("jduge", 2).stderr
    assert "--map" in machine("judge --mapp bad --json", 2)["cli"]["problems"][0]["message"]
    refused = invoke("--json report --token secret", 2)
    assert "secret" not in refused.stdout + refused.stderr


def test_named_starter() -> None:
    reply = json.loads(invoke("init 'grain-bins sample' --json").stdout)
    assert reply["cli"]["next"] == "cd 'grain-bins sample' && lox check ."
    os.chdir("grain-bins sample")
    invoke("check .")


def test_results() -> None:
    calls = {
        "init": "",
        "check": ".",
        "said": ". bin.fill",
        "describe": ".",
        "layout": ".",
        "types": ".",
        "compile": ".",
        "find": ". Bin.level",
        "try": ".",
        "upgrade": ".",
        "schema-change": ". schema.toml",
        "judge": "--map map.json --keep run.lox",
        "replay": "run.lox",
        "report": "run.lox",
        "watch": "rules/bin_fill.py --map map.json --once",
        "profile": "rules/bin_fill.py --map map.json",
        "fuzz": ". --cases 2",
        "explain": "bin.fill/B run.lox",
        "completion": "fish",
    }
    assert calls.keys() == COMMANDS.keys()
    for name, options in calls.items():
        data = machine(f"--json {name} {options}", 4 if name in ("judge", "report") else 0)
        assert data["cli"]["command"] == name
        assert len(data) > 1
    assert machine("explain bin.fill/B run.lox --json")["version"] == 1
    assert invoke("init", 2).stderr
    os.chdir("rules")
    judged = machine("judge .. --map ../map.json --json", 4)
    assert judged["cli"]["status"] == "findings"
    assert judged["findings"][0]["key"] == "bin.fill/B"
    invoke(judged["cli"]["next"].removeprefix("lox "))
    assert machine("check . bin.fill --json")["rules"][0]["ok"]
    assert machine("try bin_fill.py --json")["rule"]["id"] == "bin.fill"


def test_judge_text() -> None:
    invoke("init")
    assert "bin.fill/B" in invoke("judge --text --map map.json", 4).stdout
    Path("map.json").write_text("{")
    for opt in ("", " --keep refused.lox"):
        bad = invoke("judge --map map.json --text" + opt, 3)
        assert "map.json" in bad.stderr and not bad.stdout
    assert machine("judge --map map.json --json", 3)["cli"]["problems"]


def test_format(monkeypatch: pytest.MonkeyPatch) -> None:
    assert invoke("", CI="1", TERM="dumb", OPENCODE="true", AGENT="1").stdout.startswith("Output: text (default)")
    assert "CODEX_THREAD_ID" in machine("--help", CODEX_THREAD_ID="test-thread")["output"]
    for key in ("OPENCODE", "GEMINI_CLI", "CLAUDECODE"):
        assert key in machine("--help", **{key: "1"})["output"]
        assert invoke("--help", LOX_OUTPUT="text", **{key: "1"}).stdout.startswith("Output: text")
    assert machine("--json", LOX_OUTPUT="text")["output"] == "Output: json (--json)"
    assert invoke("--text", LOX_OUTPUT="json").stdout.startswith("Output: text (--text)")
    assert "LOX_OUTPUT" in machine("--help", LOX_OUTPUT="json")["output"]
    from loxodrome.console import _format

    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setenv("OPENCODE", "1")
    assert _format([]) == ("text", "terminal")


def test_diagnostics() -> None:
    invoke("init")
    path = Path("rules/bin_fill.py")
    path.write_text('print("source noise")\n' + path.read_text().replace('fails("B", mm(801)', 'fails("B", mm(802)'))
    result = invoke("check . --json", 1)
    assert "source noise" in result.stderr and "source noise" not in result.stdout
    issue = json.loads(result.stdout)["cli"]["problems"][0]
    assert issue["file"] == str(path) and issue["rule"] == "bin.fill" and "802" in issue["message"]
    assert 'Example("Over"' in path.read_text().splitlines()[issue["line"] - 1]
    assert machine("find . --json", 2)["cli"]["problems"]
    path.write_text(path.read_text().partition("\n")[2])
    for name in ("find .", "layout .", "describe .", "said . bin.fill"):
        assert "may rewrite" not in invoke(name + " --json").stderr


def test_pages_and_empty_returns() -> None:
    invoke("init")
    path = Path("map.json")
    rows = json.loads(path.read_text())
    args = "judge . --map map.json"
    rows["bin"] = [dict(rows["bin"][1], id=str(i)) for i in range(500)]
    path.write_text(json.dumps(rows))
    page = machine(args, 4, OPENCODE="1")
    assert len(page["findings"]) == 10
    assert page["cli"]["page"]["totals"]["findings"] == 500
    more = machine(args + " --json " + page["cli"]["page"]["more"], 4)
    full = machine(args + " --json", 4, OPENCODE="1")
    assert len(full["findings"]) == 500 and full["findings"][10:20] == more["findings"]
    tried = machine("try rules/bin_fill.py --map map.json", OPENCODE="1")
    assert tried["map"]["findings"] == 500 and len(tried["map"]["fail"]) == 10
    rows["bin"] = []
    path.write_text(json.dumps(rows))
    assert "No measurements" in invoke(args).stdout
    assert machine(args + " --json")["unmeasured"] == ["bin.fill"]
    assert machine(args + " --keep empty.lox --json")["unmeasured"] == ["bin.fill"]
    assert machine("replay empty.lox --json")["same"]
    rows["bin"] = [dict(id="A", geometry=[0, 0], level=800, open_top=False)]
    path.write_text(json.dumps(rows))
    assert "No measurements" not in invoke(args).stdout
    rule = Path("rules/bin_fill.py")
    rule.write_text(
        rule.read_text().replace(
            "return Measured(bin.level)",
            "if bin.level == mm(799):\n        return Measured.nothing()\n    return Measured(bin.level)",
        )
    )
    rows["bin"][0]["level"] = 799
    path.write_text(json.dumps(rows))
    assert "No measurements" in invoke(args + " --jobs 2").stdout


@pytest.mark.parametrize("shell", ["bash", "zsh", "fish"])
def test_shell(shell: str) -> None:
    if not shutil.which(shell):
        pytest.skip(f"{shell} unavailable")
    invoke("init")
    invoke("judge --map map.json --keep run.lox", 4)
    Path("profiles").mkdir()
    Path("profiles/winter.toml").touch()
    Path("rules/trap.py").write_text('open("touched","w").close()\n@rule("unsafe.name")\ninvalid source')
    Path("run.json").write_text('{"findings":[{"key":"other.key/2"}]}')
    script = invoke("completion " + shell).stdout
    Path("complete.rc").write_text(script)
    Path("sitecustomize.py").write_text('open("started","w").close()')
    startup = dict(os.environ, PYTHONPATH=str(Path.cwd()))
    for args, expected in [
        ("ju", "judge"),
        ("judge --ma", "--map"),
        ("check . uns", "unsafe.name"),
        ("find . Bin.l", "Bin.level"),
        ("find . Bi", "Bin"),
        ("judge . --profile prof", "profiles/winter.toml"),
        ("explain --report run.lox bin.", "bin.fill/B"),
        ("explain --report run.json ot", "other.key/2"),
    ]:
        if shell == "fish":
            cmd = ["fish", "--no-config", "-c", f"source complete.rc; complete -C 'lox {args}'"]
        elif shell == "zsh":
            cmd = [
                "zsh",
                "-f",
                "-c",
                f"""autoload -Uz compinit; compinit -D; source complete.rc
words=(lox {args}); CURRENT=$#words; compadd() {{ print -l -- "$@" }}; _lox""",
            ]
        else:
            cmd = [
                "bash",
                "--norc",
                "-c",
                f"""source complete.rc; COMP_WORDS=(lox {args})
COMP_CWORD={len(args.split())}; _lox; printf '%s\\n' "${{COMPREPLY[@]}}" """,
            ]
        got = subprocess.check_output(cmd, env=startup, text=True)
        assert expected in got.splitlines(), (args, got)
    if shell == "fish":
        got = subprocess.check_output(
            ["fish", "--no-config", "-c", "source complete.rc; complete -C 'lox judge --map map.j'"], text=True
        )
        assert "map.json" in got.splitlines()
    assert not Path("touched").exists() and not Path("started").exists()


@pytest.mark.parametrize("shell", ["bash", "zsh"])
def test_file_tab(shell: str) -> None:
    """Press Tab with the real line editor, including native file fallback."""
    import pty
    import select
    import time

    if not shutil.which(shell):
        pytest.skip(f"{shell} unavailable")
    Path("complete.rc").write_text(invoke("completion " + shell).stdout)
    Path("map-unique.json").touch()
    parent, child = pty.openpty()
    flags = ["--norc", "--noprofile"] if shell == "bash" else ["-f"]
    with subprocess.Popen(
        [shell, *flags, "-i"],
        stdin=child,
        stdout=child,
        stderr=child,
        env=dict(os.environ, TERM="dumb", HOME=str(Path.cwd())),
    ) as proc:
        os.close(child)
        try:
            setup = "autoload -Uz compinit; compinit -D; bindkey -e; " if shell == "zsh" else ""
            os.write(parent, (setup + "source complete.rc; echo READY-$((3+4))\n").encode())

            def until(needle: bytes) -> None:
                buf = b""
                deadline = time.monotonic() + 15
                while needle not in buf:
                    assert select.select([parent], [], [], max(0, deadline - time.monotonic()))[0], buf
                    buf += os.read(parent, 4096)

            until(b"READY-7")
            # Ctrl-A inserts echo before the completed command.
            os.write(parent, b"lox judge --map map-uni\t\x01echo SEEN-7 \n")
            until(b"SEEN-7 lox judge --map map-unique.json")
        finally:
            os.close(parent)
            proc.terminate()
            try:
                proc.wait(1)
            except subprocess.TimeoutExpired:
                proc.kill()
