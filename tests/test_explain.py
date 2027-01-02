"""One fresh judgement, including the edges that do not appear in a report."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import pytest
from loxodrome.rules import core
from loxodrome.rules.brand import FAVICON, TITLE_MARK_SVG
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.explain import explain
from loxodrome.rules.explain.page import page
from loxodrome.rules.explain.text import lines
from loxodrome.rules.fuzz.builds import Builds
from loxodrome.rules.load import Use

PARK = Path("tests/park")
RESULTS = PARK / "results.json"
MORE = PARK / "say-more.json"
RIDES = PARK / "rides.json"
LOX = Path(sys.executable).with_name("lox")
CROSSING = "chute.crossings/C@B#0:20000:0"


def write(tmp_path: Path, **tables: Any) -> Path:
    path = tmp_path / "rows.json"
    path.write_text(json.dumps(dict(crs="OGC:CRS84", **tables)))
    return path


def one(key: str, rows: Path, status: str, profile: Path | None = None) -> dict[str, Any]:
    result = explain(key, PARK, rows, profile)
    assert result["status"] == status, result
    [answer] = result["occurrences"]
    assert isinstance(answer, dict)
    assert answer["status"] == status
    assert ('class="plan"' in page(result)) == any(t["points"] for t in answer["things"])
    assert key in next(lines(result))
    return answer


def test_an_unsigned_permit_has_no_default_map_pin() -> None:
    answer = one("permit.signed/P", PARK / "permits.json", "finding")
    assert answer["at"] is None and answer["no_place"] is True and not answer["explicit"]
    assert answer["readings"][0]["measured"] == 1


def test_stopped_call_is_replayed_on_its_own_row(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rules = tmp_path / "faults/rules"
    rules.mkdir(parents=True)
    shutil.copyfile(PARK / "schema.toml", rules.parent / "schema.toml")
    (rules / "load.toml").write_text('severity = "warning"\nmax_posts = 1\nwhy = "One post"\n')
    (rules / "load.py").write_text(
        '''from loxodrome.rules import AtMost, Example, Measured, draw, fails, rule
from faults.kinds import Post
from faults.helpers import count

@rule("post.load", version=1, limit=AtMost("max_posts"))
def load(post: Post) -> Measured:
    """Count the posts."""
    if post.age_group == "all":
        return Measured(count(1))
    return Measured(count(0))

EXAMPLES = [Example("One post", [draw(Post, "A", [(0, 0)], age_group="all")], fails("A", 2, at=(0, 0)))]
'''
    )
    (rules.parent / "helpers.py").write_text(
        """def count(n: int) -> int:
    return outer(n)

def outer(n: int) -> int:
    return inner(n)

def inner(n: int) -> int:
    return [2, 2][2 - n]
"""
    )
    monkeypatch.chdir(tmp_path)
    good = dict(id="A", geometry=[100, 200], age_group="all")
    bad = dict(id="B", geometry=[0, 0], age_group="toddlers")
    rows = write(tmp_path, post=[good, bad])
    result = explain("post.load/A", Path("faults"), rows)
    assert result["status"] == "stopped" and "occurrences" not in result, result
    assert "it stopped at B" in result["why"]
    stop = result["stop"]
    assert stop["rows"] == [dict(id="B", kind="post", row=2, values=dict(geometry=[0, 0], age_group="toddlers"))]
    assert [(f["name"], f["file"], f["line"]) for f in stop["stack"]] == [
        ("load", "faults/rules/load.py", 10),
        ("count", "faults/helpers.py", 2),
        ("outer", "faults/helpers.py", 5),
        ("inner", "faults/helpers.py", 8),
    ]
    for text in (page(result), "\n".join(lines(result))):
        assert "post B" in text and "toddlers" in text
        assert text.index("load ·") < text.index("outer ·") < text.index("inner ·")
    builds = Builds(tmp_path)
    file = Path("faults/rules/load.py")
    builds.module(file, explain=True)
    plain = builds.plain(file, 1)
    module = tmp_path / "load.wasm"
    module.write_bytes(plain)
    stripped = explain("post.load/B", Path("faults"), rows, rule=module)["stop"]
    assert stripped["stack"] == [] and "Rerun from source" in stripped["help"]
    saved = tmp_path / "report.json"
    saved.write_text(json.dumps({"builds": {"post.load": {"module": core.digest(plain)}}}))
    helper = rules.parent / "helpers.py"
    helper.write_text(helper.read_text().replace("2 - n", "n + 1"))
    changed = explain("post.load/A", Path("faults"), rows, report=saved)
    assert "module" in changed["warning"]
    other = changed["stop"]
    assert other["stack"][0]["line"] == 9
    assert other["stack"][1:] == stop["stack"][1:]
    helper.write_text(helper.read_text().replace("[2, 2][n + 1]", "round(2 / n)"))
    result = explain("post.load/B", Path("faults"), rows)
    [gap] = result["occurrences"]
    assert gap["gap"]["reason"] == "arithmetic"
    assert gap["code"]["stack"] == stop["stack"]
    assert explain("post.load/A", Path("faults"), rows)["status"] == "finding"


def test_report_builds_and_old_report(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lox = Path(".venv/bin/lox").absolute()
    folder = Path("example/playground")
    shutil.copytree(folder, tmp_path / folder)
    shutil.copytree("example/data", tmp_path / "example/data")
    monkeypatch.chdir(tmp_path)
    source = folder / "rules/swing_room.py"
    rows = Path("example/data/playground.json")
    key = "swing.room/by-the-gate"
    run = subprocess.run([lox, "judge", folder, "--map", rows, "--json"], capture_output=True, text=True)
    assert run.returncode == 4, run.stderr
    report = json.loads(run.stdout)
    module = Path("target/try") / folder / "swing_room.wasm"
    build = {"version": 1, "module": core.digest(module.read_bytes()), "source": core.digest(source.read_bytes())}
    assert report["builds"] == {"swing.room": build}
    assert all("module" not in f and "source" not in f for f in report["findings"])
    saved = tmp_path / "report.json"
    saved.write_text(run.stdout)
    for rule in (source, module):
        result = explain(key, folder, rows, rule=rule, report=saved)
        assert "warning" not in result and result["build"]["module"] == build["module"]
    for field in build:
        changed = dict(build, **{field: 2 if field == "version" else "0" * 16})
        saved.write_text(json.dumps(dict(report, builds={"swing.room": changed})))
        result = explain(key, folder, rows, report=saved)
        assert result["status"] == "finding" and field in result["warning"]
        assert "different build" in page(result) and "different build" in "\n".join(lines(result))
    del report["builds"]
    saved.write_text(json.dumps(report))
    old = subprocess.check_output([lox, "explain", key, folder, "--map", rows, "--report", saved, "--json"], text=True)
    assert json.loads(old)["status"] == "finding" and "no recorded build" in old and "different build" not in old


LIDS = """from loxodrome.rules import AtMost, Example, Length, Measured, draw, fails, mm, rule
from kinds import Bin

