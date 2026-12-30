"""Search the compiled dependencies and the words of invented rules separately."""

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules.find import words
from loxodrome.rules.fuzz.builds import _module

LOX = Path(".venv/bin/lox").resolve()
PARK = Path("tests/park")
PLAY = Path("example/playground")


def find(folder: Path, *args: str, status: int = 0) -> str:
    p = subprocess.run([LOX, "find", folder, *args], capture_output=True, text=True)
    assert p.returncode == status, p.stdout + p.stderr
    if status:
        assert not p.stdout and "Traceback" not in p.stderr
        return p.stderr
    return p.stdout


def hits(folder: Path, *args: str) -> dict[str, Any]:
    result = json.loads(find(folder, *args, "--json"))
    assert result["format"] == 1
    return {r["id"]: r for r in result["rules"]}


def test_first_search_distinguishes_an_empty_folder(tmp_path: Path) -> None:
    shutil.copy(PLAY / "schema.toml", tmp_path)
    (tmp_path / "rules").mkdir()
    for query in (["Swing.seats"], ["--words", "gate"]):
        assert "No rules to search" in find(tmp_path, *query)
        assert hits(tmp_path, *query) == {}
    assert "Swing.seats" in find(tmp_path, "--unused")
    assert "No matches." in find(PLAY, "--words", "turnstile")
    assert "No other rules" in find(PLAY, "--like", "swing_room.py")


@pytest.fixture
def compiled(tmp_path: Path) -> Path:
    (tmp_path / "rules").mkdir()
    (tmp_path / "measures").mkdir()
    for file in ("schema.toml", "measures/park-measures.wasm"):
        shutil.copyfile(PARK / file, tmp_path / file)
    for name in ("post_load", "post_near", "post_room", "chute_drops", "net_tested", "chute_run", "frame_posts"):
        (tmp_path / "rules" / (name + ".wasm")).write_bytes(_module(PARK / "rules" / (name + ".py")))
    return tmp_path


@pytest.fixture
def invented(tmp_path: Path) -> Path:
    rules = tmp_path / "rules"
    rules.mkdir()
    (tmp_path / "schema.toml").write_text(
        (PARK / "schema.toml").read_text()
        + """
[kind.Corner.rank]
holds = "whole number"
about = "Priority on a repair list."

[kind.Post.rank]
holds = "whole number"
about = "The order of the posts."
"""
    )
    (tmp_path / "words.py").write_text("""from kinds import Frame

def priority(frame: Frame) -> int:
    where = frame.corner
    if where is None:
        return 0
    return where.rank
""")
    (rules / "repair.py").write_text('''from loxodrome.rules import AtMost, Measured, Example, draw, fails, rule
from kinds import Corner, Post, Slide
from words import priority

@rule("post.repair",version=1,limit=AtMost("most"))
def repair(post: Post) -> Measured:
    """How many repairs can wait?"""
    total = 0
    if post.rank > 1:
        for frame in post.carries:
            total += priority(frame)
    return Measured(total)

EXAMPLES = [
    Example("No repairs", [draw(Post, "P", [(0,0)], rank=1)]),
    Example("Five repairs", [
        draw(Post, "P", [(0,0)], rank=3),
        draw(Slide, "S", [(0,0),(2,1)], posts=["P"], corner="W"),
        draw(Corner, "W", rank=5),
    ], fails("P", 5, at=(0,0))),
]
''')
    (rules / "decoy.py").write_text('''from loxodrome.rules import AtMost, Measured, rule
from kinds import Post

@rule("post.decoy",version=1,limit=AtMost("most"))
def decoy(post: Post) -> Measured:
    """Ignore Corner.rank and Post.rank. Count posts."""
    return Measured(1)
''')
    for file in rules.glob("*.py"):
        file.with_suffix(".toml").write_text('severity = "error"\nmost = 4\nwhy = "One crew per quadrant"\n')
    return tmp_path


