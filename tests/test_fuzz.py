"""An outside author, park schemas, repeatability and the comparisons."""

import json
import os
import signal
import subprocess
import sys
from contextlib import suppress
from pathlib import Path
from time import monotonic, sleep
from typing import Any

import pytest
from loxodrome.rules import core
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.fuzz import compare
from loxodrome.rules.fuzz.example import Drawing
from loxodrome.rules.fuzz.maps import Layout
from loxodrome.rules.fuzz.worker import _module
from loxodrome.rules.load import schema_at

from tests.clock import clock_from

PARK = Path("tests/park")
LOX = Path(".venv/bin/lox").resolve()


def fuzz(rule: Path) -> core.Fuzzer:
    return core.Fuzzer(schema_at(rule.parent.parent).layout, [_module(rule)], [], {})


def test_distance_to_a_linked_drawing_needs_no_search_cover() -> None:
    rows = {
        "crs": "OGC:CRS84",
        "covers": {"shell": [[-30000, -30000], [30000, -30000], [30000, 10001], [-30000, 10001]]},
        "slide": [{"id": "S", "geometry": [[0, 0], [10000, 0]], "posts": ["P"], "age_group": "all"}],
        "post": [{"id": "P", "geometry": [5000, 10000], "age_group": "all"}],
        "net": [],
    }
    data = json.dumps(rows)
    distance = fuzz(PARK / "rules/post_near.py")
    search = fuzz(PARK / "rules/post_clear.py")
    for mode in ("whole", "pieces"):
        cut = [[], [5000]]
        direct = json.loads(distance.run(data, mode, "", cut))
        [finding] = direct["findings"]
        assert (finding["key"], finding["measured"]) == ("post.near/S/P", 1106)
        assert direct["gaps"] == []
        around = json.loads(search.run(data, mode, "", cut))
        assert around["findings"] == []
        assert [gap["reason"] for gap in around["gaps"]] == ["outside_coverage"]


def test_boundary_stream() -> None:
    generator = fuzz(PARK / "rules/net_tested.py")
    data = [generator.map(42, i, False) for i in range(45)]
    assert [generator.map(42, i, False) for i in reversed(range(45))] == data[::-1]
    assert any(generator.map(43, i, False) != case for i, case in enumerate(data))
    values = set()
    groups = set()
    touched = set()
    for raw in data:
        answer = json.loads(generator.run(raw, "whole", "", [[], []]))
        assert not answer["invalid"]
        touched.update(answer["exceptions"])
        rows = json.loads(raw)
        assert rows["net"] and not rows["property"] and not rows["pit"]
        for row in rows["net"]:
            values.add(row.get("tested_with"))
            groups.add(row.get("age_group", "absent"))
    assert {19, 20, 21, 49, 50, 51, 79, 80, 81, 199, 200, 201} <= values
    assert {"absent", None, "toddlers", "all"} <= groups
    assert touched == set(range(4))
    faulty = generator.map(42, 2, True)
    assert json.loads(generator.run(faulty, "whole", "", [[], []]))["invalid"]


def test_links_survey_and_dateline() -> None:
    generator = fuzz(PARK / "rules/post_near.py")
    cases = [json.loads(generator.map(1, i, False)) for i in range(40)]
    links = [row["posts"] for data in cases for t in ("slide", "net") for row in data[t] if "posts" in row]
    assert [] in links and any(len(set(ids)) != len(ids) for ids in links)
    assert all(
        {p for t in ("net", "slide") for row in data[t] for p in row.get("posts", [])}
        <= {x["id"] for x in data["post"]}
        for data in cases
    )
    assert any(
        abs(row["geometry"][0][0] - row["geometry"][1][0]) > 350_000_000_000 for data in cases for row in data["net"]
    )
    layout = Layout(json.loads(schema_at(PARK).layout), json.loads(generator.sections()))
    changed, undo = layout.rename(cases[0])
    assert all(k in undo for row in changed["net"] for k in row.get("posts", []))
    for source, name, optional in [
        (PARK / "rules/chute_run.py", "geometry", True),
        (Path("tests/survey/rules/chute_drop.py"), "descent", False),
    ]:
        gen = fuzz(source)
        rows = [row for i in range(20) for row in json.loads(gen.map(3, i, False))["chute"]]
        assert all(len(row[name]) >= 2 for row in rows)
        assert any(v[2] is None for row in rows for v in row[name]) == optional