NAME = "bin.fill"

@rule("bin.fill", version=1, severity="error", limit=AtMost("max_mm", Length, value=LIMIT, why="Shut the lid."))
def lid(bin: Bin) -> Measured:
    \"\"\"Is the bin too full?\"\"\"
    return Measured(bin.level)

EXAMPLES = [Example("Over", [draw(Bin, "X", [(0, 0)], level=mm(950))], fails("X", mm(950), at=(0, 0)))]
"""


@pytest.fixture
def bins(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The starter without its rule. Bin B reads 801 mm, so 800 finds it and 900 does not."""
    monkeypatch.chdir(tmp_path)
    subprocess.run([LOX, "init"], check=True, capture_output=True)
    Path("rules/bin_fill.py").unlink()
    for limit in (800, 900):
        Path(f"rules/m{limit}.py").write_text(LIDS.replace("LIMIT", str(limit)))
        lox(0, "compile", f"rules/m{limit}.py")
        Path(f"rules/m{limit}.py").unlink()
    return tmp_path / "target/try"


def lox(code: int, *args: str) -> str:
    done = subprocess.run([LOX, *args], capture_output=True, text=True)
    assert done.returncode == code, (args, done.stdout, done.stderr)
    return done.stdout + done.stderr


BIN = ("explain", "bin.fill/B", ".", "--map", "map.json", "--text")


@pytest.mark.parametrize("second", ["ts", "py", "constant"])
def test_a_shared_id_is_not_explained(bins: Path, second: str) -> None:
    """The first rule alone says Pass, and the other one has a finding."""
    rules = Path("rules")
    foreign = 'export default rule({ id: "bin.fill" });\\n'
    (rules / "a.ts").write_text(foreign)
    shutil.copy(bins / "m900.wasm", rules / "a.wasm")
    text = LIDS.replace("LIMIT", "800")
    if second == "ts":
        (rules / "z.ts").write_text(foreign)
        shutil.copy(bins / "m800.wasm", rules / "z.wasm")
    else:
        (rules / "z.py").write_text(text.replace('@rule("bin.fill"', "@rule(NAME") if second == "constant" else text)
    other = "z.wasm" if second == "ts" else "z.py"
    said = lox(2, *BIN)
    assert f"The id bin.fill is not clear because rules/a.wasm and rules/{other} share it." in said
    assert "Pass" in lox(0, *BIN, "--rule", "rules/a.wasm")
    assert "Finding" in lox(0, *BIN, "--rule", f"rules/{other}")
    assert "Left out" not in lox(0, *BIN, "--rule", "rules/a.wasm")


def left(*names: str) -> str:
    """The sentence beside an answer that says nothing about these files."""
    it, one = ("it", "it") if len(names) == 1 else ("them", "one")
    files = ", ".join(f"rules/{name}" for name in names)
    why = f"Left out: {files}. This answer says nothing about {it}, and {one} may be a rule with this id."
    foreign = any("not compiled" in name for name in names)
    return why + (" Compile Rust or TypeScript with make in a checkout.\n" if foreign else "\n")


def test_a_source_without_its_module_has_no_id(bins: Path) -> None:
    """Whatever its text says. The answer names it and stands."""
    rules, form = Path("rules"), ("--json", *BIN[:-1])
    (rules / "bin_fill.py").write_text(LIDS.replace("LIMIT", "800"))
    (rules / "bin_low.ts").write_text('// Stricter than `bin.fill`\nexport default rule({ id: "bin.low" });\n')
    for chosen in ((), ("--rule", "rules/bin_fill.py")):
        said = lox(0, *BIN, *chosen)
        assert said.startswith("Finding") and said.count(f"\nWarning · {left('bin_low.ts (not compiled)')}") == 1
    found = json.loads(lox(0, *form))["left_out"]
    assert found == {"files": ["rules/bin_low.ts"], "why": left("bin_low.ts (not compiled)").strip()}
    # The id of this one is a constant from elsewhere, and its limit would find B.
    (rules / "bin_low.ts").unlink()
    (rules / "bin_fill.py").unlink()
    Path("ids.ts").write_text('export const FILL = "bin.fill";\n')
    (rules / "a.ts").write_text('import { FILL } from "../ids";\nexport default rule({ id: FILL });\n')
    (rules / "z.ts").write_text('export default rule({ id: "bin.fill" });\n')
    shutil.copy(bins / "m900.wasm", rules / "z.wasm")
    said = lox(0, *BIN, "--html", "page.html")
    assert said.startswith("Pass") and said.count(left("a.ts (not compiled)")) == 1
    assert Path("page.html").read_text().count(left("a.ts (not compiled)").strip()) == 1
    assert json.loads(lox(0, *form))["left_out"]["files"] == ["rules/a.ts"]
    # With no module at all no rule is known, and that is no pass either.
    (rules / "z.wasm").unlink()
    said = lox(0, *BIN)
    assert said.startswith("Unknown rule") and "This is not a pass." in said
    assert left("a.ts (not compiled)", "z.ts (not compiled)") in said
    assert "use make explain in a checkout" in lox(2, *BIN, "--rule", "rules/a.ts")


@pytest.mark.parametrize("fault", ["empty", "cut off", "no rule", "link to nothing"])
def test_a_module_without_an_id_is_no_module(bins: Path, fault: str) -> None:
    rules = Path("rules")
    text = {"empty": b"", "cut off": (bins / "m800.wasm").read_bytes()[:300], "no rule": b"\0asm\1\0\0\0"}
    why = "no id" if fault in text else "cannot be read"

    def broken(file: Path) -> None:
        file.unlink(missing_ok=True)
        if fault in text:
            file.write_bytes(text[fault])
        else:
            file.symlink_to("nowhere")

    (rules / "a.ts").write_text('export default rule({ id: "bin.fill" });\n')
    (rules / "z.ts").write_text('export default rule({ id: "bin.fill" });\n')
    shutil.copy(bins / "m900.wasm", rules / "a.wasm")
    broken(rules / "z.wasm")
    for chosen in ((), ("--rule", "rules/a.wasm")):
        said = lox(0, *BIN, *chosen)
        assert said.startswith("Pass") and said.count(left("z.ts (not compiled)", f"z.wasm ({why})")) == 1
    # The same without any source, where the module is all there is.
    (rules / "a.ts").rename("a.ts")
    (rules / "z.ts").unlink()
    said = lox(0, *BIN)
    assert said.startswith("Pass") and said.count(left(f"z.wasm ({why})")) == 1
    # It does not stand in the way of a rule in Python.
    (rules / "z.wasm").unlink()
    Path("a.ts").rename(rules / "a.ts")
    broken(rules / "a.wasm")
    (rules / "z.py").write_text(LIDS.replace("LIMIT", "800"))
    said = lox(0, *BIN)
    assert said.startswith("Finding") and said.count(left("a.ts (not compiled)", f"a.wasm ({why})")) == 1