def test_helper_and_branch(invented: Path) -> None:
    result = hits(invented, "Corner.rank")
    assert list(result) == ["post.repair"]
    [match] = result["post.repair"]["matches"]
    assert match["when"] == "branch" and match["path"] == ["Post", "carries", "corner", "rank"]
    assert match["file"] == str(invented / "words.py") and match["line"] == 7
    assert not hits(invented, "direct:Corner.rank")
    assert not hits(invented, "via:Post.rank")
    assert "Post -> rank (always)" in find(invented, "Post.rank")
    assert list(hits(invented, "direct:Post.rank", "via:Corner.rank")) == ["post.repair"]
    assert "reads" not in find(invented, "Corner.rank")
    assert not (invented / "kinds.py").exists()


def test_either_end_and_direction(compiled: Path) -> None:
    assert set(hits(compiled, "Frame.age_group")) == {"net.tested", "post.near", "post.load"}
    assert set(hits(compiled, "Slide.age_group")) == {"post.near", "post.load"}
    assert list(hits(compiled, "Post.age_group")) == ["post.near"]
    assert set(hits(compiled, "Frame.posts", "--without", "forward:Frame.posts")) == {"post.load"}
    assert list(hits(compiled, "reverse:Frame.posts", "Post.carries")) == ["post.load"]
    assert set(hits(compiled, "judge:Frame.posts", "report:Post")) == {"post.near"}
    assert list(hits(compiled, "search:near", "report:Frame", "judge:Post")) == ["post.room"]
    assert list(hits(compiled, "search:Slide", "setting:passage_mm")) == ["post.room"]
    assert list(hits(compiled, "Corner.part_of")) == ["net.tested"]
    assert list(hits(compiled, "limit:max_end_mm", "setting:min_run_mm", "Chute.staffed")) == ["chute.run"]
    assert not hits(compiled, "limit:min_run_mm")


def test_measurements_and_unused(compiled: Path) -> None:
    assert "Chute -> into -> depth via sand" in find(compiled, "measure:sand", "Pit.depth")
    assert set(hits(compiled, "geometry:line_maybe_z", "height")) == {"chute.drops", "chute.run"}
    assert set(hits(compiled, "--any", "Post.carries", "Pit.depth")) == {"post.load", "chute.drops"}
    assert set(hits(compiled, "--only", "Chute")) == {"chute.run"}
    unused = {u["name"]: u for u in json.loads(find(compiled, "--unused", "--json"))["unused"]}
    assert unused["Property"]["type"] == "kind" and unused["Property.kinds"]["type"] == "link"
    assert unused["Property.number"]["type"] == "field"
    assert not {"Post", "Frame.posts", "Pit.depth", "Slide", "Corner.part_of"}.intersection(unused)
    (compiled / "measures/park-measures.wasm").unlink()
    assert "measurement" in find(compiled, "--unused", status=2)


def test_playground() -> None:
    assert "Swing -> seats (always)" in find(PLAY, "Swing.seats")
    assert "swing_room.py:18" in find(PLAY, "Swing.seats")
    assert not hits(PLAY, "Swing.seats", "--without", "limit:min_room_mm")
    assert "unknown find term" in find(PLAY, "oops:Swing", status=2)


def test_flat_build_and_cache(compiled: Path) -> None:
    from loxodrome.rules.load import printed

    layout = compiled / "schema.json"
    layout.write_text(printed("layout", compiled / "schema.toml"))
    (compiled / "schema.toml").unlink()
    for module in [*compiled.glob("rules/*.wasm"), *compiled.glob("measures/*.wasm")]:
        module.rename(compiled / module.name)
    answer = hits(compiled, "Pit.depth")
    assert list(answer) == ["chute.drops"]
    assert answer["chute.drops"]["file"].endswith(".wasm")
    assert answer["chute.drops"]["line"] is None
    index = compiled / ".lox-find.json"
    before = index.stat().st_mtime_ns
    assert hits(compiled, "Pit.depth") == answer and before == index.stat().st_mtime_ns
    index.write_text("incomplete")
    assert hits(compiled, "Pit.depth") == answer
    assert json.loads(index.read_text())["entries"]

    # Renames, replacements and deletions are visible without comparing mtimes.
    slide = compiled / "chute_drops.wasm"
    slide.write_bytes(_module(PARK / "rules/chute_ends.py"))
    assert list(hits(compiled, "Pit.depth")) == ["chute.ends"]
    slide.unlink()
    assert not hits(compiled, "Pit.depth")
    layout.write_text(printed("layout", PLAY / "schema.toml"))
    assert "another schema" in find(compiled, "Pit.depth", status=2)