def test_gap_scope_and_duplicate_keys() -> None:
    def report(findings: list[str], gaps: list[str]) -> dict[str, Any]:
        return {
            "findings": [{"key": key, "unit": "m", "measured": 1} for key in findings],
            "gaps": [{"key": key, "reason": "missing_height"} for key in gaps],
            "not_in_data": {},
        }

    a = report(["r/a/b@c", "r/a/b@c"], [])
    b = report(["r/a/b@c"], [])
    assert compare.flips(a, b) == compare.flips(b, a) == ["r/a/b@c"]
    assert not compare.flips(a, report([], ["r/a/b"]))
    assert compare.flips(a, report([], ["r/a/d"]))
    lengths = {"mm": 1000.0, "m": 1e6}
    assert compare.differences(a, b, lengths, 1e6, False)
    c = report(["r/a/b@c"], [])
    c["findings"][0].update(unit="mm", measured=1002)
    assert not compare.differences(b, c, lengths, 2, False)
    assert compare.differences(b, c, lengths, 1, False)
    c["findings"][0].update(unit="")
    assert compare.differences(b, c, lengths, 1e6, False)
    with pytest.raises(SchemaError):
        compare.allowed(["r/a/b@c"])


def test_fuzz_from_an_unrelated_directory(tmp_path: Path) -> None:
    (tmp_path / "schema.toml").write_text("""name = "town"
version = 1
crs = "OGC:CRS84"
[kind.Tree]
about = "A tree"
[kind.Tree.trunk]
holds = "point"
required = true
about = "Position"
[kind.Tree.apples]
holds = "whole number"
about = "Fruit"
""")
    folder = tmp_path / "rules"
    folder.mkdir()
    (folder / "__init__.py").touch()
    (folder / "fruit.toml").write_text('severity = "error"\nmax_apples = 4\nwhy = "Weight"\n')
    source = folder / "fruit.py"
    base = '''from kinds import Tree
from loxodrome.rules import AtMost, Example, Measured, draw, fails, no_verdict, rule

@rule("fruit", version=1, limit=AtMost("max_apples"))
def fruit(tree: Tree) -> Measured:
    """Count apples."""
    if tree.apples > 999999:
        return Measured.nothing()
    return Measured(tree.apples)

EXAMPLES = []
'''
    source.write_text(base)

    imported = tmp_path / "imported"
    env = dict(os.environ, TMPDIR=str(tmp_path), PYTHONPATH=clock_from(tmp_path, imported.name))

    def run(*args: str, status: int = 0, cases: int = 6) -> dict[str, Any]:
        result = subprocess.run(
            [LOX, "fuzz", *args, "--json", "--seed", "82", "--cases", str(cases)],
            text=True,
            capture_output=True,
            cwd=tmp_path,
            env=env,
        )
        assert result.returncode == status, result.stdout + result.stderr
        return dict(json.loads(result.stdout)["rules"][0])

    kinds = tmp_path / "kinds.py"
    kinds.write_text("a hand edit")
    # By the clock, importing the private copy takes an hour: longer than the entire search budget.
    (folder / "__init__.py").write_text(f"from pathlib import Path\nPath({str(imported)!r}).write_text('yes')\n")
    assert run(".", "--seconds", "60", cases=1)["cases"] == 1
    # No other run is about time. Without the file their clock stands still.
    imported.unlink()
    (folder / "__init__.py").write_text("")
    clean = run(".")
    assert kinds.read_text() == "a hand edit"
    assert not (tmp_path / "target").exists()
    assert not (folder / "__pycache__").exists()
    source.write_text("this is a syntax error")
    assert run(".", status=2)["error"]
    source.write_text(base)
    assert clean["cases"] == clean["checks"]["pieces"] == clean["checks"]["edit"] == 6
    assert clean["branches"]["missing"]
    assert any("fruit.py:" in s for s in clean["branches"]["missing"])
    original = tmp_path / "original.wasm"
    subprocess.run(
        [
            sys.executable,
            "-c",
            "from pathlib import Path; from loxodrome.rules.fuzz.builds import _module; "
            "Path('original.wasm').write_bytes(_module(Path('rules/fruit.py')))",
        ],
        cwd=tmp_path,
        check=True,
    )
    # An author can start fuzzing with only a passing example.
    source.write_text(
        base.replace("EXAMPLES = []", 'EXAMPLES = [Example("Few", [draw(Tree, "T", [(0, 0)], apples=3)])]')
    )
    draft = run("rules/fruit.py")
    assert draft["literals"]["untouched"] == 1
    assert draft["literals"]["numbers"][0]["count"] == 999999
    source.write_text(base.replace("Measured(tree.apples)", "Measured(tree.apples + 1)"))
    changed = run("rules/fruit.py", "--against", str(original), status=1)["failure"]
    assert len(changed["map"]["tree"]) == 1
    assert changed == run("rules/fruit.py", "--against", str(original), status=1)["failure"]
    assert changed["differences"] and changed["minimal"]
    allowed = tmp_path / "differences.json"
    allowed.write_text(json.dumps(changed["differences"]))
    same = run("rules/fruit.py", "--against", str(original), "--differences", str(allowed), cases=1)
    assert same["intended"] and "failure" not in same
    assert run("schema.toml", "--faulty")["checks"].keys() == {"calls", "repeat"}
    assert run("rules/fruit.py", "--skip", "other=edit", "--skip", "fruit=ids")["skipped"] == ["ids"]
    # Paste the actual emitted expression back into the author's file.
    source.write_text(base.replace("EXAMPLES = []", f"EXAMPLES = [{changed['example']}]"))
    run("rules/fruit.py")
    command = tmp_path / "find.py"
    command.write_text('import json, sys\njson.load(sys.stdin)\nprint("[]")\n')
    problem = run("rules/fruit.py", "--against", f"cmd:{sys.executable} find.py", status=1)["failure"]
    assert problem["check"] == "against"
    command.write_text("""import json, sys
rows = json.load(sys.stdin)["tree"]
print(json.dumps([{"key": "fruit/" + r["id"], "measured": r["apples"]} for r in rows if r.get("apples", 0) > 4]))
""")
    # The command forgot the guard. A directed case now reaches it.
    problem = run("rules/fruit.py", "--against", f"cmd:{sys.executable} find.py", status=1)["failure"]
    assert problem["map"]["tree"][0]["apples"] == 1_000_000
    command.write_text(command.read_text().replace('r.get("apples", 0) > 4', '4 < r.get("apples", 0) <= 999999'))
    assert run("rules/fruit.py", "--against", f"cmd:{sys.executable} find.py")["checks"]["against"] == 6
    command.write_text("print('bad output')\n")
    assert "JSON" in run("rules/fruit.py", "--against", f"cmd:{sys.executable} find.py", status=2)["error"]
    if os.name == "posix":
        for mode in ("cmd", "stream"):
            _interrupt_reference(tmp_path, command, mode)
    assert kinds.read_text() == "a hand edit"
    assert not (tmp_path / "target").exists()
    assert not list(tmp_path.glob("lox_fuzz_*"))