@pytest.mark.parametrize("ending", ["ts", "rs", "py"])
@pytest.mark.parametrize("fault", ["link to nothing", "folder", "may not be read"])
def test_a_source_that_nobody_can_read_is_named(bins: Path, ending: str, fault: str) -> None:
    shutil.copy(bins / "m900.wasm", "rules/a.wasm")
    Path("rules/a.ts").write_text("")
    Path("rules/fine.py").write_text(LIDS.replace("LIMIT", "900").replace('"bin.fill"', '"bin.fine"'))
    file, run = Path(f"rules/z.{ending}"), [LOX]
    if fault == "folder":
        file.mkdir()
    elif fault == "link to nothing":
        file.symlink_to("nowhere")
    else:
        file.write_text(LIDS.replace("LIMIT", "800"))
        file.chmod(0)
        if os.access(file, os.R_OK):
            # Such as root. Without this right it is an owner like any other.
            if not shutil.which("setpriv"):
                pytest.skip("This user can read every file.")
            rights = "-dac_override,-dac_read_search"
            run = ["setpriv", f"--bounding-set={rights}", f"--inh-caps={rights}", LOX]
    for chosen in ((), ("--rule", "rules/a.wasm")):
        done = subprocess.run([*run, *BIN, *chosen], capture_output=True, text=True)
        assert done.returncode == 0, done.stderr
        assert done.stdout.startswith("Pass") and done.stdout.count(left(f"{file.name} (cannot be read)")) == 1


@pytest.mark.parametrize(
    "fault",
    [
        "import nothing_there\n",
        "raise SystemExit(0)\n",
        "1 / 0\n",
        "def (\n",
    ],
)
def test_a_rule_in_python_that_does_not_load_is_named(bins: Path, fault: str) -> None:
    """Its id can be a constant from anywhere. The reason goes to standard error."""
    text = LIDS.replace("LIMIT", "800")
    Path("rules/a.py").write_text(text.replace("800", "900"))
    broken = Path("rules/z.py")
    for id in ("NAME", '"bin.other"'):
        broken.write_text(fault + text.replace('rule("bin.fill"', f"rule({id}"))
        for chosen in ((), ("--rule", "rules/a.py")):
            done = subprocess.run([LOX, *BIN, *chosen], capture_output=True, text=True)
            assert done.returncode == 0 and done.stdout.startswith("Pass"), done.stderr
            assert done.stdout.count(left("z.py (not loaded)")) == 1
            assert "rules/z.py: left out: rules/z.py" in done.stderr
    # One before the rule does not stop the call, and alone it is no pass.
    broken.rename("rules/_.py")
    assert lox(0, *BIN).startswith("Pass")
    Path("rules/a.py").unlink()
    assert lox(0, *BIN).startswith("Unknown rule")
    if fault != "def (\n":
        # One that says it is the rule gives its reason instead.
        broken.write_text(fault + text)
        assert "z.py does not load" in lox(2, *BIN)
        # So does it where another one says the same.
        Path("rules/a.py").write_text(text)
        assert "rules/a.py and rules/z.py share it" in lox(2, *BIN)


def test_a_chosen_module_needs_no_rules_beside_it(bins: Path) -> None:
    shutil.copy(bins / "m800.wasm", "one.wasm")
    assert lox(0, *BIN, "--rule", "one.wasm").startswith("Finding")
    assert "rules has no rules" in lox(2, *BIN)


