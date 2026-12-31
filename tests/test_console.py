"""Public command protocol and real shell adapters."""

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
from loxodrome.console import COMMANDS
from loxodrome.rules import core
from loxodrome.rules.command import _options, _parsers
from loxodrome.rules.errors import SchemaError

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


def test_terminal_welcome_and_suggestions(monkeypatch: pytest.MonkeyPatch) -> None:
    import pty

    monkeypatch.setenv("PYTHON_COLORS", "0")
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


def machine(args: str, code: int = 0, /, **env: str) -> dict[str, Any]:
    data = dict(json.loads(invoke(args, code, **env).stdout))
    cli = data["cli"]
    assert cli["version"] and cli["next"].startswith("lox ")
    assert cli["exit"] == code and cli["ok"] == (code == 0)
    for problem in cli["problems"]:
        assert {"rule", "file", "line", "action", "message"} <= problem.keys()
        if cli["command"] == "check":
            assert core.code_help(problem["code"]), problem
    if cli["command"] == "judge":
        for part in data, data.get("tried", {}):
            for field in "gaps", "stopped":
                for item in part.get(field, []):
                    assert core.code_help(item["code"]), item
    return data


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
        if name == "profile":
            assert {"again", "across", "repeat_limit", "repeats_lower_bound", "repeat_sites_limited"} <= data["rules"][
                0
            ].keys()
        if name == "said":
            assert not Path("rules/bin_fill.toml").exists()
            assert data["rule"]["severity"] == "warning"
    page = machine("--json find . Bin.level --limit 10")
    assert "uses" not in page["rules"][0] and page["rules"][0]["matches"][0]["name"] == "Bin.level"
    assert machine("--json find . Bin.level --full")["rules"][0]["uses"]
    names = machine("--json find . --measurements --limit 3")
    assert len(names["measurements"]) == 3 and names["cli"]["page"]["totals"]["measurements"] > 3
    assert machine("--json explain bin.fill/B run.lox")["version"] == 1
    assert invoke("init", 2).stderr
    os.chdir("rules")
    assert machine("--json check .", 2)["cli"]["problems"]
    assert machine("--json upgrade .", 2)["cli"]["problems"]


def test_find_schema_terms() -> None:
    guide = machine("--json help find")["help"]
    text = ("text:contains", "text:starts_with", "text:ends_with")
    for term in ("is_drawn", "near_drawn", "angle", "measure:turns", "required:link", *text):
        assert term in guide
    schema = Path("schema.toml")
    for folder, names in (("survey", {"is_drawn", "near_drawn"}), ("park", {"turns", "angle_between"})):
        schema.write_bytes((Path(__file__).parent / folder / schema).read_bytes())
        catalogue = machine("--json find . --measurements")
        assert names <= {word["name"] for word in catalogue["measurements"]}
    walk = next(k for k in machine("--json layout .")["kinds"] if k["class"] == "Walk")
    assert next(p for p in walk["properties"] if p["name"] == "kerb")["required"]


def _early(self: argparse.ArgumentParser, actions: Sequence[argparse.Action], pattern: str) -> list[int]:
    """What Python 3.12.3 does. An optional word is given up at the first option."""
    for end in range(len(actions), 0, -1):
        if match := re.match("".join(self._get_nargs_pattern(action) for action in actions[:end]), pattern):
            return [len(words) for words in match.groups()]
    return []


@pytest.mark.parametrize("early", [False, True])
@pytest.mark.parametrize("legacy", [False, True])
def test_words_after_an_option(monkeypatch: pytest.MonkeyPatch, early: bool, legacy: bool) -> None:
    if early:
        monkeypatch.setattr(argparse.ArgumentParser, "_match_arguments_partial", _early)

    def given(line: str) -> dict[str, Any]:
        name, *words = line.split()
        root, parsers = _parsers(name, legacy)
        if legacy:
            return vars(root.parse_args([name, *words]))
        _options(name, parsers[name])
        return vars(parsers[name].parse_args(words))

    folder = Path("park")
    for line in ("find park --words crosses itself", "find --words crosses park itself"):
        found = given(line)
        assert (found["folder"], found["words"], found["terms"]) == (folder, "crosses", ["itself"])
    found = given("find park --without Pit --json Swing.seats Pit.depth")
    assert found["terms"] == ["Swing.seats", "Pit.depth"] and found["without"] == ["Pit"]
    # These two take every word up to the next option.
    for option in ("any", "only"):
        found = given(f"find park --{option} a b --without c d e")
        assert (found[option], found["without"], found["terms"]) == (["a", "b"], ["c"], ["d", "e"])
    assert given("explain bin.fill/B --map map.json park")["use"] == folder
    assert given("explain bin.fill/B --map map.json")["use"] == Path(".")
    assert given("watch rules/bin_fill.py --once park")["use"] == folder
    assert given("judge --map map.json park")["use"] == folder
    if not legacy:
        assert given("check park --limit 3 bin.fill bin.deep")["rule"] == ["bin.fill", "bin.deep"]
    # Words that an option parts are still refused, as in current Python.
    refused = SystemExit if legacy else SchemaError
    for line in ("find park Swing --json Pit", "explain bin.fill/B park --json other", "judge park --json other"):
        with pytest.raises(refused):
            given(line)