def _interrupt_reference(folder: Path, command: Path, mode: str) -> None:
    import fcntl

    command.write_text("""import fcntl, os, time
from pathlib import Path

with open("running", "w") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX)
    Path("reference.pid").write_text(str(os.getpid()))
    time.sleep(30)
    Path("reference.pid").write_text("not interrupted")
""")
    marker = folder / "reference.pid"
    marker.unlink(missing_ok=True)
    # The reference ends by itself long before these, so waiting for the command needs no limit here.
    limits = ["--seconds", "3600", "--reference-seconds", "3600"]
    with subprocess.Popen(
        [LOX, "fuzz", "rules/fruit.py", "--against", f"{mode}:{sys.executable} find.py", *limits],
        cwd=folder,
        env=dict(os.environ, TMPDIR=str(folder)),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    ) as process:
        reference = None
        try:
            while not marker.exists() or not marker.stat().st_size:
                assert process.poll() is None, "reference did not start"
                sleep(0.01)
            reference = int(marker.read_text())
            process.send_signal(signal.SIGINT)
            assert process.wait() in (-signal.SIGINT, 130)
            assert marker.read_text() == str(reference)
            if sys.platform == "linux":
                with pytest.raises(ProcessLookupError):
                    os.kill(reference, 0)
            with (folder / "running").open() as lock:
                deadline = monotonic() + 1
                while True:
                    try:
                        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except BlockingIOError:
                        if monotonic() >= deadline:
                            pytest.fail("reference survived Ctrl-C")
                        sleep(0.01)
        finally:
            if process.poll() is None:
                process.kill()
            if reference is not None:
                with suppress(ProcessLookupError):
                    os.kill(reference, signal.SIGKILL)


def test_absolute_rule_path_is_not_in_module(tmp_path: Path) -> None:
    source = PARK / "rules/pit_size.py"
    relative = _module(source)
    from loxodrome.rules.load import Use

    use = Use(PARK, source)
    said = tmp_path / "rule.said.json"
    said.write_text(use.rule(str(source)).said(use.schema))
    out = tmp_path / "rule.wasm"
    assert core.command("compile", ["--lines", str(source.resolve()), str(said), str(out)]) == 0
    assert out.read_bytes() == relative