def test_a_source_that_make_cannot_build_is_named(bins: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """No rule in Python here: this process would keep its modules for the tests after it."""
    for name in ("a", "z"):
        Path(f"rules/{name}.rs").write_text("")
        Path(f"rules/{name}.toml").write_text('severity = "error"\n')

    def make(self: Builds, target: str, path: Path, *, explain: bool = False) -> None:
        if path.stem == "z":
            raise subprocess.CalledProcessError(2, ["make", target, str(path)])
        shutil.copy(bins / "m900.wasm", self.out / f"{path.name}.wasm")

    before = set(sys.modules)
    monkeypatch.setattr(Builds, "_make", make)
    result = explain("bin.fill/B", Path(), Path("map.json"), make=True)
    assert result["status"] == "pass"
    assert result["left_out"] == {
        "files": ["rules/z.rs"],
        "why": "Left out: rules/z.rs (not compiled). This answer says nothing about it, and it may be a rule with this id.",
    }
    # Alone the error of the build stands, or without settings beside it the rule is unknown.
    Path("rules/a.rs").unlink()
    with pytest.raises(subprocess.CalledProcessError):
        explain("bin.fill/B", Path(), Path("map.json"), make=True)
    Path("rules/z.toml").unlink()
    result = explain("bin.fill/B", Path(), Path("map.json"), make=True)
    assert result["status"] == "unknown_rule" and result["left_out"]["files"] == ["rules/z.rs"]
    assert not {name for name in set(sys.modules) - before if name.split(".")[0] in ("kinds", "rules")}


@pytest.mark.parametrize("limit", [800, 900])
def test_a_left_over_module_is_no_rule(bins: Path, limit: int) -> None:
    """Judge takes the source alone, whatever the module beside it says."""
    Path("rules/bin_fill.py").write_text(LIDS.replace("LIMIT", str(limit)))
    shutil.copy(bins / f"m{1700 - limit}.wasm", "rules/bin_fill_old.wasm")
    code, word = (4, "Finding") if limit == 800 else (0, "Pass")
    Path("run.json").write_text(
        subprocess.run([LOX, "judge", ".", "--map", "map.json", "--json"], capture_output=True, text=True).stdout
    )
    assert len(json.loads(Path("run.json").read_text())["findings"]) == (limit == 800)
    assert word in lox(0, *BIN)
    for saved in ((), ("--report", "run.json")):
        assert "set aside" not in lox(code, "report", ".", "--map", "map.json", *saved)
    # Only a module that says so is left over. Without the source both count.
    Path("rules/bin_fill.py").unlink()
    shutil.copy(bins / f"m{limit}.wasm", "rules/bin_fill.wasm")
    assert "rules/bin_fill.wasm and rules/bin_fill_old.wasm share it" in lox(2, *BIN)


def test_exact_profile_and_measured_segment(tmp_path: Path) -> None:
    answer = one("post.room/P@C", RESULTS, "finding", PARK / "room.toml")
    assert answer["finding"]["severity"] == "warning"
    assert answer["readings"][0]["measured"] == 1659
    assert answer["changes"] == [dict(name="min_room_mm", delta=141, to=1800, unit="mm")]
    source = answer["ends"][0]["cases"][0]["limits"][0]["source"]
    assert (source["file"], source["line"], source["layer"]) == ("tests/park/room.toml", 3, "profile")
    assert answer["code"] == dict(file="tests/park/rules/post_room.py", line=28)
    assert [t["id"] for t in answer["things"]] == ["P", "C"]
    [distance] = [r for r in answer["reads"] if r["op"] == "thing_distance"]
    assert (distance["id"], distance["other"]) == ("P", "C")
    assert distance["at"]["lat_ndeg"] == 0 and distance["to"]["lat_ndeg"] == 15000
    assert "drawn_mm" not in distance
    assert distance["value"] == pytest.approx(1658.614)
    data = json.loads(RESULTS.read_text())
    data["slide"][2]["geometry"] = [[-10000, 16280], [10000, 16280]]
    rows = write(tmp_path, **{k: v for k, v in data.items() if k != "crs"})
    assert one("post.room/P@C", rows, "pass", PARK / "room.toml")["readings"][0]["measured"] == 1800


def check_clearances(tmp_path: Path, language: str | None = None) -> None:
    """The grid foot would change a 1499 mm finding into a 1500 mm pass."""
    for key, support, op, label in (
        ("post.room/P@F", "Q", "thing_distance", "Shortest distance between drawings P and F"),
        ("post.near/F/P", "P", "distance_to_thing", "Distance from the place on P to drawing F"),
    ):
        stem = key.split("/")[0].replace(".", "_")
        rule = Path(f"target/{stem}.{language}.wasm") if language else None
        post = dict(id="P", geometry=[0, 14592], age_group=None)
        slide = dict(id="F", geometry=[[0, 0], [10000, 4000]], posts=[support], age_group=None)
        rows = write(tmp_path, post=[post, dict(id="Q", geometry=[100000, 0])], slide=[slide], net=[])
        result = explain(key, PARK, rows, rule=rule)
        assert result["status"] == "finding"
        [answer] = result["occurrences"]
        [d] = [r for r in answer["reads"] if r["op"] == op]
        assert d["value"] == pytest.approx(1499.477768, abs=1e-6)
        assert d["drawn_mm"] == pytest.approx(1499.539524, abs=1e-6)
        assert (d["at"]["id"], d["to"]["id"]) == ("P", "F")
        assert (d["to"]["lon_ndeg"], d["to"]["lat_ndeg"]) == (4974, 1989)
        assert answer["readings"][0]["measured"] == 1499
        html = page(result)
        for output in ("\n".join(lines(result)), html):
            assert label in output and "1499.477768 mm" in output
            assert "rounded map points are 1499.539524 mm apart" in output
        assert 'class="distance"' in html and ">1499.477768 mm</text>" in html


def test_clearances_before_grid_rounding(tmp_path: Path) -> None:
    check_clearances(tmp_path)
    # The foot moves on the grid, but both lengths still round to 1499 mm.
    rows = write(
        tmp_path,
        post=[dict(id="P", geometry=[0, 14591], age_group=None)],
        slide=[dict(id="F", geometry=[[0, 0], [10000, 4000]], posts=["P"], age_group=None)],
    )
    result = explain("post.near/F/P", PARK, rows)
    [d] = [r for r in result["occurrences"][0]["reads"] if r["op"] == "distance_to_thing"]
    assert d["value"] == pytest.approx(1499.374613, abs=1e-6)
    assert "drawn_mm" not in d and "rounded map points" not in page(result)


def test_closest_points_on_a_border_and_filled_area(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = tmp_path / "demo"
    rules = folder / "rules"
    rules.mkdir(parents=True)
    shutil.copyfile(PARK / "schema.toml", folder / "schema.toml")
    (rules / "chute_room.toml").write_text('severity = "warning"\nmin_room_mm = "passage_mm"\n')
    (rules / "chute_room.py").write_text(
        '''from loxodrome.rules import AtLeast, Example, Length, Measured, draw, fails, mm, rule
from demo.kinds import Chute, Pit, border_distance

@rule("chute.room", version=1, limit=AtLeast("min_room_mm", Length))
def chute_room(chute: Chute) -> Measured:
    """Measure a chute against its pit."""
    if chute.is_wet:
        return Measured(border_distance(chute.into, chute.start()))
    return Measured(chute.distance_to(chute.into))

PIT = draw(Pit, "A", [(0, 0), (1, 0), (1, 1), (0, 1)])
EXAMPLES = [
    Example("Apart", [PIT, draw(Chute, "C", [(3, 0), (4, 0)], into="A", is_wet=True)]),
    Example("Touching", [PIT, draw(Chute, "C", [(1, 0), (4, 0)], into="A", is_wet=False)], fails("C", mm(0), at=(1, 0))),
]
'''
    )
    monkeypatch.chdir(tmp_path)
    pit = dict(id="A", geometry=dict(shell=[[0, 0], [10000, 0], [10000, 10000], [0, 10000]]))

    def check(wet: bool, x: int, end: int, y: int, expected: tuple[int, int, int, int], mm: float) -> None:
        chute = dict(id="C", into="A", is_wet=wet, geometry=[[x, y, None], [end, y, None]])
        result = explain("chute.room/C", folder, write(tmp_path, chute=[chute], pit=[pit]))
        [answer] = result["occurrences"]
        op = "border_distance" if wet else "thing_distance"
        [d] = [r for r in answer["reads"] if r["op"] == op]
        assert d["value"] == pytest.approx(mm)
        assert tuple(d[p][axis] for p in ("at", "to") for axis in ("lon_ndeg", "lat_ndeg")) == expected
        html = page(result)
        assert ('class="distance"' in html) == (mm > 0)
        assert ('class="contact"' in html) == (mm == 0)
        label = "to the border of A" if wet else "between drawings C and A"
        for output in ("\n".join(lines(result)), html):
            assert label in output and "rounded map points" not in output

    # From inside to the closing edge, then the same line inside the filled pit.
    check(True, 1000, 2000, 4000, (1000, 4000, 0, 4000), 111.319)
    check(False, 1000, 2000, 4000, (1000, 4000, 1000, 4000), 0)
    # Neither endpoint is in the pit. Mark an actual crossing, not an endpoint.
    check(False, -5000, 15000, 4000, (0, 4000, 0, 4000), 0)
    # The nearest vertex belongs to the second drawing.
    check(False, -5000, 15000, -4000, (0, -4000, 0, 0), 442.297)
    check(True, 0, 2000, 4000, (0, 4000, 0, 4000), 0)


def test_missing_selector_and_both_ends(tmp_path: Path) -> None:
    key = "post.near/L/R"
    answer = one(key, RESULTS, "gap")
    assert answer["missing"] == dict(kind="slide", row=4, id="L", property="age_group")
    assert answer["alternatives"] == [
        dict(value="toddlers", status="finding"),
        dict(value="all", status="pass"),
        dict(value=None, status="pass"),
    ]
    first, second = answer["ends"]
    assert [case["result"] for case in first["cases"]] == ["pass", "finding"]
    assert second["cases"][0]["result"] == "pass"
    assert answer["readings"][0]["measured"] == 332
    low = first["cases"][1]["limits"][0]
    assert (low["value"], low["where"], low["source"]["line"]) == (200, {"age_group": "toddlers"}, 6)
    data = json.loads(RESULTS.read_text())
    for value, status in [(None, "pass"), ("toddlers", "finding")]:
        data["slide"][3]["age_group"] = value
        path = tmp_path / "rows.json"
        path.write_text(json.dumps(data))
        one(key, path, status)


def test_crossing_is_local_and_surveys_are_distinct(tmp_path: Path) -> None:
    missing = one("chute.crossings/C@A#0:10000:0", MORE, "gap")
    assert missing["missing"]["sample"] == "height" and missing["missing"]["row"] == 2
    assert missing["missing"]["at"]["lon_ndeg"] == 10000
    assert "measured" not in missing["readings"][0]
    found = one(CROSSING, MORE, "finding")
    assert found["code"]["line"] == 33
    assert found["changes"][0]["delta"] == 1
    assert [r["value"] for r in found["reads"] if r["op"] == "geometry_height"] == [2000, 501]
    assert [t["id"] for t in found["things"]] == ["C", "B"]
    assert '"A"' not in json.dumps(found)
    c, _, b, _ = json.loads(MORE.read_text())["chute"]
    b["geometry"] = [[20000, -10000, 500], [20000, 10000, 500]]
    one(CROSSING, write(tmp_path, chute=[c, b]), "pass")
    answer = one("chute.surveys/R%23@S%23%25%2F%40#1:130000:0", MORE, "finding")
    assert answer["at"]["lon_ndeg"] == 130000
    assert "110000" not in json.dumps(answer["reads"])
    repeated = explain("post.near/S%23%25%2F%40/P", PARK, MORE)["occurrences"]
    assert len(repeated) == 3
    assert all(a["finding"]["key"] == "post.near/S%23%25%2F%40/P" for a in repeated)


def test_band_and_both_exits(tmp_path: Path) -> None:
    c, _, b, _ = json.loads(MORE.read_text())["chute"]
    c["staffed"] = True
    rows = write(tmp_path, chute=[c, b])
    a = one("chute.band/C@B", rows, "finding")
    limit = a["ends"][0]["cases"][0]["limits"][0]
    assert (limit["value"], limit["upper"]["value"]) == (1200, 2800)
    assert limit["where"] == limit["upper"]["where"] == dict(staffed=True)
    assert limit["source"]["line"] == limit["upper"]["source"]["line"] == 5
    assert limit["source"]["why"] is None
    assert [c["delta"] for c in a["changes"]] == [-299, 1301]
    for target in (1200, 2800):
        c["geometry"] = [[0, 0, 501 + target], [40000, 0, 501 + target]]
        one("chute.band/C@B", write(tmp_path, chute=[c, b]), "pass")


def test_direct_and_inherited_switch(tmp_path: Path) -> None:
    rows = write(
        tmp_path,
        units={"net": {"tested_with": "kg"}},
        corner=[dict(id="old", part_of=None), dict(id="new", part_of="old")],
        net=[
            dict(id="n", geometry=[[20000, 0], [20000, 30000]], age_group="toddlers", corner="new", tested_with=19),
            dict(id="o", geometry=[[0, 0], [0, 30000]], age_group="all", corner="old", tested_with=49),
        ],
    )
    off = one("net.tested/o", rows, "off")
    assert off["ends"][0]["cases"][0]["switch"]["value"] is True
    assert "readings" not in off
    enabled = one("net.tested/n", rows, "finding")
    case = enabled["ends"][0]["cases"][0]
    assert case["switch"]["value"] is False
    assert case["limits"][0]["exception"] == 4
    assert enabled["changes"][0]["unit"] == "kg"
    assert any(r["id"] == "new" and r["property"] == "part_of" for r in enabled["reads"])


def test_other_readings_bounds_and_strict_limits(tmp_path: Path) -> None:
    depth = one("post.depth/P", MORE, "finding")
    assert depth["bound"] == dict(direction="lower", reason="missing_link", about="U")
    assert depth["changes"] == [] and depth["together"][0]["to"] == 2
    assert depth["code"]["line"] == 29
    both = one("chute.run/b", RIDES, "finding")
    assert not both["changes"] and [c["delta"] for c in both["together"]] == [-1, -1]
    end = one("chute.run/c", RIDES, "finding")
    source = (PARK / "rules/chute_run.py").read_text().splitlines()
    line = end["readings"][1]["code"]["line"]
    assert line > 0 and 'also("max_end_mm", chute.geometry.height_at(chute.end()))' in source[line - 1]
    assert end["changes"][0]["name"] == "max_end_mm"
    staffed = one("chute.run/d", RIDES, "pass")
    assert "has_rail" not in json.dumps(staffed["reads"])
    assert [c["delta"] for c in staffed["changes"]] == [201, 150]
    rows = write(
        tmp_path,
        post=[dict(id="Y", geometry=[0, 0])],
        net=[],
        slide=[
            dict(id=name, age_group="toddlers", posts=["Y"], geometry=[[1000, y], [2000, y]])
            for name, y in (("a", 0), ("b", 1000))
        ],
    )
    load = one("post.load/Y", rows, "finding")
    assert load["readings"][0]["sense"] == "below" and load["changes"][0]["to"] == 1


def test_no_pass_by_default_and_escaped_ids() -> None:
    assert one("post.pair/P@Q", MORE, "finding")["changes"][0]["delta"] == 109
    one("post.pair/Q@P", MORE, "no_comparison")
    h = one("chute.run/h", RIDES, "no_comparison")
    assert {r["op"] for r in h["reads"]} == {"rule_input", "geometry_length"}
    assert explain("post.near/L/Q", PARK, RESULTS)["status"] == "not_judged"
    assert explain("post.near/L/M", PARK, RESULTS)["unknown"] == ["M"]
    assert explain("absent.rule/P", PARK, RESULTS)["status"] == "unknown_rule"
    with pytest.raises(SchemaError):
        explain("post.room/L@%", PARK, RESULTS)
    a = one("post.room/P%40%2F%25@C%2F%252F%40", PARK / "three.json", "pass")
    assert a["subjects"] == ["P@/%", "C/%2F@"]
    assert a["changes"][0]["delta"] == -160
    assert a["ends"][0]["cases"][0]["limits"][0]["source"]["shared"] == "passage_mm"


def test_recovery_and_window(tmp_path: Path) -> None:
    rows = write(tmp_path, chute=[dict(id="T", geometry=[[0, 0], [1000, 0]], is_wet=False)])
    height = one("chute.grade/T", rows, "gap")
    assert height["code"]["stack"] == [dict(name="chute_grade", file="tests/park/rules/chute_grade.py", line=11)]
    a = one("chute.grade/upright", RESULTS, "gap")
    assert a["problem"]["key"] == a["gap"]["cause"] == "schema.geometry/upright@geometry"
    assert a["things"] == [] and "readings" not in a
    assert explain(a["gap"]["cause"], PARK, RESULTS)["problem"] == a["problem"]
    cover = [[-100000, -100000], [100000, -100000], [100000, 100000], [-100000, 100000]]
    rows = write(tmp_path, covers=dict(shell=cover), post=[dict(id="P", geometry=[99000, 0])])
    edge = one("post.pair/P", rows, "gap")
    assert edge["gap"]["reason"] == "outside_coverage"
    assert edge["missing"]["within_mm"] == 2000
    assert [[corner["lon_ndeg"], corner["lat_ndeg"]] for corner in edge["window"]] == cover
    rows.write_text('{"crs":"wrong"}')
    assert explain("post.pair/P", PARK, rows)["status"] == "refused"


def test_command_and_inert_page(tmp_path: Path) -> None:
    output = tmp_path / "one.html"
    name = "<script>alert(1)<%2Fscript>"
    rows = write(tmp_path, post=[dict(id=name.replace("%2F", "/"), geometry=[99000, 0])], slide=[], net=[])
    command: list[str | Path] = [".venv/bin/lox", "explain", f"post.load/{name}", PARK, "--map", rows, "--html", output]
    result = json.loads(subprocess.check_output([*command, "--json"]))
    assert result["format"] == 1 and result["status"] == "pass"
    assert subprocess.check_output(command, text=True) == "\n".join(lines(result)) + "\n"
    html = output.read_text()
    assert html == page(result)
    assert "default-src 'none'" in html and "&lt;script&gt;" in html
    assert "img-src data:" in html and html.count(FAVICON) == 1 and html.count(TITLE_MARK_SVG) == 1
    html = html.replace(FAVICON, "")
    assert not any(token in html for token in ("<script", " src=", " href=", "url(", "http:", "https:"))


def test_first_only_flag_replay_and_profiles(tmp_path: Path) -> None:
    first = one("post.clear/P", RESULTS, "finding")
    assert [t["id"] for t in first["things"]] == ["P", "A"]
    rows = write(tmp_path, chute=[dict(id="F", geometry=[[0, 0, 301], [10000, 0, 0]])])
    before = rows.read_bytes()
    flag = one("chute.grade/F", rows, "gap")
    assert flag["alternatives"] == [
        dict(value=False, status="pass"),
        dict(value=True, status="gap", reason="cannot_measure"),
    ]
    assert rows.read_bytes() == before
    profile = tmp_path / "busy.toml"
    profile.write_text('[shared]\nversion=2\nwhy="crowded"\npassage_mm=1900\n')
    shared = one("post.room/P@C", RESULTS, "finding", profile)
    limit = shared["ends"][0]["cases"][0]["limits"][0]
    assert (limit["value"], limit["source"]["shared"], limit["source"]["line"]) == (1900, "passage_mm", 4)
    profile.write_text(
        '["chute.run"]\nversion=1\nwhy="winter"\ntrial=true\nexcept=[{where={staffed=false},max_end_mm=270}]'
    )
    result = explain("chute.run/c", PARK, RIDES, profile)
    assert result["trial"]
    limit = result["occurrences"][0]["ends"][0]["cases"][0]["limits"][1]
    assert (limit["value"], limit["source"]["line"], limit["where"]) == (270, 5, dict(staffed=False))


def test_beam_and_seat_count_keep_different_units() -> None:
    use = Path("example/playground")
    result = explain("swing.room/by-the-gate", use, Path("example/data/playground.json"))
    [answer] = result["occurrences"]
    [beam] = [r for r in answer["reads"] if r["op"] == "line_length"]
    assert (beam["at"]["lon_ndeg"], beam["to"]["lon_ndeg"]) == (20000000000, 20000022211)
    assert beam["code"]["file"].endswith("words.py")
    assert round(beam["value"] / 3) == answer["readings"][0]["measured"] == 812


def test_rule_text_describes_zero_seats_and_an_omitted_age_group(tmp_path: Path) -> None:
    swings = write(tmp_path, swing=[dict(id="S", geometry=[[0, 0], [20000, 0]], seats=0)])
    empty = explain("swing.room/S", Path("example/playground"), swings)
    assert empty["status"] == "no_comparison"
    assert "zero seats has no comparison" in "\n".join(lines(empty))

    frames = write(
        tmp_path,
        post=[dict(id="P", geometry=[0, 0])],
        net=[],
        slide=[dict(id="S", geometry=[[0, 0], [20000, 0]], posts=["P"])],
    )
    load = explain("post.load/P", PARK, frames)
    assert load["status"] == "gap"
    assert "An omitted age group leaves a gap." in "\n".join(lines(load))


def test_the_strip_includes_the_join_that_crosses() -> None:
    result = explain("post.strip/P", PARK, PARK / "strip.json")
    [answer] = result["occurrences"]
    assert answer["status"] == "finding" and answer["explicit"]
    [walk] = [r for r in answer["reads"] if r["op"] == "own_crossings"]
    assert walk["constructed"] and "id" not in walk
    sides = {t["id"]: t["points"] for t in answer["things"]}
    assert walk["points"] == [*sides["L"], *reversed(sides["R"]), sides["L"][0]]
    assert walk["value"] == [answer["at"]]
    html = page(result)
    assert 'class="route"' in html and 'class="pin"' in html
    assert 'class="distance"' not in html
    assert "route of a constructed line is unknown" not in html


def test_change_belongs_only_to_its_partner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rules = tmp_path / "partners/rules"
    rules.mkdir(parents=True)
    shutil.copyfile(PARK / "schema.toml", rules.parent / "schema.toml")
    shutil.copyfile(PARK / "rules/chute_over.toml", rules / "over.toml")
    (rules / "over.py").write_text(
        '''from loxodrome.rules import AtMost, Example, Length, Measured, draw, emit, fails, heights, meters, mm, near, rule
from partners.kinds import Chute

@rule("chute.over", version=1, limit=AtMost("max_fall_mm", Length), reach=meters(1))
def over(chute: Chute) -> Measured:
    """Check the survey of each neighbouring chute."""
    if chute.is_wet:
        for other in near(Chute, chute, meters(1)):
            emit(other, lambda: measure(other))
    return Measured.nothing()

def measure(other: Chute) -> Measured:
    h = heights(other)
    if other.staffed:
        return Measured(mm(0) - h.change_over(meters(1)).min().value)
    return Measured(h.max().value)

EXAMPLES = [
    Example("Alone", [draw(Chute, "C", [(0, 0), (2, 0)], is_wet=True)]),
    Example("High", [
        draw(Chute, "C", [(0, 0), (2, 0)], is_wet=True),
        draw(Chute, "A", geometry=[(0, 0, mm(800)), (2, 0, mm(0))], is_wet=False, staffed=False),
    ], fails("C@A", mm(800), at=(0, 0))),
]
'''
    )
    monkeypatch.chdir(tmp_path)

    def explanations(change: bool) -> dict[str, bytes]:
        rows = write(
            tmp_path,
            chute=[
                dict(id=name, geometry=[[0, i, 800], [20000, i, 0]], is_wet=name == "C", staffed=change and name == "B")
                for i, name in enumerate("ABCD")
            ],
        )
        results = {}
        for name in "ABD":
            result = explain("chute.over/C@" + name, Path("partners"), rows)
            assert "occurrences" in result, str(result)
            [answer] = result["occurrences"]
            assert any(r["op"] == "along_change" for r in answer["reads"]) == (change and name == "B")
            results[name] = json.dumps(result).encode()
        return results

    before, after = explanations(False), explanations(True)
    assert before["B"] != after["B"]
    for name in "AD":
        assert before[name] == after[name]


def test_equal_windows_and_minima_keep_their_profiles(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rules = tmp_path / "windows/rules"
    rules.mkdir(parents=True)
    shutil.copyfile(PARK / "schema.toml", rules.parent / "schema.toml")
    shutil.copyfile(PARK / "rules/chute_over.toml", rules / "over.toml")
    (rules / "over.py").write_text(
        '''from loxodrome.rules import AtMost, Example, Length, Measured, draw, fails, height_above, heights, meters, mm, rule
from windows.kinds import Chute

@rule("chute.over", version=1, limit=AtMost("max_fall_mm", Length))
def over(chute: Chute) -> Measured:
    """Compare changes on a chute."""
    h = heights(chute)
    low = h.min().value
    above = height_above(chute, chute).min().value
    first = h.change_over(meters(1))
    second = first.change_over(meters(1))
    again = heights(chute).change_over(meters(1))
    least = min(low, above, first.min().value, second.min().value, again.min().value)
    return Measured(mm(0) - least).at(chute.start())

EXAMPLES = [
    Example("Fall", [draw(Chute, "C", geometry=[(0, 0, mm(5000)), (5, 0, mm(0))])], fails("C", mm(1000), at=(0, 0))),
    Example("Flat", [draw(Chute, "C", geometry=[(0, 0, mm(0)), (5, 0, mm(0))])]),
]
'''
    )
    monkeypatch.chdir(tmp_path)
    rows = write(tmp_path, chute=[dict(id="C", geometry=[[0, 0, 0], [60000, 0, 0]])])
    result = explain("chute.over/C", Path("windows"), rows)
    assert "occurrences" in result, str(result)
    [answer] = result["occurrences"]

    def profiles(op: str) -> list[int]:
        return [r["profile"] for r in answer["reads"] if r["op"] == op]

    sources = profiles("along_open") + profiles("along_change")
    assert len(sources) == len(set(sources)) == 4
    assert profiles("along_read") == profiles("reading_length") == sources


def test_change_explains_the_window_and_both_places(tmp_path: Path) -> None:
    rows = write(tmp_path, chute=[dict(id="C", geometry=[[0, 0, 800], [60000, 0, 0]])])
    result = explain("chute.over/C", PARK, rows)
    [answer] = result["occurrences"]
    [window] = [r for r in answer["reads"] if r["op"] == "along_change"]
    assert window["over_mm"] == 5000 and window["known"]
    [reading] = [r for r in answer["reads"] if r["op"] == "reading_length"]
    assert reading["field"] == "change" and reading["value"] < 0
    assert reading["at"]["lon_ndeg"] == 0 < reading["to"]["lon_ndeg"]
    assert "height change over" in "\n".join(lines(result))
    assert 'class="distance"' not in page(result)


def test_vertical_profile_reading_is_not_drawn_as_a_plan_distance(tmp_path: Path) -> None:
    rows = write(
        tmp_path,
        post=[dict(id="P", geometry=[0, 0])],
        net=[],
        slide=[
            dict(id="A", geometry=[[0, 0], [20000, 0]], posts=["P"]),
            dict(id="B", geometry=[[20000, 9000], [0, 9000]], posts=["P"]),
        ],
    )
    result = explain("post.passage/P", PARK, rows)
    [answer] = result["occurrences"]
    [reading] = [r for r in answer["reads"] if r["op"] == "reading_length"]
    assert reading["field"] == "nearest"
    assert all("profile" not in row for row in answer["reads"])
    assert 'class="distance"' in page(result)
    # The plan endpoints of a height difference do not measure its value.
    reading["field"] = "above"
    assert 'class="distance"' not in page(result)
    assert "height difference" in "\n".join(lines(result))


def test_stripped_module_does_not_borrow_a_source_location(tmp_path: Path) -> None:
    file = PARK / "rules/post_near.py"
    use = Use(PARK, only=file)
    said = tmp_path / "rule.json"
    said.write_text(use.rule("post.near").said(use.schema))
    module = tmp_path / "stripped.wasm"
    assert core.command("compile", [str(file), str(said), str(module)]) == 0
    result = explain("post.near/A/Q", PARK, RESULTS, rule=module)
    assert result["status"] == "finding"
    [answer] = result["occurrences"]
    assert answer["code"] is None
    assert answer["ends"][0]["cases"][0]["limits"][0]["source"] is None
    text = "\n".join(lines(result))
    assert "No source line recorded" in text and "post_near.toml" not in text
    hint = answer["source_help"]
    assert hint in text and hint in page(result)
    assert "--rule" in hint and "make explain" in hint and hint.count(".") == 1


def test_plain_plan_and_comparison() -> None:
    result = explain("post.room/P@C", PARK, RESULTS, PARK / "room.toml")
    html = page(result)
    assert "<header" not in html and "track" not in html and html.replace(TITLE_MARK_SVG, "").count("<svg") == 1
    assert 'class="distance"' in html and 'class="north"' in html and ">N</text>" in html
    assert "Requires at least 1800 mm. 1659 mm fails." in html
    assert "rounded map points" not in html


def test_reading_targets_do_not_prescribe_a_map_edit(tmp_path: Path) -> None:
    swing = explain("swing.room/by-the-gate", Path("example/playground"), Path("example/data/playground.json"))
    rows = write(
        tmp_path,
        slide=[dict(id="S", geometry=[[0, 0], [1000, 0]], posts=["P"] * 100)],
        post=[dict(id="P", geometry=[0, 0])],
    )
    count = explain("frame.posts/S", PARK, rows)
    for result, summary in ((swing, "by-the-gate.seats = 3"), (count, "S.posts (100 entries)")):
        [answer] = result["occurrences"]
        assert answer["map_edit"] is None
        for output in ("\n".join(lines(result)), page(result)):
            assert "The exact map edit is unknown" in output and summary in output
    assert count["occurrences"][0]["changes"][0]["delta"] == -98
    assert "length of by-the-gate" in page(swing)
    assert "which to change" in page(count)


@pytest.mark.parametrize("locked", [False, True])
def test_private_build_and_cleanup(tmp_path: Path, locked: bool) -> None:
    root = tmp_path / "project"
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    shutil.copytree(
        "example/playground", root / "example/playground", ignore=shutil.ignore_patterns("__pycache__", "kinds.*")
    )
    shutil.copytree("example/data", root / "example/data")
    kinds = root / "example/playground/kinds.py"
    kinds.write_text("out of date")
    env = dict(os.environ, TMPDIR=str(scratch), TMP=str(scratch), TEMP=str(scratch))
    command: list[str | Path] = [
        Path(".venv/bin/lox").resolve(),
        "explain",
        "swing.room/by-the-gate",
        "example/playground",
        "--json",
    ]
    with readonly(root) if locked else nullcontext():
        before = tree(root)
        run = subprocess.run(command, cwd=root, env=env, text=True, capture_output=True)
        assert run.returncode == 0, run.stderr
        assert json.loads(run.stdout)["status"] == "finding" and str(scratch) not in run.stdout
        assert tree(root) == before and not list(scratch.iterdir())
        error = subprocess.run(
            [*command, "--rule", "example/playground/rules/missing.py"],
            cwd=root,
            env=env,
            text=True,
            capture_output=True,
        )
        assert error.returncode == 2 and "missing.py" in error.stderr
        assert tree(root) == before and not list(scratch.iterdir())


def test_both_subcommands_in_help() -> None:
    help_text = subprocess.check_output([".venv/bin/lox", "--help"], text=True)
    for command, option in (("schema-change", "OLD NEW"), ("explain", "--html FILE")):
        assert command in help_text
        assert option in subprocess.check_output([".venv/bin/lox", command, "--help"], text=True)


def tree(root: Path) -> dict[Path, str]:
    """Include generated files and empty directories, even when ignored by git."""
    return {
        p.relative_to(root): hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "directory"
        for p in root.rglob("*")
    }


@contextmanager
def readonly(root: Path) -> Generator[None]:
    modes = {p: p.stat().st_mode for p in [root, *root.rglob("*")] if not p.is_symlink()}
    try:
        for p, mode in modes.items():
            p.chmod(mode & ~0o222)
        yield
    finally:
        for p, mode in modes.items():
            p.chmod(mode)


def languages() -> None:
    """The checkout builds two copies of the same rule at once, including the park's measurements."""
    with TemporaryDirectory() as tmp:
        root = Path(tmp) / "checkout"
        root.mkdir()
        scratch = Path(tmp) / "builds"
        scratch.mkdir()
        for path in ("Makefile", "Cargo.toml", "Cargo.lock", "rust-toolchain.toml", "tsconfig.json", "package.json"):
            shutil.copyfile(path, root / path)
        for path in (
            "engine",
            "schema",
            "cli",
            "compiler",
            "digest",
            "profile",
            "host",
            "python",
            "rust",
            "loxodrome-rs",
            "example/playground",
            "tests/park",
            "tests/survey",
            "tests/notices",
            "tests/frozen",
            "typescript",
        ):
            shutil.copytree(
                path, root / path, ignore=shutil.ignore_patterns("__pycache__", "*.wasm", "kinds.py", "kinds.ts")
            )
        for name in ("node_modules", ".venv"):
            (root / name).symlink_to(Path(name).resolve(), target_is_directory=True)
        for name in ("kinds.py", "kinds.ts"):
            (root / PARK / name).write_text("stale and invalid!")
        env = dict(os.environ, TMPDIR=str(scratch), TEMP=str(scratch), TMP=str(scratch))

        def check(key: str, status: str) -> None:
            command = [
                "make",
                "-s",
                "--no-print-directory",
                "explain",
                "json=1",
                f"key={key}",
                f"map={MORE}",
                f"rule={source}",
            ]
            if status == "finding":
                command.append(f"report={saved}")
            process = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True)
            assert process.returncode == 0, process.stderr
            assert str(scratch) not in process.stdout
            result = json.loads(process.stdout)
            assert result["status"] == status, result
            [answer] = result["occurrences"]
            if status == "finding":
                assert "warning" not in result, result.get("warning")
                assert result["build"] == dict(version=1, source=core.digest(source.read_bytes()), module=digest)
                site = answer["code"]
                assert site["file"].endswith(source.name)
                assert "abs" in (root / source).read_text().splitlines()[site["line"] - 1].lower()
                assert answer["changes"][0]["delta"] == 1
            else:
                stack = answer["code"]["stack"]
                assert stack[0]["name"] == ("chute_crossings" if language == "py" else "judge")
                assert stack[-1]["file"].endswith(source.name)
                assert stack[-1]["line"] == {"py": 33, "ts": 21, "rs": 15}[language]
                assert answer["missing"]["sample"] == "height"
                assert answer["missing"]["id"] == "A"

        with readonly(root), ThreadPoolExecutor(max_workers=2) as pool:
            original = tree(root)
            for language in ("py", "ts", "rs"):
                check_clearances(Path(tmp), language)
                source = PARK / f"rules/chute_crossings.{language}"
                binary = Path(f"target/chute_crossings.{language}.wasm").read_bytes()
                assert b".debug_lox" not in binary and b".debug_line" not in binary
                digest = core.digest(binary)
                saved = Path(tmp) / "report.json"
                saved.write_text(json.dumps({"builds": {"chute.crossings": {"module": digest}}}))
                pair = [
                    pool.submit(check, CROSSING, "finding"),
                    pool.submit(check, "chute.crossings/C@A#0:10000:0", "gap"),
                ]
                for job in pair:
                    job.result()
                assert tree(root) == original
                assert not list(scratch.iterdir()), list(scratch.iterdir())
                print(f"Two concurrent {language} explanations left the read-only checkout unchanged", flush=True)


def stops() -> None:
    """Check the exact source lines for a trap in a rule or in its examples."""
    with TemporaryDirectory() as tmp:
        builds = Builds(Path(tmp))
        source = PARK / "rules/post_fills.ts"
        builds.module(source, explain=True)
        module = builds.out / "post_fills.ts.wasm"
        for age, frames in (("toddlers", [("judge", 19)]), ("all", [("judge", 18), ("memory", 7)])):
            rows = write(Path(tmp), post=[dict(id="P", age_group=age, geometry=[2, 1])])
            result = explain("post.fills/P", PARK, rows, rule=module)
            assert result["status"] == "stopped"
            assert [(f["name"], f["line"]) for f in result["stop"]["stack"]] == frames
    for language, line in (("ts", 12), ("rs", 11)):
        source = PARK / f"rules/post_stops.{language}"
        stopped = subprocess.run(
            [".venv/bin/lox", "explain", "post.stops/P", PARK, "--map", MORE, "--make", "--rule", source, "--json"],
            text=True,
            capture_output=True,
        )
        assert stopped.returncode == 1, stopped.stderr
        result = json.loads(stopped.stdout)
        assert result["status"] == "stopped" and "occurrences" not in result
        stop = result["stop"]
        assert stop["example"] and stop["rows"][0]["values"]["geometry"] == [2, 1]
        assert stop["stack"] == [{"file": f"rules/post_stops.{language}", "name": "judge", "line": line}]
        if language == "rs":
            assert "inlined" in stop["help"]


if __name__ == "__main__":
    languages()
    stops()
