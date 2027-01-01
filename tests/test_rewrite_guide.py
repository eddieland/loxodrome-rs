"""Build and judge every old and new rule of the guide for rules from 0.1.1."""

import json
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import loxodrome.rules
import pytest

from tests.clock import clock_from

GUIDE = Path("docs/rewrite-0.2.md")
PARK = Path("tests/rewrite")
KINDS = ("Chute", "Frame", "Permit", "Pit", "Post", "Weight")
PAIR = re.compile(r"^Old\n\n```python\n(.*?)^```\n\nNew\n\n```python\n(.*?)^```\n", re.S | re.M)


def pairs() -> dict[str, tuple[str, str]]:
    """The old and the new source of each rule, by the name of its file."""
    found = {}
    for old, new in PAIR.findall(GUIDE.read_text()):
        ids = [re.findall(r'@rule\(\s*"([^"]+)"', one) for one in (old, new)]
        assert ids[0] == ids[1] and len(ids[0]) == 1, "an old and a new rule have one id"
        found[ids[0][0].replace(".", "_")] = (old, new)
    return found


def source(code: str) -> str:
    """Add the imports that the guide leaves out."""
    words = set(re.findall(r"(?<![.\w])[A-Za-z_]+\b", re.sub(r'"[^"\n]*"', "", code)))
    ours = sorted(words & set(loxodrome.rules.__all__))
    kinds = [kind for kind in KINDS if kind in words]
    return f"from loxodrome.rules import {', '.join(ours)}\n\nfrom kinds import {', '.join(kinds)}\n\n\n{code}"


def lox(folder: Path, *args: str, status: int = 0) -> str:
    result = subprocess.run(
        [Path(sys.executable).parent / "lox", *args], cwd=folder, text=True, capture_output=True, timeout=300
    )
    assert result.returncode == status, (args, result.stdout, result.stderr)
    return result.stdout


def script(name: str) -> str:
    """The text of `same.py` or `before.py` as the guide shows it."""
    start = {"same.py": '"""Compare two reports', "before.py": '"""Judge one map from'}[name]
    found: list[str] = re.findall(r"^```python\n(.*?)^```\n", GUIDE.read_text(), re.S | re.M)
    [code] = [one for one in found if one.startswith(start)]
    return code


def toml() -> tuple[str, str]:
    """The numbers in the file of a rule, and the profile."""
    numbers, profile = re.findall(r"^```toml\n(.*?)^```\n", GUIDE.read_text(), re.S | re.M)
    return numbers, profile


def write_rules(folder: Path, side: int) -> None:
    (folder / "rules").mkdir(parents=True)
    shutil.copy(PARK / "schema.toml", folder)
    for name, both in pairs().items():
        examples = (PARK / "examples" / f"{name}.txt").read_text()
        if side and name == "permit_signed":
            examples = examples.replace('fails("P", 1)', 'fails("P", "not signed")')
        (folder / "rules" / f"{name}.py").write_text(f"{source(both[side] + examples)}")
    (folder / "rules" / "post_load.toml").write_text(toml()[0])