def test_a_question_without_quotes() -> None:
    invoke("init")
    assert "for 'crosses itself'" in invoke("find . --words crosses itself").stdout
    invoke("--json find . --words crosses itself")
    invoke("--json check . --limit 3 rules/bin_fill.py")
    assert "Finding" in invoke("explain bin.fill/B --map map.json .").stdout


def test_help_and_errors() -> None:
    assert "lox init" in machine("--json help --help")["help"]
    for args in ("--json --help check", "--json check --he", "--json check --help"):
        answer = machine(args)
        assert answer["cli"]["command"] == "check" and "lox check ." in answer["help"]
    assert "one document per line" in machine("--json watch --help")["help"]
    invoke("init")
    Path("bad.json").write_text('{"builds":{},"cli":null}')
    assert machine("--json report . --map map.json --report bad.json", 2)["cli"]["problems"]


def test_interrupted_watch_and_unexpected_error() -> None:
    invoke("init")
    for event, code in (("signal.raise_signal(signal.SIGINT)", 130), ("raise AttributeError('broken')", 1)):
        script = f"""
import signal
from loxodrome import console
from loxodrome.rules import watch
def fail(self, current):
    {event}
watch._Watch.evaluate = fail
raise SystemExit(console.main())
"""
        args = shlex.split("--json watch rules/bin_fill.py --map map.json --once")
        child = subprocess.run([sys.executable, "-c", script, *args], capture_output=True, text=True)
        assert child.returncode == code and "Traceback" not in child.stderr
        cli = json.loads(child.stdout)["cli"]
        assert cli["exit"] == code and not cli["ok"] and cli["problems"]


def test_flag_paths_and_spill() -> None:
    invoke("init")
    Path("map.json").rename("--coverage")
    args = "judge . --map=--coverage"
    raw = json.loads(invoke(args + " --json", 4).stdout)
    assert raw["findings"][0]["key"] == "bin.fill/B"
    assert json.loads(invoke(args + " --json --make").stdout) == raw
    assert machine("--json " + args + " --make", 4)["cli"]["status"] == "findings"
    rows = json.loads(Path("--coverage").read_text())
    rows["bin"] = [dict(rows["bin"][1], id=str(i)) for i in range(3200)]
    Path("--coverage").write_text(json.dumps(rows))
    full = machine("--json " + args, 4)
    saved = invoke("--json " + args + " --spill .", 4)
    assert len(saved.stdout) > 1024 * 1024 and json.loads(saved.stdout) == full
    invoke(full["cli"]["next"].removeprefix("lox "))


def test_bad_spill_is_never_published() -> None:
    invoke("init")
    script = """
import os
from loxodrome import console
from loxodrome.rules import core
real = core.command
def broken(name, *args):
    status = real(name, *args)
    if name == 'judge':
        os.write(1, b' ' * (1 << 20) + b'garbage')
    return status
core.command = broken
raise SystemExit(console.main())
"""
    args = shlex.split("--json judge . --map map.json --spill .")
    child = subprocess.run([sys.executable, "-c", script, *args], capture_output=True)
    assert child.returncode == 2 and json.loads(child.stdout)["cli"]["problems"]