def test_text_has_no_say_in_compiled_use(invented: Path) -> None:
    (invented / "rules/decoy.toml").write_text('severity = "error"\nmost = 4\nwhy = "One # crew" # Windy days\n')
    assert list(hits(invented, "Corner.rank")) == ["post.repair"]
    by_words = hits(invented, "--words", "Corner.rank")
    assert list(by_words) == ["post.decoy"]
    assert by_words["post.decoy"]["excerpt"]["text"] == "Ignore Corner.rank and Post.rank. Count posts."
    assert not hits(invented, "Corner.rank", "--words", "ignore")
    assert list(hits(invented, "Corner.rank", "--words", "repair")) == ["post.repair"]
    assert list(hits(invented, "--words", "post.decoy"))[0] == "post.decoy"
    comment = hits(invented, "--words", "windy")["post.decoy"]["excerpt"]
    assert comment["field"] == "comment" and comment["line"] == 3 and comment["text"] == "Windy days"
    assert comment["file"].endswith("decoy.toml")
    assert "One # crew" in find(invented, "--words", "crews")
    assert "swing_room.py:15" in find(PLAY, "--words", "divides")


def test_ranked_names_and_settings_survive_compilation(compiled: Path) -> None:
    assert "post.load" in hits(compiled, "--words", "carried")
    assert "chute.drops" in hits(compiled, "--words", "knees")
    assert "net.tested" in hits(compiled, "--words", "testing")
    example = hits(compiled, "--words", "halves")["chute.drops"]
    assert example["line"] is None
    assert example["excerpt"]["field"] == "example" and example["excerpt"]["text"] == "In two halves"
    assert list(hits(compiled, "--words", "post room"))[0] == "post.room"
    assert not hits(compiled, "--words", "unicycle")


def test_like_a_draft_with_the_same_id(invented: Path) -> None:
    draft = invented / "rules/draft.py"
    for suffix in (".py", ".toml"):
        shutil.copyfile(invented / ("rules/repair" + suffix), draft.with_suffix(suffix))
    near = hits(invented, "--like", "draft.py")
    assert list(near)[0] == "post.repair"
    match = near["post.repair"]
    assert match["score"] == 1 and "Corner.rank" in match["similarity"]["uses"]
    assert "repairs" in match["similarity"]["words"] and "both say" in match["reason"]
    answer = subprocess.check_output([LOX, "find", "--like", draft, "--json"], text=True)
    assert json.loads(answer)["rules"][0]["file"].endswith("repair.py")
    assert "no rule file" in find(invented, "--like", "absent.py", status=2)


def test_like_excludes_the_query_and_combines_evidence(compiled: Path) -> None:
    near = hits(compiled, "--like", "post_room.wasm")
    assert "post.room" not in near and 0 < len(near) <= 5
    assert all(r["similarity"]["use_score"] or r["similarity"]["word_score"] for r in near.values())
    assert hits(compiled, "Post.carries", "--like", "post_room.wasm").keys() == {"post.load"}