@pytest.fixture(scope="module")
def place(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The two folders, the maps and the scripts, laid out as in the guide."""
    root = tmp_path_factory.mktemp("rewrite")
    write_rules(root / "before", 0)
    write_rules(root / "park", 1)
    (root / "same.py").write_text(script("same.py"))
    (root / "park" / "before.py").write_text(script("before.py"))
    whole = json.loads((PARK / "map.json").read_text())
    (root / "map.json").write_text(json.dumps(whole))
    # Without the posts of one frame nothing that hangs on a post is known for sure.
    [frame] = [one for one in whole["frame"] if one["id"] == "R"]
    del frame["posts"]
    (root / "gaps.json").write_text(json.dumps(whole))
    return root


def same(root: Path, *reports: str) -> tuple[int, str]:
    result = subprocess.run([sys.executable, "same.py", *reports], cwd=root, text=True, capture_output=True, timeout=60)
    assert not result.stderr
    return result.returncode, result.stdout


@pytest.mark.parametrize("name", ["map", "gaps"])
def test_old_and_new_rules_report_the_same(place: Path, name: str) -> None:
    said = {}
    for folder in ("before", "park"):
        text = lox(place / folder, "judge", ".", "--map", f"../{name}.json", "--record-passes", "--json", status=4)
        (place / f"{folder}.{name}.json").write_text(text)
        said[folder] = json.loads(text)
        assert len(said[folder]["builds"]) == len(pairs()) and not said[folder]["problems"]
    status, text = same(place, f"before.{name}.json", f"park.{name}.json")
    changed = [line for line in text.splitlines() if line[0] in "+-"]
    assert status == 1 and [line[0] for line in changed] == ["-", "+"], text
    old, new = (json.loads(line[2:]) for line in changed)
    assert (old["key"], old["measured"], new["key"], new["reason"]) == (
        "permit.signed/Y",
        1,
        "permit.signed/Y",
        "not signed",
    )
    assert same(place, f"park.{name}.json", f"park.{name}.json")[0] == 0
    # One of two equal findings is gone. Both reports still hold the entry.
    said["park"]["findings"].append(said["park"]["findings"][0])
    (place / "twice.json").write_text(json.dumps(said["park"]))
    assert same(place, "twice.json", f"park.{name}.json")[0] == 1
    said["park"]["findings"].pop()
    if name == "gaps":
        assert len(said["park"]["gaps"]) > 20
        return
    found = {one["rule"] for one in said["park"]["findings"]}
    passed = {key.split("/")[0] for key in said["park"]["passed"]}
    assert found == passed == said["park"]["builds"].keys(), "each rule has a finding and a pass on the map"


def test_a_profile_works_for_both_and_a_stopped_rule_is_never_the_same(place: Path) -> None:
    (place / "soft.toml").write_text(toml()[1])
    (place / "high.toml").write_text(toml()[1].replace("700", "901"))
    limits = []
    for profile, status in (("soft", 4), ("high", 1)):
        for folder in ("before", "park"):
            options = ("--map", "../map.json", "--profile", f"../{profile}.toml", "--record-passes", "--json")
            text = lox(place / folder, "judge", ".", *options, status=status)
            (place / f"{folder}.{profile}.json").write_text(text)
            found = [one for one in json.loads(text)["findings"] if one["rule"] == "post.depth"]
            limits.append({one["limit"]["value"] for one in found})
    assert limits == [{700}, {700}, set(), set()]
    # 901 lies outside the range, so the rule stops in both folders and the entries under it are equal.
    status, text = same(place, "park.high.json", "park.high.json")
    assert status == 1 and "a rule stopped" in text and text.endswith("different\n")


def test_only_the_new_rules_name_their_skips(place: Path) -> None:
    text = lox(place / "park", "judge", ".", "--map", "../map.json", "--record-skips", "--json", status=4)
    assert {one["reason"] for one in json.loads(text)["skipped"]} >= {"short ride"}
    text = lox(place / "before", "judge", ".", "--map", "../map.json", "--record-skips", "--json", status=4)
    assert not json.loads(text)["skipped"]


COUNTS = """from loxodrome.rules import Place
from kinds import Post


def carried(post: Post) -> tuple[int, Place]:
    return len(post.carries), post.place()
"""


def test_the_shapes_that_the_guide_only_describes(place: Path, tmp_path: Path) -> None:
    whole = json.loads((PARK / "map.json").read_text())
    (tmp_path / "map.json").write_text(json.dumps(whole))
    # A post that nobody measured, at the start of the frames K and L.
    whole["post"].append({"id": "new", "geometry": [0, 0]})
    (tmp_path / "gap.json").write_text(json.dumps(whole))
    names = {file.name.partition(".")[0] for file in (PARK / "lines").iterdir()}
    said: dict[str, dict[str, Any]] = {}
    for side in ("old", "new"):
        folder = tmp_path / side
        (folder / "rules").mkdir(parents=True)
        shutil.copy(PARK / "schema.toml", folder)
        (folder / "counts.py").write_text(COUNTS)
        for name in names:
            text = source((PARK / "lines" / f"{name}.{side}.txt").read_text())
            helper = "from counts import carried\n" if name == "post_carry" else ""
            (folder / "rules" / f"{name}.py").write_text(helper + text)
        for name in ("map", "gap"):
            text = lox(folder, "judge", ".", "--map", f"../{name}.json", "--record-passes", "--json", status=4)
            (tmp_path / f"{side}.{name}.json").write_text(text)
            said[name] = json.loads(text)
    shutil.copy(place / "same.py", tmp_path)
    for name, report in said.items():
        status, text = same(tmp_path, f"old.{name}.json", f"new.{name}.json")
        assert status == 0, text
        assert report["builds"].keys() == {name.replace("_", ".") for name in names}
        assert {one["rule"] for one in report["findings"]} >= report["builds"].keys() - {"frame.sunk"}
    keys = {name: {one["key"] for one in report["findings"]} for name, report in said.items()}
    # A gap in the loop takes back the finding on B. One inside the lambda does not.
    assert "frame.sunk/L@B" in keys["map"] - keys["gap"]
    assert {"frame.sunk/K", "frame.sunk/L"} <= {one["key"] for one in said["gap"]["gaps"]}
    assert any(key.startswith("frame.foot/L@B") for key in keys["gap"])


def findings(folder: Path) -> dict[str, float]:
    text = lox(folder, "judge", ".", "--map", "../map.json", "--json", status=4)
    said = json.loads(text)
    assert not said["problems"] and not said["stopped"]
    return {one["key"]: one["measured"] for one in said["findings"]}


def test_a_rewrite_that_keeps_every_digit_changes_a_verdict(place: Path) -> None:
    folder = place / "digits"
    (folder / "rules").mkdir(parents=True)
    shutil.copy(PARK / "schema.toml", folder)
    text = (place / "park" / "rules" / "frame_load.py").read_text()
    kept = '.rounded("kg")'
    assert text.count(kept) == 1
    text = text.replace(kept, "").replace("load_kg=200.4)", "load_kg=200.0)")
    text = text.replace('Weight(201, "kg")', 'Weight(401, "kg") / 2')
    (folder / "rules" / "frame_load.py").write_text(text)
    was = {key: n for key, n in findings(place / "before").items() if key.startswith("frame.load/")}
    assert was == {"frame.load/M": 201, "frame.load/O": 201, "frame.load/R": 320}
    assert findings(folder) == {
        "frame.load/L": 200.4,
        "frame.load/M": 200.5,
        "frame.load/O": 200.6,
        "frame.load/R": 320,
    }


DIGITS = '''from loxodrome.rules import AtMost, Example, Length, Measured, Result, check, draw, fails, limit, mm, rule
from kinds import Frame, Weight


@rule("frame.digits", version=1, severity="error"{old})
def digits(frame: Frame{new}) -> {gives}:
    """Show the reading."""
    return {answer}


EXAMPLES = [
    Example("Nothing", [draw(Frame, "F", [(0, 0), (2, 0)], load_kg=0.0)]),
    Example("Something", [draw(Frame, "F", [(0, 0), (2, 0)], load_kg=700.0)], fails("F", {seven}, at=(0, 0))),
]
'''


def test_the_table_of_recorded_numbers(place: Path, tmp_path: Path) -> None:
    [table] = re.findall(r"^\| Recorded \|.*\n\| --- .*\n((?:\|.*\n)+)", GUIDE.read_text(), re.M)
    rows = [[one.strip(" `") for one in row.strip("|\n").split("|")] for row in table.splitlines()]
    assert len(rows) == 4
    whole = json.loads((PARK / "map.json").read_text())
    whole["frame"] = [
        {"id": f"F{i}", "geometry": [[0, 0], [17986, 0]], "load_kg": float(row[0])} for i, row in enumerate(rows)
    ]
    (tmp_path / "map.json").write_text(json.dumps(whole))

    def readings(way: str, written: str, exact: bool = True, most: int = 0) -> dict[str, float]:
        kind, word, unit = ("Weight", "kg", 'Weight({}, "kg")') if "Weight" in written else ("Length", "mm", "mm({})")
        reading = written.replace("n", "frame.load_kg", 1)
        words = dict(old="", new="", gives="Result", answer=f"check({reading} <= max_{word})", seven=unit.format(700))
        if way == "old":
            words |= dict(gives="Measured", answer=f"Measured({reading})")
            words["old"] = f', limit=AtMost("max_{word}", {kind}, value={most}, exact={exact}, why="Show it")'
        else:
            how = "exact=True" if exact else f"round_to={unit.format(1)}"
            words["new"] = f', max_{word}: AtMost[{kind}] = limit({unit.format(most)}, {how}, why="Show it")'
        folder = tmp_path / f"{way}_{word}_{exact}"
        if not folder.exists():
            (folder / "rules").mkdir(parents=True)
            shutil.copy(PARK / "schema.toml", folder)
        (folder / "rules" / "digits.py").write_text(DIGITS.format(**words))
        return {key.removeprefix("frame.digits/"): n for key, n in findings(folder).items()}

    for i, (_, written, old, new) in enumerate(rows):
        assert readings("old", written)[f"F{i}"] == float(old), written
        assert readings("new", written)[f"F{i}"] == float(new), written
        least = "kg" if "Weight" in written else "um"
        assert readings("new", f'{written}.rounded("{least}")')[f"F{i}"] == float(old), written
    # The last row against 5 mm, rounded to whole ones: the old form comes to 6, the new one to 5.
    assert readings("old", "mm(n)", False, 5)["F3"] == 6
    assert "F3" not in readings("new", "mm(n)", False, 5)


@pytest.mark.parametrize(("kind", "unit"), [("Slope", "pct"), ("Duration", "s"), ("Speed", "m/s")])
def test_a_column_holds_only_the_kinds_of_the_last_release(tmp_path: Path, kind: str, unit: str) -> None:
    text = (PARK / "schema.toml").read_text()
    text += f'\n[kind.Chute.grade]\nholds = "{kind}"\nunit = "{unit}"\nabout = "How steep."\n'
    (tmp_path / "schema.toml").write_text(text)
    result = subprocess.run(
        [Path(sys.executable).parent / "lox", "check", ".", "--text"], cwd=tmp_path, text=True, capture_output=True
    )
    assert result.returncode and f"holds {kind}, which a column cannot do yet" in result.stderr


def fuzz(folder: Path, rule: str, status: int, rules: str = ".") -> dict[str, Any]:
    against = f"cmd:{sys.executable} before.py ../before {rules} {rule}"
    file = f"{rules}/rules/{rule.replace('.', '_')}.py"
    text = lox(folder, "--json", "fuzz", file, "--against", against, "--seed", "17", "--cases", "6", status=status)
    said: dict[str, Any] = json.loads(text)
    return said["rules"][0] if status < 2 else said


def test_fuzz_compares_with_the_old_module(place: Path) -> None:
    lox(place / "before", "compile", "rules/post_depth.py", "--out", "../park/old/post_depth.wasm")
    against = ("fuzz", "rules/post_depth.py", "--against", "old/post_depth.wasm", "--seed", "17")
    assert not json.loads(lox(place / "park", "--json", *against))["rules"][0]["faulty"]


def test_fuzz_compares_with_the_old_folder(place: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", f"{Path(sys.executable).parent}:{Path('/usr/bin')}:/bin")
    # The old folder is judged anew for each map. That may take any time here.
    monkeypatch.setenv("PYTHONPATH", clock_from(tmp_path, "never"))
    said = fuzz(place / "park", "chute.run", 0)
    assert said["checks"]["against"] == 6 and not said["faulty"]
    file = place / "park" / "rules" / "post_depth.py"
    right = file.read_text()
    try:
        file.write_text(right.replace("mm(600)", "mm(601)"))
        fuzz(place / "park", "post.depth", 1)
    finally:
        file.write_text(right)


def test_fuzz_sees_a_trial_a_package_and_an_old_rule_that_stopped(
    place: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", f"{Path(sys.executable).parent}:{Path('/usr/bin')}:/bin")
    # The old folder is judged anew for each map. That may take any time here.
    monkeypatch.setenv("PYTHONPATH", clock_from(tmp_path, "never"))
    trial = ("version=1", "version=1, trial=True")

    def lay(name: str, rules: str, *edits: tuple[str, str], old: str = "", new: str = "") -> Path:
        """One rule in the old folder and in the new one, with the same edits in both and a line of its own in each."""
        for side, line in (("before", old), ("park", new)):
            folder = tmp_path / name / side / rules
            (folder / "rules").mkdir(parents=True)
            shutil.copy(PARK / "schema.toml", folder)
            text = (place / side / "rules" / "post_depth.py").read_text()
            for was, now in (*edits, ("    return ", f"{line}    return ")):
                assert was in text
                text = text.replace(was, now, 1)
            (folder / "rules" / "post_depth.py").write_text(text)
        shutil.copy(place / "park" / "before.py", tmp_path / name / "park")
        return tmp_path / name / "park"

    # The examples end at 600 mm, so both load. The old one stops at a deeper post.
    twice = "    if post.depth > mm(600):\n        emit(post, Measured(post.depth))\n        emit(post, Measured(post.depth))\n"
    words = ("from loxodrome.rules import ", "from loxodrome.rules import Skip, emit, ")
    jobs = [
        (lay("trial", ".", trial), 0, "."),
        (lay("wrong", ".", trial, words, new='    if post.depth < mm(599):\n        return Skip("low")\n'), 1, "."),
        (lay("package", "yard", ("from kinds", "from yard.kinds")), 0, "yard"),
        (lay("stopped", ".", trial, words, old=twice), 2, "."),
    ]
    with ThreadPoolExecutor(2) as pool:
        said = list(pool.map(lambda job: fuzz(job[0], "post.depth", job[1], job[2]), jobs))
    assert said[0]["checks"]["against"] == said[2]["checks"]["against"] == 6
    assert said[1]["failure"]["check"] == "against"
    assert "the old post.depth stopped" in json.dumps(said[3])


# The file, what stands there and what somebody writes in its place, in the order of the table in the guide.
WRONG = [
    ("chute_run", "start <= max_start_mm, end", "start <= max_start_mm and end"),
    ("chute_run", ", end <= max_end_mm)", ")"),
    ("chute_rope", "m(10), round_to=m(1), ", "m(10), "),
    ("chute_rope", "m(10), ", "10, "),
    ("chute_rope", "round_to=m(1)", "round_to=mm(1)"),
    ("chute_rope", "m(10), round_to=m(1)", "mm(10000), round_to=mm(1)"),
    ("chute_grade", "limit(500, ", "limit(mm(500), "),
    ("chute_run", '": mm(450)', '": 450'),
    ("chute_run", "setting(mm(1000)", "limit(mm(1000), round_to=mm(1)"),
    ("chute_run", "setting(mm(1000)", "setting(mm(1000), round_to=mm(1)"),
    ("chute_run", "if chute.length() < min_run_mm", "if chute.geometry.height_at(chute.end()) <= max_end_mm"),
    ("chute_rope", "<= max_rope_m", ">= max_rope_m"),
    (
        "chute_rope",
        'severity="warning"',
        'severity="warning", limit=AtMost("max_rope_m", Length, value=10, why="Sags")',
    ),
    ("post_load", "limit()", 'limit(2, why="Two frames")'),
    ("chute_rope", "check(chute.length() <= max_rope_m)", "Measured(chute.length())"),
    ("chute_run", 'Skip("short ride")', "Measured.nothing()"),
    ("chute_run", 'Skip("short ride")', "Pass()"),
    ("chute_run", 'Skip("short ride")', "Skip()"),
    ("post_room", "Done()", 'Skip("no frame")'),
    ("post_room", "emit(", "_send("),
    ("post_room", "at=frame.nearest(post.place()))", "at=frame.nearest(post.place())).show(end=post.place())"),
    ("chute_rope", "return check(chute", "distance = chute.length()\n    return check(chute"),
    ("frame_ends", "most: AtMost[int]", "most: int"),
    ("frame_ends", "max_posts)\n", "most=max_posts)\n"),
    ("frame_ends", "most: AtMost[int])", "most: AtMost[int], more: int = 0)"),
    ("frame_ends", "return _posts(", "return posts("),
    (
        "frame_ends",
        "    return check(",
        '    if not near(Post, end, meters(1)):\n        return Skip("no post")\n    return check(',
    ),
    ("chute_wet", 'Gap("cannot_measure"', "Gap(WHY"),
    ("chute_rope", "limit(m(10)", "limit(MOST"),
    ("post_pair", "return check", "emit(other, check(distance(post, other) >= min_apart_mm))\n    return check"),
    ("post_pair", "within=m(2))", "within=m(2)), reach=m(2)"),
    ("post_pair", "within=m(2))", "within=m(1))"),
    ("chute_rope", "AtMost[Length]", "Length"),
    ("chute_rope", "limit(m(10)", "limit(value=m(10)"),
    ("chute_run", 'limits={"max_end_mm": mm(450)}', "max_end_mm=mm(450)"),
    ("chute_run", "< min_run_mm", '< setting("min_run_mm", Length)'),
    ("chute_rope", ', severity="warning"', ""),
    ("post_pair", "within=m(2))", "within=2)"),
    ("chute_rope", 'fails("C", meters(11)', 'fails("C", 11'),
    ("permit_signed", 'fails("P", "not signed")', 'fails("P", 1)'),
    ("permit_signed", 'fails("P", "not signed")', 'fails("P", "not signed").breaking("max_unsigned")'),
    ("permit_signed", "-> Result", "-> Measured"),
]


SEND = """

def _send(frame: Frame, answer: Callable[[], Checked]) -> None:
    emit(frame, answer)
"""


def test_the_refusals_in_the_guide_are_the_words_of_lox_check(place: Path, tmp_path: Path) -> None:
    [table] = re.findall(r"^\| You wrote \|.*\n\| --- .*\n((?:\|.*\n)+)", GUIDE.read_text(), re.M)
    said = [row.split(" | ")[1].strip("`").strip() for row in table.splitlines()]
    # A word at either end can have its own backticks, inside three of them.
    said = [one if one.count("`") % 2 == 0 else f"`{one}" for one in said]
    assert len(said) == len(WRONG)

    def check(at: int) -> str:
        name, right, wrong = WRONG[at]
        folder = tmp_path / str(at)
        (folder / "rules").mkdir(parents=True)
        shutil.copy(PARK / "schema.toml", folder)
        if name == "post_load":
            shutil.copy(place / "park" / "rules" / "post_load.toml", folder / "rules")
        _, _, rest = (place / "park" / "rules" / f"{name}.py").read_text().partition("\n\n\n@rule")
        if right == "emit(":
            rest = rest.replace(right, "_send(") + SEND
        else:
            assert rest.count(right) == 1, (name, right)
            rest = rest.replace(right, wrong)
        (folder / "rules" / f"{name}.py").write_text(source("@rule" + rest))
        return " ".join(lox(folder, "--text", "check", ".", status=1).split())

    with ThreadPoolExecutor(2) as pool:
        for want, got in zip(said, pool.map(check, range(len(WRONG))), strict=True):
            assert want in got


# A length that two files share: the file it stands in, how the two rules are written, and which of them are refused.
SHARED = [
    ("mm(10 / 7)", "rules.a", "old old", ""),
    ("mm(10 / 7)", "rules.a", "new old", "a b"),
    ("mm(10 / 7)", "rules.a", "new new", "a b"),
    ("mm(10 / 7)", "sizes", "new old", "a"),
    ('Length(1429, "um")', "rules.a", "new old", ""),
    ('Length(1429, "um")', "rules.a", "old new", ""),
    ('Length(1429, "um")', "rules.a", "new new", ""),
]
SHARES = """from loxodrome.rules import AtLeast, Example, Length, Measured, Result, check, draw, fails, limit, mm, rule
from kinds import Post
{step}

@rule("post.{name}", version=1, severity="error"{old})
def judge(post: Post{new}) -> {gives}:
    \"\"\"Is it deeper than a step?\"\"\"
    return {answer}


EXAMPLES = [
    Example("Deep", [draw(Post, "P", [(0, 0)], depth=Length(1429, "um"))]),
    Example("Low", [draw(Post, "P", [(0, 0)], depth=Length(1428, "um"))], fails("P", um(-1), at=(0, 0))),
]
"""


@pytest.mark.parametrize(("made", "file", "forms", "refused"), SHARED)
def test_a_length_that_old_and_new_rules_share(tmp_path: Path, made: str, file: str, forms: str, refused: str) -> None:
    (tmp_path / "rules").mkdir()
    shutil.copy(PARK / "schema.toml", tmp_path)
    if file == "sizes":
        (tmp_path / "sizes.py").write_text(f"from loxodrome.rules import Length, mm\n\nSTEP = {made}\n")
    for name, form in zip("ab", forms.split(), strict=True):
        step = f"\nSTEP = {made}\n" if file == f"rules.{name}" else f"from {file} import STEP\n"
        words = dict(old="", new=', least_um: AtLeast[Length] = limit(um(0), exact=True, why="A step")', gives="Result")
        words["answer"] = "check(post.depth - STEP >= least_um)"
        if form == "old":
            words = dict(old=', limit=AtLeast("least_um", Length, value=0, exact=True, why="A step")', new="")
            words |= dict(gives="Measured", answer="Measured(post.depth - STEP)")
        text = SHARES.format(step=step, name=name, **words).replace(" rule\n", " rule, um\n", 1)
        (tmp_path / "rules" / f"{name}.py").write_text(text)
    said = lox(tmp_path, "--text", "check", ".", status=1 if refused else 0)
    for name in "ab":
        bad = f"FAILS rules/{name}.py" in said or f"FAILS post.{name}" in said
        assert bad == (name in refused.split()), said
    # An old rule names the other file. A new one refuses the number wherever it stands.
    assert ("This value comes from the file of a rule that returns Result" in said) == (
        "b" in refused and forms == "new old"
    )
    assert ("Rules that return Measured round this value" in said) == bool(refused)


HEIGHTS = [
    ("top.above_datum() <= max_top_mm", "AtMost[Length]", ""),
    ("chute.geometry.height_at(chute.start()) <= max_top_mm", "AtMost[Length]", ""),
    ("top * 2 <= max_top_mm", "AtMost[Height]", "Subtract two heights for a fall"),
    ("top + top <= max_top_mm", "AtMost[Height]", "Subtract two heights for a fall"),
    ("top <= max_top_mm", "AtMost[Length]", "Subtract two heights for a fall"),
]


@pytest.mark.parametrize(("reading", "limit", "says"), HEIGHTS)
def test_a_height_and_a_length(tmp_path: Path, reading: str, limit: str, says: str) -> None:
    code, examples = pairs()["chute_drop"][1], (PARK / "examples" / "chute_drop.txt").read_text()
    code = code.replace("top <= max_top_mm", reading).replace("max_top_mm: AtMost[Height]", f"max_top_mm: {limit}")
    (tmp_path / "rules").mkdir()
    shutil.copy(PARK / "schema.toml", tmp_path)
    (tmp_path / "rules" / "chute_drop.py").write_text(source(code + examples))
    assert says in " ".join(lox(tmp_path, "--text", "check", ".", status=1 if says else 0).split())


def test_a_profile_sets_a_height_like_the_length_before(place: Path, tmp_path: Path) -> None:
    said = []
    (tmp_path / "low.toml").write_text('["chute.drop"]\nversion = 1\nwhy = "A lower crane"\nmax_top_mm = 1499\n')
    for side in ("before", "park"):
        folder = tmp_path / side
        (folder / "rules").mkdir(parents=True)
        shutil.copy(PARK / "schema.toml", folder)
        text = (place / side / "rules" / "chute_drop.py").read_text()
        ranged = {
            "value=2000": "value=2000, range=(1000, 3000)",
            "mm(2000), ": "mm(2000), range=(mm(1000), mm(3000)), ",
        }
        for was, now in ranged.items():
            text = text.replace(was, now)
        (folder / "rules" / "chute_drop.py").write_text(text)
        profile = (str(place / "map.json"), "--profile", "../low.toml", "--record-passes", "--json")
        said.append(json.loads(lox(folder, "judge", ".", "--map", *profile, status=4)))
    assert said[0]["findings"] == said[1]["findings"] and said[0]["passed"] == said[1]["passed"]
    assert {one["key"][-1] for one in said[1]["findings"]} == set("bcfg")
