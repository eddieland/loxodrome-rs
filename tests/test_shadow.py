"""Compare reports of the park, then whole folders with the command."""

import json
import os
import shutil
import subprocess
import sys
from html import escape
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules import command, shadow
from loxodrome.rules.shadow.compare import compare

KEY = "post.near/B/P"
POST = dict(
    key=KEY,
    rule="post.near",
    version=1,
    subjects=["B", "P"],
    measured=1493,
    unit="mm",
    limit=dict(name="max_gap_mm", value=500),
    severity="error",
)
GAP = dict(key=KEY, rule="post.near", subjects=["B", "P"], reason="missing_value", about="age_group")


def test_repeated_links_need_just_as_many_passes() -> None:
    before = dict(findings=[POST, POST])
    [row] = compare(before, dict(passed=[KEY, KEY]))["changes"]
    assert row["change"] == "gone" and row["active"][0]["count"] == 2
    for after in ({}, dict(passed=[KEY]), dict(passed=[KEY, KEY, KEY]), dict(tried=dict(passed=[KEY, KEY]))):
        result = compare(before, after)
        assert result["incomplete"] and result["changes"][0]["change"] == "unclear"


def test_compare_observations_as_a_multiset() -> None:
    other = dict(POST, measured=995)
    before = dict(findings=[POST, other])
    [row] = compare(before, dict(findings=[other, dict(POST, version=2)]))["changes"]
    assert row["change"] == "same"
    [row] = compare(before, dict(findings=[POST, POST]))["changes"]
    assert row["change"] == "unclear"
    [row] = compare(dict(findings=[POST, POST]), dict(findings=[other, other]))["changes"]
    assert row["change"] == "changed" and row["candidate"][0]["measured"] == 995
    assert row["candidate"][0]["count"] == 2


def test_literal_decisions_and_escaped_keys() -> None:
    decision = dict(key="chute.survey/C%2F", rule="chute.survey", reason="survey missing", no_place=True, at=None)
    before = dict(findings=[decision], passed=["chute.survey/C/"])
    after = dict(findings=[dict(decision, reason="survey overdue"), dict(decision, key="chute.survey/C/")])
    changes = compare(before, after)["changes"]
    assert [(row["key"], row["change"]) for row in changes] == [
        ("chute.survey/C%2F", "changed"),
        ("chute.survey/C/", "new"),
    ]
    assert changes[0]["candidate"][0]["reason"] == "survey overdue"


def test_no_verdict_never_proves_a_pass() -> None:
    before = dict(findings=[POST])
    cases: dict[str, dict[str, Any]] = {
        "gap": dict(gaps=[GAP]),
        "stopped": dict(stopped=[dict(rule="post.near", why="budget")]),
        "skipped": dict(skipped=[dict(GAP, reason="not due")]),
    }
    for change, after in cases.items():
        result = compare(before, after)
        assert result["incomplete"] and result["changes"][0]["change"] == change
    for evidence in (
        dict(gaps=[GAP]),
        dict(missing_tables={"post": ["post.near"]}),
        dict(unmeasured=["post.near"]),
        dict(tried=dict(not_in_data={"age_group": 2})),
        dict(tried=dict(stopped=[dict(rule=None, why="build")])),
    ):
        assert compare(evidence, evidence)["incomplete"]
    assert compare(dict(passed=[KEY]), dict(gaps=[GAP]))["changes"][0]["change"] == "gap"


def test_refusal_does_not_turn_one_side_into_new_findings() -> None:
    result = compare(dict(problems=[dict(fatal=True)]), dict(findings=[POST]))
    assert result["incomplete"] and not result["changes"]


def test_active_exit_and_one_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "park.json"
    seen: list[bytes] = []

    def judge(folder: Path, other: Path, snapshot: Path) -> dict[str, Any]:
        seen.append(snapshot.read_bytes())
        source.write_bytes(b"changed")
        if folder == Path("park"):
            return dict(cli=dict(exit=0, problems=[]), findings=[], gaps=[], stopped=[], passed=[KEY])
        return dict(
            cli=dict(exit=1, problems=[]),
            findings=[POST],
            gaps=[GAP],
            stopped=[dict(rule="post.clear", why="budget")],
            missing_tables=dict(net=["post.near"]),
        )

    monkeypatch.setattr(shadow, "judge", judge)
    source.write_bytes(b"survey")
    assert command.run(["shadow", "park", "candidate", "--map", str(source)], "text", "--text") == 0
    text = capsys.readouterr().out
    assert seen == [b"survey", b"survey"]
    for evidence in (
        "Comparison incomplete",
        "candidate stopped post.clear",
        "missing_tables",
        "net",
        KEY,
        "missing_value",
        "1493 mm",
    ):
        assert evidence in text