def test_every_observed_property_is_searchable(compiled: Path) -> None:
    """Use the host's run-time explanation as an independent witness, including native measurements."""
    from random import Random

    from loxodrome.rules import core
    from loxodrome.rules.load import printed

    rng = Random(4771)
    layout = printed("layout", compiled / "schema.toml")
    measures = (compiled / "measures/park-measures.wasm").read_bytes()
    queries = [
        "chute.drops/C",
        "post.load/P",
        "frame.posts/S",
        "post.near/S/P",
        "post.room/P@N",
        "net.tested/N",
        "chute.run/C",
    ]
    seen: dict[str, set[str]] = {}
    for _ in range(8):
        group = ["all", "toddlers", None]
        level = rng.choice([None, 0, 200, 900])
        rows: dict[str, Any] = {
            "crs": "OGC:CRS84",
            "units": {"pit": {"depth": "mm"}, "net": {"tested_with": "kg"}},
            "chute": [
                {
                    "id": "C",
                    "geometry": [[0, 0, rng.randrange(1500, 3000)], [40000, 0, level]],
                    "into": "D",
                    "staffed": rng.choice([True, False]),
                    "has_rail": rng.choice([True, False]),
                }
            ],
            "pit": [
                {
                    "id": "D",
                    "geometry": {"shell": [[30000, -2000], [50000, -2000], [40000, 10000]]},
                    "depth": rng.choice([None, 200, 800]),
                }
            ],
            "post": [
                {"id": "P", "geometry": [0, 0], "age_group": rng.choice(group)},
                {"id": "Q", "geometry": [2000, 0], "age_group": rng.choice(group)},
            ],
            "slide": [
                {
                    "id": "S",
                    "geometry": [[-15000, 2000], [15000, 2000]],
                    "posts": rng.choice([["P"], ["Q", "P"]]),
                    "age_group": rng.choice(group),
                }
            ],
            "net": [
                {
                    "id": "N",
                    "geometry": [[-14000, 5000], [10000, 5000]],
                    "age_group": rng.choice(group),
                    "posts": ["Q"],
                    "tested_with": rng.randrange(20, 220),
                    "corner": rng.choice([None, "west"]),
                }
            ],
            "corner": [{"id": "west", "part_of": None}],
        }
        kinds = {row["id"]: k for k, table in rows.items() if isinstance(table, list) for row in table}
        for key in queries:
            rule = key.partition("/")[0]
            modules = [(compiled / "rules" / (rule.replace(".", "_") + ".wasm")).read_bytes()]
            if rule == "chute.drops":
                modules.append(measures)
            result = json.loads(core.explain(layout, json.dumps(rows), key, modules, "{}", 1))
            assert result["status"] in {"pass", "gap", "finding"}, result
            for hit in result["occurrences"]:
                for call in hit["reads"]:
                    if "property" in call and "id" in call:
                        field = kinds[call["id"]] + "." + call["property"]
                        seen.setdefault(field, set()).add(rule)
    # Fail loudly if the witness stops recording helpers or either settings end.
    assert {"chute.drops"} == seen["pit.depth"]
    assert {"post.near", "post.load"} <= seen["slide.age_group"]
    assert "post.near" in seen["post.age_group"] and "net.tested" in seen["corner.part_of"]
    assert len(seen) >= 12
    for field, observed in seen.items():
        assert observed <= hits(compiled, field).keys(), field


def test_random_helper_paths(invented: Path) -> None:
    from random import Random

    from loxodrome.rules import core
    from loxodrome.rules.fuzz.builds import Builds
    from loxodrome.rules.load import printed

    work = invented / "work"
    work.mkdir()
    file = invented / "rules/repair.py"
    for source in (file, invented / "words.py"):
        source.write_text(
            source.read_text()
            .replace("from kinds", "from find_test.kinds")
            .replace("from words", "from find_test.words")
        )
    module = Builds(work).module(file, use=Path("find_test"))
    layout = printed("layout", invented / "schema.toml")
    rng = Random(32)
    expected = {"P": "Post", "S": "Slide", "W": "Corner"}
    seen = set()
    answers = set()
    for _ in range(24):
        rows = dict(
            crs="OGC:CRS84",
            net=[],
            post=[dict(id="P", geometry=[0, 0], rank=rng.randrange(4))],
            slide=[dict(id="S", geometry=[[0, 0], [1000, 2000]], posts=["P"], corner=rng.choice([None, "W"]))],
            corner=[dict(id="W", rank=rng.randrange(10))],
        )
        result = json.loads(core.explain(layout, json.dumps(rows), "post.repair/P", [module], "{}", 1))
        assert result["status"] in {"pass", "finding"}, result
        observed = {
            expected[r["id"]] + "." + r["property"] for r in result["occurrences"][0]["reads"] if "property" in r
        }
        answers.add("Corner.rank" in observed)
        seen.update(observed)
    assert answers == {True, False} and seen == {"Post.rank", "Post.carries", "Slide.corner", "Corner.rank"}
    for field in seen:
        assert "post.repair" in hits(invented, field)