def test_height_omission_and_real_example() -> None:
    from loxodrome.rules import Example, Length, draw, fails, no_verdict
    from loxodrome.rules.check import check
    from loxodrome.rules.load import Use

    from tests.park.kinds import Chute

    source = PARK / "rules/chute_run.py"
    engine = fuzz(source)
    layout = Layout(json.loads(schema_at(PARK).layout), json.loads(engine.sections()))
    # A guarded second limit should be breached at the end, at its own boundary + 1.
    for i in range(30):
        data = json.loads(engine.map(1, i, False))
        data["chute"] = data["chute"][:1]
        answer = json.loads(engine.run(json.dumps(data), "whole", "", [[], []]))
        if any(f["measured"] == 301 and f["limit"]["name"] == "max_end_mm" for f in answer["findings"]):
            break
    else:
        pytest.fail("never reached the far-end limit")
    assert any(name.endswith("[1].height") for _, name, _ in layout.omit(data, 0))
    code = Drawing(layout, ".py", data).example("survey", answer)
    # Only evaluate a drawing made here from the repository's own schema.
    names = {f.__name__: f for f in (Example, Length, draw, fails, no_verdict, Chute)}
    (sample,) = eval(code, {"__builtins__": {}}, names)
    use = Use(PARK)
    rule = use.rule("chute.run")
    rule.examples = [*rule.examples, sample]
    assert not check(use.schema, rule)


def test_command_length_tolerance_and_budget(tmp_path: Path) -> None:
    # A one-map comparison needs a length finding and no unvisited exceptions.
    source = PARK / "rules/post_pair.py"
    engine = fuzz(source)
    first = engine.map(1, 0, False)
    findings = json.loads(engine.run(first, "whole", "", [[], []]))["findings"]
    assert findings
    # A legacy command only returns keys and readings in the rule's unit.
    expected = [{"key": f["key"], "measured": f["measured"] + 1} for f in findings]
    program = tmp_path / "legacy.py"
    program.write_text(
        f"import json, sys\nassert json.load(sys.stdin) == {json.loads(first)!r}\nprint({json.dumps(expected)!r})"
    )
    args = [str(LOX), "fuzz", str(source), "--cases", "1", "--against", f'cmd:{sys.executable} "{program}"', "--json"]
    result = subprocess.run([*args, "--tolerance-mm", "1"], text=True, capture_output=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(result.stdout)["rules"][0]["checks"]["against"] == 1

    # In the worker, starting the command takes 3.5 seconds by the clock: more than it gets without an option.
    (tmp_path / "sitecustomize.py").write_text("""from itertools import cycle
from loxodrome.rules.fuzz import reference

begin = reference.monotonic()
reference.monotonic = cycle([begin, begin + 3.5]).__next__
""")
    slow = dict(os.environ, PYTHONPATH=str(tmp_path))
    short = subprocess.run([*args, "--tolerance-mm", "1"], text=True, capture_output=True, env=slow)
    assert short.returncode == 2
    assert "timed out" in json.loads(short.stdout)["rules"][0]["error"]
    longer = [*args, "--tolerance-mm", "1", "--reference-seconds", "60"]
    result = subprocess.run(longer, text=True, capture_output=True, env=slow)
    assert result.returncode == 0, result.stdout + result.stderr

    # By the real clock, a command that never answers ends at either limit.
    program.write_text("import signal\nsignal.pause()\n")
    stuck = subprocess.run([*args, "--reference-seconds", "0.3"], text=True, capture_output=True)
    assert stuck.returncode == 2
    assert "timed out" in json.loads(stuck.stdout)["rules"][0]["error"]
    stopped = subprocess.run([*args, "--seconds", "1", "--reference-seconds", "3600"], text=True, capture_output=True)
    assert stopped.returncode == 2
    reply = json.loads(stopped.stdout)["rules"][0]
    assert reply.get("error") or reply.get("incomplete")


@pytest.mark.parametrize("name", ["post_rope", "slide_offset"])
def test_park_rules_survive_renaming_and_repeated_links(name: str) -> None:
    result = subprocess.run(
        [LOX, "fuzz", PARK / f"rules/{name}.py", "--seed", "61", "--json"], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout + result.stderr
    [report] = json.loads(result.stdout)["rules"]
    assert report["cases"] == report["checks"]["ids"] == 64