def test_judge_text() -> None:
    invoke("init")
    assert "bin.fill/B" in invoke("judge --text --map map.json", 4).stdout
    saved = invoke("judge --text --map map.json --keep 'saved run.lox'", 4)
    next_step = machine("--json judge --map map.json --keep 'saved run.lox'", 4)["cli"]["next"]
    assert next_step == "lox explain bin.fill/B 'saved run.lox'" and next_step in saved.stdout
    Path("map.json").write_text("{")
    invoke(next_step.removeprefix("lox "))
    for opt in ("", " --keep refused.lox"):
        bad = invoke("judge --map map.json --text" + opt, 3)
        assert "map.json" in bad.stderr and not bad.stdout
    assert machine("--json judge --map map.json", 3)["cli"]["problems"]


OLD_FORM = '''\
from loxodrome.rules import AtMost, Example, Length, Measured, When, draw, fails, mm, no_verdict, rule

from kinds import Bin


@rule(
    "bin.fill",
    version=1,
    severity="warning",
    limit=AtMost("max_level_mm", Length, value=800, why="Leave room to shut the lid."),
    exceptions=[When({"open_top": True}, limits={"max_level_mm": 700})],
)
def bin_fill(bin: Bin) -> Measured:
    """Is the bin too full?"""
    return Measured(bin.level)


'''


def test_diagnostics() -> None:
    invoke("init")
    path = Path("rules/bin_fill.py")
    original = path.read_text()
    path.write_text(original.replace('severity="warning"', 'severity="urgent"'))
    issue = machine("--json check .", 1)["cli"]["problems"][0]
    assert issue["rule"] == "bin.fill" and issue["file"] == str(path)
    assert "urgent" in path.read_text().splitlines()[issue["line"] - 1]
    assert "reported line" in issue["action"]
    # A plain check with a call at the top is refused before Python imports it.
    path.write_text('print("source noise")\n' + original)
    refused = invoke("check . --json", 1)
    assert "source noise" not in refused.stdout + refused.stderr
    assert json.loads(refused.stdout)["cli"]["problems"][0]["line"] == 1
    # A rule in the old form is imported, so what it prints must stay off stdout.
    examples = original[original.index("EXAMPLES = ") :].replace('fails("B", mm(801)', 'fails("B", mm(802)')
    path.write_text('print("source noise")\n' + OLD_FORM + examples)
    result = invoke("check . --json", 1)
    assert "source noise" in result.stderr and "source noise" not in result.stdout
    issue = json.loads(result.stdout)["cli"]["problems"][0]
    assert issue["file"] == str(path) and issue["rule"] == "bin.fill" and "802" in issue["message"]
    assert issue["code"] == "E009"
    assert f"{issue['message']} [E009]" in invoke("--text check .", 1).stdout
    assert 'Example("Over"' in path.read_text().splitlines()[issue["line"] - 1]
    assert machine("--json find .", 2)["cli"]["problems"]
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
    assert page["findings"] == machine("--json " + args + " --limit 10", 4)["findings"]
    assert len(page["findings"]) == 10
    assert page["cli"]["page"]["totals"]["findings"] == 500
    more = machine(args + " --json " + page["cli"]["page"]["more"], 4)
    full = machine("--json " + args, 4, OPENCODE="1")
    raw = json.loads(invoke(args + " --json", 4, OPENCODE="1").stdout)
    assert "cli" not in raw and raw["findings"] == full["findings"]
    assert len(full["findings"]) == 500 and full["findings"][10:20] == more["findings"]
    folder = machine("--json try . --map map.json --limit 10")
    page = folder["cli"]["page"]
    assert page["more"] == "--full"
    next_try = machine(page["failures"]["bin.fill.map.fail"].removeprefix("lox "))
    assert next_try["map"]["fail"][0] != folder["rules"][0]["map"]["fail"][0]
    tried = machine("--json try rules/bin_fill.py --map map.json --limit 10")
    assert tried["map"]["findings"] == 500 and len(tried["map"]["fail"]) == 10
    rows["bin"] = []
    path.write_text(json.dumps(rows))
    assert "No measurements" in invoke(args + " --text").stdout
    assert machine("--json " + args)["unmeasured"] == ["bin.fill"]
    assert machine("--json " + args + " --keep empty.lox")["unmeasured"] == ["bin.fill"]
    assert machine("replay empty.lox --json")["same"]
    rows["bin"] = [dict(id="A", geometry=[0, 0], level=800, open_top=False)]
    path.write_text(json.dumps(rows))
    assert "No measurements" not in invoke(args + " --text").stdout
    rule = Path("rules/bin_fill.py")
    rule.write_text(
        rule.read_text()
        .replace("import AtMost,", "import Skip, AtMost,")
        .replace(
            "    return check(", '    if bin.level == mm(799):\n        return Skip("just below")\n    return check('
        )
    )
    rows["bin"][0]["level"] = 799
    path.write_text(json.dumps(rows))
    assert "No measurements" in invoke(args + " --text --jobs 2").stdout