def test_emission_is_on_the_slide_even_when_a_helper_searches_for_pits(compiled: Path) -> None:
    module = _module(PARK / "rules/post_apron.py")
    (compiled / "rules/post_apron.wasm").write_bytes(module)
    assert "post.apron" in hits(compiled, "search:Pit", "report:Slide")
    assert "post.apron" not in hits(compiled, "report:Pit")


def test_compiled_helper_needs_no_source_but_checks_one_if_present(tmp_path: Path) -> None:
    shutil.copyfile(PLAY / "schema.toml", tmp_path / "schema.toml")
    (tmp_path / "rules").mkdir()
    (tmp_path / "rules/swing_room.wasm").write_bytes(_module(PLAY / "rules/swing_room.py"))
    assert list(hits(tmp_path, "Swing.seats")) == ["swing.room"]
    assert hits(tmp_path, "measure:line_length")
    (tmp_path / "words.py").write_text("raise AssertionError('do not import this')\n")
    assert "other words" in find(tmp_path, "Swing.seats", status=2)


def test_only_counts_a_reverse_link_once(compiled: Path) -> None:
    fields = ["Frame.age_group", "Post.geometry", "Frame.geometry"]
    assert "post.load" not in hits(compiled, "--only", *fields)
    for name in ["Post.carries", "reverse:Frame.posts"]:
        result = hits(compiled, "--only", name, *fields)
        assert "post.load" in result
        assert len(result["post.load"]["reason"]) < 115
    assert "post.load" not in hits(compiled, "--only", "forward:Frame.posts", *fields)
    assert "net.tested" not in hits(compiled, "--only", "Slide", "Corner", "Net.tested_with")


def test_repeated_link_shows_one_path_but_keeps_the_evidence(compiled: Path) -> None:
    answer = hits(compiled, "Corner.part_of")["net.tested"]
    assert "Net -> corner -> part_of" in answer["reason"]
    assert "part_of -> part_of" not in answer["reason"]
    assert any(u["path"][-2:] == ["part_of", "part_of"] for u in answer["matches"])


def test_like_draft_beside_schema(invented: Path) -> None:
    for suffix in (".py", ".toml"):
        shutil.copyfile(invented / ("rules/repair" + suffix), invented / ("draft" + suffix))
    result = subprocess.run([LOX, "find", "--like", "draft.py", "--json"], cwd=invented, text=True, capture_output=True)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["rules"][0]["id"] == "post.repair"
    assert not (invented / "rules/draft.py").exists()


def test_like_rejects_an_unrelated_source_schema() -> None:
    assert "another schema" in find(PLAY, "--like", str(PARK / "rules/post_room.py"), status=2)


def test_computed_search_keeps_every_drawn_target(compiled: Path) -> None:
    """Exercise the output of the scanner's computed_target_does_not_become_an_empty_search test."""
    from loxodrome.rules.find import index
    from loxodrome.rules.find.uses import dependencies

    schema = index.schema_at(compiled)
    file, section = next((f, s) for f, s in index.sections(schema) if f.stem == "post_room")
    section["uncertain"] = ["near"]
    section["search"] = []
    section["kinds"] = []
    for site in section["sites"]:
        site.pop("target", None)
    uses = dependencies(schema, file, section)
    targets = {u.target for u in uses if u.type == "search" and u.when == "possible"}
    assert targets == {"Chute", "Edging", "Net", "Pit", "Post", "Slide", "Walk"}
    assert {
        "Frame.geometry",
        "Pit.geometry",
        "Chute.geometry",
        "Post.geometry",
        "Edging.geometry",
        "Walk.geometry",
    } <= {u.name for u in uses if u.type == "field"}