def test_offline_comparison_escapes_the_evidence_and_prints_coverage() -> None:
    from loxodrome.rules.shadow.display import WORDS
    from loxodrome.rules.shadow.page import page

    key = "post.near/<script>/P"
    report = dict(
        cli=dict(exit=4),
        findings=[dict(POST, key=key)],
        gaps=[],
        stopped=[],
        builds={"post.near": dict(version=1, module="123abc")},
    )
    candidate = dict(report, findings=[], gaps=[dict(GAP, key=key)], missing_tables={"net": ["post.near"]})
    result = dict(compare(report, candidate), active=report, candidate=candidate, map_digest="abc123")
    html = page(result, "park & path", 4)
    assert "Content-Security-Policy" in html and "<script" not in html
    for text in (
        "&lt;script&gt;",
        "park &amp; path",
        "1493 mm",
        "missing_value",
        "missing_tables",
        "123abc",
        "Comparison incomplete",
        "in or beside the other folder",
        escape(WORDS),
    ):
        assert text in html


def test_offline_output_cannot_replace_the_map(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "park.json"
    source.write_text("{}")
    args = ["shadow", "park", "candidate", "--map", str(source), "--html", str(source)]
    assert command.run(args, "text", "--text") == 2
    assert "separate" in capsys.readouterr().err and source.read_text() == "{}"


def test_a_stop_covers_the_whole_key_even_with_different_readings() -> None:
    before = dict(findings=[POST, dict(POST, measured=995)])
    stop = dict(rule="post.near", why="budget")
    [row] = compare(before, dict(stopped=[stop]))["changes"]
    assert row["change"] == "stopped"
    assert row["candidate"] == [dict(stop, state="stopped")]


def test_changed_evidence_is_visible_when_readings_match() -> None:
    from loxodrome.rules.shadow.display import lines

    active = dict(cli=dict(exit=4), findings=[POST], gaps=[], stopped=[])
    candidate = dict(active, findings=[dict(POST, severity="warning")])
    result = dict(compare(active, candidate), active=active, candidate=candidate, map_digest="abc")
    text = "\n".join(lines(result, 4))
    assert "changed" in text and "warning" in text and "error" in text


def test_offline_output_cannot_replace_candidate_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "park.json"
    source.write_text("{}")
    settings = tmp_path / "candidate/rules/post_near.toml"
    settings.parent.mkdir(parents=True)
    settings.write_text("max_gap_mm = 500")
    monkeypatch.chdir(tmp_path)
    empty = dict(cli=dict(exit=0, problems=[]), builds={}, findings=[], stopped=[], gaps=[])
    monkeypatch.setattr(shadow, "judge", lambda *args: empty)
    args = ["shadow", "park", "candidate", "--map", str(source), "--html", str(settings)]
    assert command.run(args, "text", "--text") == 2
    assert "separate" in capsys.readouterr().err and settings.read_text() == "max_gap_mm = 500"


TWO = dict(POST, limit=dict(POST["limit"], alternatives=["max_posts"]))


def test_a_second_broken_limit_is_never_the_same_unseen() -> None:
    from loxodrome.rules.shadow.display import label_for

    builds = [{"post.near": dict(version=1, module=module)} for module in ("a1", "b2")]
    active, candidate = (dict(findings=[TWO], builds=one) for one in builds)
    result = compare(active, candidate)
    [row] = result["changes"]
    assert row["change"] == "unclear" and result["incomplete"]
    assert "max_posts" in label_for(row["candidate"])
    # The same module asks the same of the same map, unless a measurement of the folder differs.
    assert compare(active, active)["changes"][0]["change"] == "same"
    assert compare(active, active, measures=False)["changes"][0]["change"] == "unclear"


def test_a_rejected_row_reads_as_judge_says_it() -> None:
    from loxodrome.rules.shadow.display import label_for

    said = "post row 2 was left out. It has null for id. Expected a text id."
    row = dict(rule="schema.invalid_id", measured=0, unit="values", limit=dict(name="required", value=1), detail=said)
    assert label_for([dict(row, state="finding", count=1)]) == said


@pytest.mark.parametrize("ask", [["shadow", "--help"], ["help", "shadow"]])
def test_help_explains_each_word(ask: list[str]) -> None:
    text = lox(*ask)
    for word in ("new", "changed", "same", "gone", "gap", "skipped", "stopped", "unclear", "incomplete"):
        assert f"\n  {word} " in text, word


def test_the_page_has_one_option() -> None:
    assert "Unknown option --out" in lox("shadow", "a", "b", "--map", "m", "--out", "x", "--text", status=2)


def lox(*args: str, status: int = 0, folder: Path | None = None, **env: str) -> str:
    """What the command prints on both streams."""
    command = [str(Path(sys.executable).with_name("lox")), *args]
    done = subprocess.run(
        command, cwd=folder, env={**os.environ, **env}, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
    )
    assert done.returncode == status, done.stdout
    assert "Traceback" not in done.stdout
    return done.stdout


def shadow_json(*args: str, status: int = 4, folder: Path) -> dict[str, Any]:
    """The comparison, which is the one line of JSON, and the page beside it."""
    files = ("--map", "map.json", "--html", "page.html")
    text = lox("shadow", *args, *files, "--json", status=status, folder=folder)
    return dict(json.loads(next(line for line in text.splitlines() if line.startswith("{"))))


@pytest.fixture
def park(tmp_path: Path) -> Path:
    """The playground of the examples as a package, with the map beside it."""
    shutil.copytree("example/playground", tmp_path / "example/playground", ignore=shutil.ignore_patterns("kinds.*"))
    shutil.copy("example/data/playground.json", tmp_path / "map.json")
    return tmp_path


def changes(result: dict[str, Any]) -> set[str]:
    return {row["change"] for row in result["changes"]}


def rename(folder: Path, old: str, new: str) -> None:
    for file in [*folder.glob("rules/*.py"), *folder.glob("*.py")]:
        file.write_text(file.read_text().replace(old, new))


def test_a_copy_of_a_package_under_a_parent_of_its_own(park: Path) -> None:
    shutil.copytree(park / "example", park / "two/example")
    (park / "two/map.json").write_bytes((park / "map.json").read_bytes())
    both = ["example/playground", "two/example/playground"]
    assert changes(shadow_json(*both, folder=park)) == {"same", "gap"}
    # Each runs its own helper, also from a folder that does not hold both.
    words = park / "two/example/playground/words.py"
    third = "    if swing.seats == 3:\n        return swing.length() / 6\n"
    words.write_text(words.read_text().replace("    return swing", third + "    return swing"))
    result = shadow_json("../example/playground", "example/playground", folder=park / "two")
    assert changes(result) == {"changed", "gap"} and not result["candidate"]["stopped"]


def test_a_copy_beside_the_original_never_runs_its_files(park: Path) -> None:
    beside = park / "example/candidate"
    shutil.copytree(park / "example/playground", beside)
    both = ["shadow", "example/playground", "example/candidate", "--map", "map.json"]
    text = lox(*both, status=2, folder=park)
    assert (
        "example/candidate imports example.playground.kinds, which is not its own. Each side runs its own package"
        in text
    )
    rename(beside, "example.playground", "example.candidate")
    assert changes(shadow_json("example/playground", "example/candidate", folder=park)) == {"same", "gap"}


def test_python_cannot_take_a_side_from_an_installed_project(park: Path) -> None:
    shutil.copytree(park / "example", park / "two/example")
    (park / "example/__init__.py").touch()
    both = ["shadow", "example/playground", "two/example/playground", "--map", "map.json"]
    text = lox(*both, status=2, folder=park, PYTHONPATH=str(park))
    assert "two/example/playground: Python took example.playground" in text and "__init__.py" in text


def yard(root: Path, name: str, helper: str) -> Path:
    """A package whose examples take a depth from `helper`. Its compiled rule is the same whatever that says."""
    folder = root / name.replace(".", "/")
    (folder / "rules").mkdir(parents=True)
    (folder / "schema.toml").write_text(POSTS)
    rule = SIZE.replace("from kinds", f"from {helper} import deep\nfrom {name}.kinds")
    (folder / "rules/post_size.py").write_text(rule.replace("post(500, 300)", "post(500, deep())"))
    post = dict(id="A", geometry=[0, 0], height_mm=600, depth_mm=100)
    Path("map.json").write_text(json.dumps(dict(crs="OGC:CRS84", post=[post])))
    return folder


def draws(folder: Path) -> None:
    """A module with the depth, typed as an installed package is."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "draws.py").write_text('"""A depth."""\n\n\ndef deep() -> int:\n    """In mm."""\n    return 300\n')
    (folder / "py.typed").touch()


def side_by_side(active: str, candidate: str, status: int = 4, path: str = "") -> str:
    return lox("shadow", active, candidate, "--map", "map.json", "--text", status=status, PYTHONPATH=path)


SAME = "same  post.size/A"


@pytest.fixture
def here(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_a_helper_on_the_path_is_the_environment_of_both(here: Path) -> None:
    """It lies in the tree of the other side, and lox judge takes it there too."""
    yard(here, "yard", "kit.draws")
    yard(here / "new", "yard", "kit.draws")
    draws(here / "new/kit")
    path = str(here / "new")
    lox("judge", "yard", "--map", "map.json", status=4, PYTHONPATH=path)
    assert SAME in side_by_side("yard", "new/yard", path=path)


@pytest.mark.parametrize("installed", ["site-packages", "one"])
def test_an_installed_copy_never_fills_a_gap_in_the_own_package(here: Path, installed: str) -> None:
    for side in ("one", "two"):
        draws(yard(here / side, "yard", "yard.draws"))
    if installed != "one":
        shutil.copytree(here / "one/yard", here / installed / "yard")
    path = str(here / installed)
    assert SAME in side_by_side("one/yard", "two/yard", path=path)
    (here / "two/yard/draws.py").unlink()
    text = side_by_side("one/yard", "two/yard", 2, path=path)
    assert "two/yard: Python took yard.draws from another folder" in text


def test_what_python_loads_from_an_environment_in_the_tree_is_of_no_side(here: Path) -> None:
    for side in (here, here / "new"):
        draws(yard(side, "yard", "yard.draws"))
    packages = here / ".venv/lib/site-packages"
    packages.mkdir(parents=True)
    # Python imports this by itself, as an overlay of uv does with packages of the environment below it.
    (packages / "sitecustomize.py").write_text("import extra\n")
    (packages / "extra.py").touch()
    assert SAME in side_by_side("yard", "new/yard", path=str(packages))


def test_both_sides_can_share_a_helper_but_not_the_package_of_the_other(here: Path) -> None:
    draws(here / "base/kit")
    draws(yard(here, "base.park", "base.kit.draws"))
    trial = yard(here, "base.trial", "base.kit.draws")
    assert SAME in side_by_side("base/park", "base/trial")
    # Only the import of the kinds was renamed. What the helper of the active side says is not news.
    rename(trial, "base.kit", "base.park")
    text = side_by_side("base/park", "base/trial", 2)
    assert "base/trial: Python took base.park.draws from another folder" in text


def test_each_side_names_the_modules_that_it_runs_from_outside(here: Path) -> None:
    """Both still import the helper of the original, so an edit in their own copy never runs."""
    draws(here / "park")
    for side in ("v1", "v2"):
        draws(yard(here, side, "park.draws"))
    (here / "v2/draws.py").write_text("def deep() -> int:\n    return 400\n")
    text = side_by_side("v1", "v2")
    assert (
        SAME in text and "\n  active also runs park.draws\n" in text and "\n  candidate also runs park.draws\n" in text
    )
    result = shadow_json("v1", "v2", folder=here)
    assert [result[role]["also_runs"] for role in ("active", "candidate")] == [["park.draws"]] * 2
    assert "candidate also runs park.draws" in (here / "page.html").read_text()
    # One that takes nothing from there says nothing.
    rename(here / "v2", "park.draws", "v2.draws")
    assert "candidate also runs" not in side_by_side("v1", "v2")


def test_a_side_can_lie_in_the_package_of_the_other(here: Path) -> None:
    draws(yard(here, "park", "park.draws"))
    trial = yard(here, "park.trial", "park.trial.draws")
    draws(trial)
    (here / "park/__init__.py").write_text('"""A park."""\n')
    lox("judge", "park/trial", "--map", "map.json", status=4)
    text = side_by_side("park", "park/trial")
    assert SAME in text and "candidate also runs park\n" in text
    # Only what Python runs by itself is exempt.
    rename(trial, "park.trial.draws", "park.draws")
    assert "park/trial: Python took park.draws" in side_by_side("park", "park/trial", 2)


def test_a_candidate_that_does_not_load_shows_no_path_of_the_machine(park: Path) -> None:
    shutil.copytree(park / "example", park / "two/example")
    words = park / "two/example/playground/words.py"
    both = ["example/playground", "two/example/playground"]
    for line in ("LEFT = [1][2]", "LEFT = open(__file__ + '.no')", "import json; LEFT = json.loads('')"):
        before = words.read_text()
        words.write_text(f"{before}\n{line}\n")
        result = shadow_json(*both, folder=park)
        words.write_text(before)
        [stop] = result["candidate"]["stopped"]
        assert "does not load" in stop["why"]
        for text in (json.dumps(result), (park / "page.html").read_text()):
            for place in (park, sys.prefix, sys.base_prefix):
                assert f"{place}/" not in text
    (park / "map.json").write_text("{")
    result = shadow_json(*both, status=3, folder=park)
    assert "lox_shadow_" not in json.dumps(result) + (park / "page.html").read_text()


POSTS = """crs = "OGC:CRS84"
name = "park"
version = 1
kind.Post.about = "A post."
kind.Post.geometry = { holds = "point", required = true, about = "Where it stands." }
kind.Post.height_mm = { holds = "whole number", required = true, about = "Above the ground." }
kind.Post.depth_mm = { holds = "whole number", required = true, about = "Below the ground." }
"""
SIZE = '''from kinds import Post
from loxodrome.rules import AtMost, Drawn, Example, Length, Result, check, draw, fails, limit, mm, rule


@rule("post.size", version=1, severity="error")
def post_size(
    post: Post,
    max_height_mm: AtMost[Length] = limit(mm(500), round_to=mm(1), why="Reach"),
    max_depth_mm: AtMost[Length] = limit(mm(300), round_to=mm(1), why="Rock"),
) -> Result:
    """A post is neither too high nor too deep."""
    return check(mm(post.height_mm) <= max_height_mm, mm(post.depth_mm) <= max_depth_mm)


def post(height: int, depth: int) -> Drawn:
    """A post of an example."""
    return draw(Post, "P", [(0, 0)], height_mm=height, depth_mm=depth)


EXAMPLES = [
    Example("At both limits", [post(500, 300)]),
    Example("Too high", [post(501, 300)], fails("P", mm(501), at=(0, 0)).breaking("max_height_mm")),
    Example("Too deep", [post(500, 301)], fails("P", mm(301), at=(0, 0)).breaking("max_depth_mm")),
]
'''


def test_the_second_limit_of_a_candidate_can_be_lower(tmp_path: Path) -> None:
    for name, source in dict(park=SIZE, copy=SIZE, lower=SIZE.replace("30", "20")).items():
        (tmp_path / name / "rules").mkdir(parents=True)
        (tmp_path / name / "schema.toml").write_text(POSTS)
        (tmp_path / name / "rules/post_size.py").write_text(source)
    posts = [dict(id="A", geometry=[0, 0], height_mm=600, depth_mm=400), dict(geometry=[0, 0])]
    (tmp_path / "map.json").write_text(json.dumps(dict(crs="OGC:CRS84", post=posts)))
    assert changes(shadow_json("park", "copy", folder=tmp_path)) == {"same"}
    result = shadow_json("park", "lower", folder=tmp_path)
    assert {row["key"]: row["change"] for row in result["changes"]} == {
        "post.size/A": "unclear",
        "schema.invalid_id/post/2@id": "same",
    }
    page = (tmp_path / "page.html").read_text()
    assert "maybe also max_depth_mm, reading not in the report" in page and "post row 2 was left out" in page


@pytest.mark.parametrize("sides", [("earth", "flat"), ("flat", "earth"), ("flat", "flat")])
def test_a_flat_schema_is_refused_as_judge_does(here: Path, sides: tuple[str, str]) -> None:
    flat = POSTS.replace('"OGC:CRS84"', '{ flat = "mower", resolution = "1 mm" }')
    for name, schema in (("earth", POSTS), ("flat", flat)):
        (here / name / "rules").mkdir(parents=True)
        (here / name / "schema.toml").write_text(schema)
        (here / name / "rules/post_size.py").write_text(SIZE)
    (here / "map.json").write_text('{"crs":"OGC:CRS84","post":[]}')
    said = (
        'The schema park uses the flat frame "mower". Flat maps are not built yet. Use a schema with crs = "OGC:CRS84"'
    )
    assert said in lox("judge", ".", "--map", "../map.json", status=2, folder=here / "flat")
    last = side_by_side(*sides, 2).splitlines()[-1]
    assert last.startswith("lox: flat: ") and last.endswith(said)