def test_local_json_stays_portable() -> None:
    invoke("init")
    for cmd in (
        "judge . --map map.json",
        "try .",
        "find . Bin.level",
        "explain bin.fill/B --map map.json",
        "schema-change . schema.toml",
    ):
        code = 4 if cmd.startswith("judge") else 0
        raw = json.loads(invoke(cmd + " --json", code).stdout)
        assert "cli" not in raw
        result = machine("--json " + cmd, code)
        assert result.pop("cli")["command"] == cmd.split()[0]
        assert raw == result
    assert not invoke("find nowhere --json", 2).stdout
    assert machine("--json find nowhere", 2)["cli"]["problems"]
    assert "cli" not in json.loads(invoke("said . bin.fill").stdout)
    assert "cli" not in json.loads(invoke("layout .").stdout)


def test_readers_choose_their_format() -> None:
    invoke("init")
    page = machine("find . Bin.level", OPENCODE="1")
    assert page["cli"]["page"]["omitted"] == ["rules[].uses"]
    assert "uses" not in page["rules"][0] and page["rules"][0]["matches"]
    assert machine("find . Bin.level --full", OPENCODE="1")["rules"][0]["uses"]
    assert machine("judge --make --map map.json", 4, OPENCODE="1")["cli"]["status"] == "findings"
    for env in (dict(OPENCODE="1"), dict(LOX_OUTPUT="text")):
        assert invoke("--text --help", **env).stdout.startswith("Output: text (--text)")
        assert "nothing is wrong" in invoke("try rules/bin_fill.py --text", **env).stdout
        assert machine("layout . --json", **env)["kinds"]


def test_markers_preserve_redirected_files() -> None:
    invoke("init")
    for args in (
        "types .",
        "layout .",
        "describe .",
        "said . bin.fill",
        "schema-change . schema.toml",
        "completion bash",
        "upgrade .",
        "judge . --record-passes --map map.json",
    ):
        status = 4 if args.startswith("judge") else 0
        original = invoke(args, status)
        marked = invoke(args, status, OPENCODE="1")
        assert (marked.stdout, marked.stderr) == (original.stdout, original.stderr)
        assert machine("--json " + args, status, OPENCODE="1")["cli"]["command"] == args.split()[0]
    assert machine("types .", LOX_OUTPUT="json", OPENCODE="1")["typescript"]


def test_format(monkeypatch: pytest.MonkeyPatch) -> None:
    assert invoke("help", CI="1", TERM="dumb", OPENCODE="true", AGENT="1").stdout.startswith("Output: text (default)")
    bare = invoke("", 2)
    for env in (dict(OPENCODE="1"), dict(LOX_OUTPUT="json"), dict(LOX_OUTPUT="text")):
        result = invoke("", 2, **env)
        assert not result.stdout and result.stderr == bare.stderr
    assert machine("help", OPENCODE="1")["cli"]["next"] == "lox init"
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
    assert _format([]) == ("legacy", "terminal")
    assert _format(["--json"]) == ("json", "--json")
    monkeypatch.setenv("LOX_OUTPUT", "json")
    assert _format([]) == ("json", "LOX_OUTPUT=json")
    assert machine("completion bash --json --text --json")["shell"] == "bash"


def test_code_help_works_outside_a_project() -> None:
    page = (Path(__file__).resolve().parents[1] / "docs/codes.md").read_text(encoding="utf-8")
    entry = "### E009" + page.split("### E009")[1].split("\n\n###")[0]
    assert invoke("--text help E009").stdout.strip() == entry
    assert json.loads(invoke("--json help E009").stdout)["help"] == entry
    assert "Unknown" in invoke("--text help E999", 2).stderr


def test_check_setup_codes() -> None:
    for args, code in [("check", "C001"), ("check shed", "C002")]:
        [problem] = machine("--json " + args, 2)["cli"]["problems"]
        assert problem["code"] == code
        assert invoke("--text " + args, 2).stderr.rstrip().endswith(f"[{code}]")