def test_height_profile_on_a_named_survey(tmp_path: Path) -> None:
    shutil.copyfile("tests/survey/schema.toml", tmp_path / "schema.toml")
    (tmp_path / "rules").mkdir()
    (tmp_path / "rules/climb.py").write_text('''from loxodrome.rules import AtMost, Length, Measured, heights, rule
from kinds import Chute

@rule("chute.high",version=1,limit=AtMost("max_mm", Length))
def high(chute: Chute) -> Measured:
    """How high is the top?"""
    return Measured(heights(chute).max().value)
''')
    (tmp_path / "rules/climb.toml").write_text('severity = "error"\nmax_mm = 2000\nwhy = "Easy to climb"\n')
    query = hits(tmp_path, "geometry:line_z", "height:Chute.descent", "measure:heights")
    assert "chute.high" in query
    assert hits(tmp_path, "height:park-bench-1")


def test_open_the_setting_or_selector_that_matched() -> None:
    limit = hits(PLAY, "limit:min_room_mm")["swing.room"]
    assert limit["file"].endswith("swing_room.toml") and limit["line"] == 2
    selector = hits(PLAY, "Swing.age_group")["swing.room"]
    assert selector["file"].endswith("swing_room.toml") and selector["line"] == 6


def test_source_tools_stay_offline(invented: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import os

    from loxodrome.rules.find import index
    from loxodrome.rules.fuzz.builds import Builds

    def module(builds: Builds, file: Path, **kwargs: Any) -> bytes:
        assert os.environ["npm_config_offline"] == "true"
        assert os.environ["CARGO_NET_OFFLINE"] == "true"
        raise OSError("missing compiler")

    monkeypatch.setenv("npm_config_offline", "false")
    monkeypatch.delenv("CARGO_NET_OFFLINE", raising=False)
    monkeypatch.setattr(Builds, "module", module)
    with pytest.raises(OSError, match="missing compiler"):
        list(index.sections(index.schema_at(invented)))
    assert os.environ["npm_config_offline"] == "false"
    assert "CARGO_NET_OFFLINE" not in os.environ


def test_first_by_id_without_source(compiled: Path) -> None:
    (compiled / "rules/first.wasm").write_bytes(_module(PARK / "rules/walk_first.py"))
    assert next(iter(hits(compiled, "--words", "first by id"))) == "walk.first"
    assert "walk.first" in hits(compiled, "Walk.beside", "--words", "stable sort")


def test_find_connected_and_downstream(compiled: Path) -> None:
    (compiled / "rules/sideways.wasm").write_bytes(_module(PARK / "rules/walk_sideways.py"))
    (compiled / "rules/first.wasm").write_bytes(_module(PARK / "rules/walk_first.py"))
    for meaning in ("connected", "downstream", "breadth first", "breadth-first"):
        matches = hits(compiled, "--words", meaning)
        assert next(iter(matches)) == "walk.sideways"
        assert "excludes the start" in matches["walk.sideways"]["reason"]
        assert "walk.first" not in matches
    assert "walk.sideways" in hits(
        compiled, "Walk.beside", "Walk.left", "Walk.right", "Edging.left_of", "Edging.right_of"
    )


def test_downstream_from_a_description_without_a_marker(tmp_path: Path) -> None:
    rule = dict(id="walk.route", text="Reachable walks", limit={}, numbers=[])
    lines = words.lines(tmp_path / "walk.wasm", dict(rule=rule), tmp_path / "schema.toml")
    corpus = words.Corpus({"walk.route": lines})
    assert corpus.search("downstream", "walk.route")
    assert corpus.search("breadth first", "walk.route")
    assert not corpus.search("first by id", "walk.route")
