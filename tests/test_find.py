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


def test_find_text_tests_by_compiled_operation() -> None:
    notices = Path("tests/notices")
    both = {"notice.match", "notice.slow"}
    assert hits(notices, "text:contains", "Notice.words").keys() == both
    assert hits(notices, "measure:text_contains").keys() == both
    for operation in ("starts_with", "ends_with"):
        assert list(hits(notices, "text:" + operation)) == ["notice.match"]
    assert not hits(PLAY, "text:contains")


def test_text_catalogue_before_and_after_compilation(tmp_path: Path) -> None:
    notices = Path("tests/notices")
    shutil.copy(notices / "schema.toml", tmp_path)
    for question, operation, expression in (
        ("contains a substring", "contains", "part in text"),
        ("starts with a prefix", "starts_with", "text.startswith(part)"),
        ("ends with a suffix", "ends_with", "text.endswith(part)"),
    ):
        [word] = json.loads(find(tmp_path, "--words", *question.split(), "--json"))["measurements"]
        assert word["name"] == "text_" + operation
        assert word["signature"] == expression + " -> bool"
        assert word["rule"] is None and word["kinds"] == ["Notice"]
        answer = json.loads(find(notices, "text:" + operation, "--json"))
        [example] = answer["measurements"]
        assert example["rule"] in {r["id"] for r in answer["rules"]}
        assert example == word | {"rule": example["rule"]}

    # The park has only choices, including the one inherited by Net and Slide.
    shutil.copy(PARK / "schema.toml", tmp_path)
    [prefix] = json.loads(find(tmp_path, "--words", "startswith", "--json"))["measurements"]
    assert prefix["kinds"] == ["Frame", "Net", "Post", "Property", "Slide"]
    (tmp_path / "schema.toml").write_text(
        'name = "bare"\nversion = 1\ncrs = "OGC:CRS84"\n[kind.Post]\nabout = "A post."\n'
    )
    assert not json.loads(find(tmp_path, "--words", "substring", "--json"))["measurements"]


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


def test_window_is_a_compiled_use(compiled: Path) -> None:
    (compiled / "rules/chute_over.wasm").write_bytes(_module(PARK / "rules/chute_over.py"))
    assert list(hits(compiled, "measure:change_over")) == ["chute.over"]


def test_angles_are_compiled_uses(compiled: Path) -> None:
    for name in ("chute_bend", "chute_shade", "chute_turns"):
        (compiled / "rules" / (name + ".wasm")).write_bytes(_module(PARK / "rules" / (name + ".py")))
    # chute.turns counts self-crossings. Its name alone says nothing about angles.
    assert set(hits(compiled, "angle")) == {"chute.bend", "chute.shade"}
    assert list(hits(compiled, "measure:turns")) == ["chute.bend"]
    assert list(hits(compiled, "angle:max_bend_deg")) == ["chute.bend"]
    assert list(hits(compiled, "angle:vertex_turn_deg")) == ["chute.bend"]
    assert list(hits(compiled, "angle:turn_deg")) == ["chute.shade"]
    assert list(hits(compiled, "measure:angle_between")) == ["chute.shade"]
    assert list(hits(compiled, "angle", "--without", "measure:line_direction_deg")) == ["chute.bend"]
    for name, question, example in (
        ("turns", "signed turn at each corner", "chute.bend"),
        ("angle_between", "angle between two bearings", "chute.shade"),
    ):
        first = json.loads(find(compiled, "--words", question, "--json"))["measurements"][0]
        assert first["name"] == name and first["rule"] == example
        assert first["source"] == "kinds.py" and set(first["unit"].split(", ")) == {"mdeg", "deg"}
        assert json.loads(find(compiled, "measure:" + name, "--json"))["measurements"] == [first]
    # A raw engine import alone can suggest a use, but cannot prove the helper was called.
    for filename in ("chute_bend", "chute_shade"):
        module = compiled / "rules" / f"{filename}.wasm"
        module.write_bytes(module.read_bytes().replace(b"lox.calls", b"lox.older"))
    catalogue = json.loads(find(compiled, "--measurements", "--json"))["measurements"]
    examples = {word["name"]: word["rule"] for word in catalogue}
    assert examples["turns"] is None and examples["angle_between"] is None


def test_local_turns_is_not_a_schema_helper(tmp_path: Path) -> None:
    shutil.copy(PARK / "schema.toml", tmp_path)
    (tmp_path / "rules").mkdir()
    (tmp_path / "rules/chute_local.py").write_text('''from loxodrome.rules import AtMost, Measured, rule
from kinds import Chute

SCHEMA = 1

def turns() -> int:
    """Return the count for this scheme."""
    return SCHEMA

@rule("chute.local", version=1, severity="warning", limit=AtMost("max_turns", value=1, why="Allow one turn"))
def local(chute: Chute) -> Measured:
    """Count turns."""
    return Measured(turns()).at(chute.start())
''')
    words = json.loads(find(tmp_path, "--measurements", "--json"))["measurements"]
    [turns] = [word for word in words if word["name"] == "turns"]
    assert turns["rule"] is None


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


def test_required_links_come_from_the_layout_and_compiled_reads(compiled: Path) -> None:
    # The existing frame lists have a read minimum, but allow empty rows.
    assert not hits(compiled, "required:link")
    (compiled / "rules/pace.wasm").write_bytes(_module(PARK / "rules/walk_pace.py"))
    for term in ("required:link", "required:Walk.kerb"):
        matches = hits(compiled, term)
        assert list(matches) == ["walk.pace"]
        [link] = matches["walk.pace"]["matches"]
        assert link["direction"] == "forward" and link["path"] == ["Walk", "kerb"]
    assert not hits(compiled, "required:Frame.posts")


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
    assert targets == {"Chute", "Kerb", "Net", "Pit", "Post", "Slide", "Walk"}
    assert {
        "Frame.geometry",
        "Pit.geometry",
        "Chute.geometry",
        "Post.geometry",
        "Kerb.geometry",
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
        assert os.environ["pnpm_config_offline"] == "true"
        assert os.environ["CARGO_NET_OFFLINE"] == "true"
        raise OSError("missing compiler")

    monkeypatch.setenv("pnpm_config_offline", "false")
    monkeypatch.delenv("CARGO_NET_OFFLINE", raising=False)
    monkeypatch.setattr(Builds, "module", module)
    with pytest.raises(OSError, match="missing compiler"):
        list(index.sections(index.schema_at(invented)))
    assert os.environ["pnpm_config_offline"] == "false"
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
    assert "walk.sideways" in hits(compiled, "Walk.beside", "Walk.left", "Walk.right", "Kerb.left_of", "Kerb.right_of")


def test_downstream_from_a_description_without_a_marker(tmp_path: Path) -> None:
    rule = dict(id="walk.route", text="Reachable walks", limit={}, numbers=[])
    lines = words.lines(tmp_path / "walk.wasm", dict(rule=rule), tmp_path / "schema.toml")
    corpus = words.Corpus({"walk.route": lines})
    assert corpus.search("downstream", "walk.route")
    assert corpus.search("breadth first", "walk.route")
    assert not corpus.search("first by id", "walk.route")


@pytest.mark.parametrize(
    ("query", "helper", "rule"),
    [
        ("incoming", "incoming", "post.entries"),
        ("in_order", "in_order", "walk.first"),
        ("reachable", "reachable", "walk.sideways"),
        ("first by id", "in_order", "walk.first"),
        ("connected", "reachable", "walk.sideways"),
        ("breadth first", "reachable", "walk.sideways"),
        ("downstream", "reachable", "walk.sideways"),
    ],
)
def test_find_list_helpers(tmp_path: Path, query: str, helper: str, rule: str) -> None:
    shutil.copy(PARK / "schema.toml", tmp_path)

    def first() -> dict[str, Any]:
        hit: dict[str, Any] = json.loads(find(tmp_path, "--words", query, "--json"))["measurements"][0]
        return hit

    word = first()
    assert word["name"] == helper and word["rule"] is None
    if helper == "incoming":
        assert word["kinds"] == ["Kerb", "Post"]
        assert "repeats" in word["about"]
    if helper == "reachable":
        assert "excludes the start" in word["about"].lower()
    (tmp_path / "rules").mkdir()
    source = PARK / "rules" / (rule.replace(".", "_") + ".py")
    (tmp_path / "rules/example.wasm").write_bytes(_module(source))
    assert first() == word | {"rule": rule}
    if helper == "incoming":
        assert hits(tmp_path, "--words", query)[rule]["excerpt"]["field"] == "operation"
        assert rule in hits(tmp_path, "measure:incoming")


def test_find_before_any_rule(tmp_path: Path) -> None:
    shutil.copy(PARK / "schema.toml", tmp_path)
    for query, expected in (
        ("crosses itself", "own_crossings"),
        ("SELF-intersection", "own_crossings"),
        ("how far", "distance_to"),
        ("width", "nearest_gap"),
        ("closest", "near"),
        ("pin at equal distances", "nearest_pin"),
        ("overlap", "crossings"),
        ("bend", "turn_deg"),
        ("signed turn at each corner", "turns"),
        ("angle between two directions", "angle_between"),
        ("signed turn at one vertex", "vertex_turn_deg"),
        ("slope", "heights"),
        ("wiggly width", "swings"),
        ("window", "change_over"),
        ("grade", "change_over"),
        ("average slope", "change_over"),
        ("spike", "change_over"),
        ("bump", "change_over"),
        ("outlier", "change_over"),
        ("wrong height", "change_over"),
        ("taper", "rate_at"),
        ("between", "between"),
        ("sand", "sand"),
    ):
        answer = json.loads(find(tmp_path, "--words", *query.split(), "--json"))
        assert answer["rules"] == []
        matches = {m["name"]: m for m in answer["measurements"][:5]}
        assert expected in matches, query
        hit = matches[expected]
        assert hit["rule"] is None and hit["about"] and hit["signature"] and hit["unit"]
        if expected == "change_over":
            assert ".change_over(a).change_over(a)" in hit["about"]
    text = find(tmp_path, "--words", "crosses itself")
    assert "own_crossings(one: Thing) -> list[Place]" in text and "kinds.py" in text
    overlap = subprocess.check_output([LOX, "find", "--words", "overlap", tmp_path], text=True)
    assert "crossings(" in overlap and "each drawn position" in overlap
    assert not (tmp_path / "kinds.py").exists()


def test_closest_matches_show_one_line_per_word(tmp_path: Path) -> None:
    (tmp_path / "schema.toml").write_text(
        (PARK / "schema.toml").read_text()
        + """
[measure.frame_width]
about = '''The width of the frame
between its ends.
Use the plan view.'''
takes = { frame = "Frame" }
gives = "Length"
"""
    )
    notice = "closest matches, read what each does"
    words = json.loads(find(tmp_path, "--words", "width", "--json"))["measurements"]
    assert {w["name"] for w in words} == {"frame_width", "nearest_gap", "paired_gap"}
    text = find(tmp_path, "--words", "width")
    assert text.count(notice) == 1
    assert text.index(notice) < text.index(words[0]["signature"])
    for word in words:
        assert word["about"] and len(word["about"].splitlines()) == 1
        assert word["about"] in text.split(word["signature"], 1)[1].splitlines()[1]
    assert "The width of the frame between its ends." in text
    assert notice not in find(tmp_path, "--measurements")
    assert notice not in find(tmp_path, "--words", "temperature")


def test_measurement_evidence(compiled: Path) -> None:
    answer = json.loads(find(compiled, "--words", "sand", "--json"))
    sand = next(m for m in answer["measurements"] if m["name"] == "sand")
    assert sand["signature"] == "sand(chute: Chute) -> Length | None"
    assert sand["kinds"] == ["Chute"] and "mm" in sand["unit"]
    assert sand["rule"] == "chute.drops"
    assert "chute.drops" in find(compiled, "measure:sand")
    assert "post.near" in find(compiled, "measure:nearest_pin")
    assert "No matches." not in find(compiled, "measure:own_crossings")
    none = find(compiled, "--words", "turnstile")
    assert "turnstile" in none and "rules" in none and "measurements" in none and "lox find" in none
    assert "lox find" in find(compiled, "Post.mystery")


def test_guide_and_generated_signatures(tmp_path: Path) -> None:
    """Every row of the Python guide must find the promised public spellings."""
    import ast
    import re

    from loxodrome.rules.find import index, measurements
    from loxodrome.rules.load import printed

    shutil.copy(PARK / "schema.toml", tmp_path)
    schema = index.schema_at(tmp_path)
    table = Path("docs/python/write.md").read_text().split("| What do you want to know? | Which word? |")[1]
    rows = table.split("\n\n")[0].splitlines()[2:]
    assert rows
    for row in rows:
        _, question, answers, _ = row.split("|")
        expected = re.findall(r"`(\w+)`", answers)
        assert expected and set(expected) <= {w.name for w in measurements.search(schema, question, {})}
    generated = ast.parse(printed("python", schema.file))
    signatures = {
        f"{node.name}({ast.unparse(node.args)}) -> {ast.unparse(node.returns)}"
        for node in generated.body
        if isinstance(node, ast.FunctionDef) and node.returns
    }
    found = measurements.search(schema, "", {})
    assert signatures == {m.signature for m in found if m.source in {"kinds.py", "measures/"}}
    own = next(m for m in found if m.name == "own_crossings")
    assert own.kinds == ["Chute", "Frame", "Kerb", "Net", "Pit", "Slide", "Walk"]
    assert next(m for m in found if m.name == "heights").kinds == ["Chute", "Kerb"]
    assert all(m.kinds == ["Chute", "Kerb"] for m in measurements.search(schema, "slope", {}))
    assert "Kerb" not in next(m for m in found if m.name == "knows").kinds
    assert next(m for m in found if m.name == "written").kinds == ["Frame", "Net", "Property", "Slide", "Walk"]


def test_unused_custom_and_override(tmp_path: Path) -> None:
    (tmp_path / "schema.toml").write_text(
        (PARK / "schema.toml").read_text()
        + """
[measure.turn_deg]
about = "Ballast for a bend."
takes = { posts = { list = "Post" } }
gives = "Weight"
"""
    )
    answer = json.loads(find(tmp_path, "--words", "ballast", "--json"))
    [custom] = answer["measurements"]
    assert custom["name"] == "turn_deg" and custom["kinds"] == ["Post"]
    assert custom["signature"] == "turn_deg(posts: Iterable[Post]) -> Weight"
    assert "kg" in custom["unit"] and "deg" not in custom["unit"]
    names = [w["name"] for w in json.loads(find(tmp_path, "--measurements", "--json"))["measurements"]]
    assert names.count("turn_deg") == 1
    assert "vertex_turn_deg" in names
    assert not {"turns", "angle_between"}.intersection(names)


def test_word_examples_come_from_calls(tmp_path: Path) -> None:
    """A title can mention the wrong gap. Both gaps have the same compiled operation."""
    shutil.copy(PARK / "schema.toml", tmp_path)
    (tmp_path / "rules").mkdir()
    rule = tmp_path / "rules/post_passage.py"
    shutil.copy(PARK / "rules/post_passage.toml", rule.with_suffix(".toml"))
    rule.write_text(
        (PARK / "rules/post_passage.py")
        .read_text()
        .replace("from tests.park.kinds", "from kinds")
        .replace("Where a post carries", "Instead of paired_gap, where a post carries")
    )
    result = json.loads(find(tmp_path, "--words", "paired_gap", "--json"))
    assert [r["id"] for r in result["rules"]] == ["post.passage"]
    examples = {m["name"]: m["rule"] for m in result["measurements"]}
    assert examples["nearest_gap"] == "post.passage"
    assert examples["paired_gap"] is None
    assert not (tmp_path / "kinds.py").exists()


def test_flat_measurement_catalogue(compiled: Path) -> None:
    from loxodrome.rules.load import printed

    (compiled / "schema.json").write_text(printed("layout", compiled / "schema.toml"))
    (compiled / "schema.toml").unlink()
    for module in [*compiled.glob("rules/*.wasm"), *compiled.glob("measures/*.wasm")]:
        module.rename(compiled / module.name)
    answer = json.loads(find(compiled, "--measurements", "--json"))
    assert not answer["rules"]
    catalogue = {word["name"]: word for word in answer["measurements"]}
    assert catalogue["sand"]["rule"] == "chute.drops"
    assert catalogue["turns"]["kinds"] == ["Chute", "Frame", "Kerb", "Net", "Slide", "Walk"]
    assert catalogue["angle_between"]["rule"] is None
    assert catalogue["vertex_turn_deg"]["unit"] == "deg"
    assert catalogue["near"]["rule"] == "post.room"
    pin = catalogue["nearest_pin"]
    assert pin["signature"] == "nearest_pin(drawing: Thing, spot: Place) -> Place"
    assert pin["source"] == "kinds.py" and pin["rule"] == "post.near"
    assert "not for measuring" in pin["about"] and "about a third of a millimetre" in pin["about"]
    assert "always counts" in pin["about"] and "native host and the page" in pin["about"]
    assert pin["kinds"] == ["Chute", "Frame", "Kerb", "Net", "Pit", "Post", "Slide", "Walk"]
    assert catalogue["distance_to"]["rule"] in {"post.near", "post.room"}
    assert catalogue["own_crossings"]["rule"] is None
    assert catalogue["own_crossings"]["source"] == "kinds.py"
    assert not {"list_new", "along_open", "geometry_of"} & catalogue.keys()
    assert not {"near_drawn", "is_drawn"} & catalogue.keys()

    # A resolved method name alone cannot tell which field was tested.
    assert catalogue["knows"]["rule"] == "post.room"
    for module in compiled.glob("*.wasm"):
        module.write_bytes(module.read_bytes().replace(b"lox.asks_known", b"lox.older_mark"))
    [knows] = json.loads(find(compiled, "--words", "Thing.knows", "--json"))["measurements"]
    assert knows["rule"] is None

    # Older modules have no record of the resolved library spelling.
    for module in compiled.glob("*.wasm"):
        module.write_bytes(module.read_bytes().replace(b"lox.calls", b"lox.older"))
    older = json.loads(find(compiled, "--measurements", "--json"))
    examples = {word["name"]: word["rule"] for word in older["measurements"]}
    assert examples["near"] is None and examples["distance_to"] is None
    assert examples["sand"] == "chute.drops"
    assert examples["nearest_pin"] == "post.near"


def test_angle_catalogue_needs_the_generated_helpers(tmp_path: Path) -> None:
    from loxodrome.rules.find import index, measurements

    source = (PLAY / "schema.toml").read_text()
    for table, provided in [
        ("", False),
        ("[quantity.Angle]\nunits = { deg = 1 }", False),
        ("[quantity.Angle]", True),
    ]:
        (tmp_path / "schema.toml").write_text(source + "\n" + table)
        schema = index.schema_at(tmp_path)
        names = {w.name for w in measurements.search(schema, "", {})}
        assert "vertex_turn_deg" in names
        assert ("turns" in names) == ("angle_between" in names) == provided


def test_line_through_needs_places_and_a_resolved_example(tmp_path: Path) -> None:
    shutil.copy(PARK / "schema.toml", tmp_path)
    words = json.loads(find(tmp_path, "--measurements", "--json"))["measurements"]
    [join] = [w for w in words if w["name"] == "line_through"]
    assert join["signature"] == "line_through(places: Iterable[Place], /) -> Line"
    assert join["kinds"] == ["Chute", "Frame", "Kerb", "Net", "Pit", "Post", "Slide", "Walk"]
    assert join["source"] == "loxodrome.rules" and join["unit"] == "none"
    assert "Join two or more places" in join["about"] and join["rule"] is None

    (tmp_path / "rules").mkdir()
    (tmp_path / "rules/walk_middle.wasm").write_bytes(_module(PARK / "rules/walk_middle.py"))
    for query in ("line_through", "line through places"):
        result = json.loads(find(tmp_path, "--words", query, "--json"))
        assert result["measurements"][0] == join | {"rule": "walk.middle"}


def test_generated_example_and_shape_of_places(tmp_path: Path) -> None:
    shutil.copy(PARK / "schema.toml", tmp_path)
    (tmp_path / "rules").mkdir()
    for name in ("chute_turns", "chute_steep", "pit_sides"):
        source = PARK / f"rules/{name}.py"
        target = tmp_path / f"rules/{name}.py"
        target.write_text(source.read_text().replace("from tests.park.kinds", "from kinds"))
        shutil.copy(source.with_suffix(".toml"), target.with_suffix(".toml"))
    result = json.loads(find(tmp_path, "--measurements", "--json"))
    examples = {m["signature"].split("(")[0]: m["rule"] for m in result["measurements"]}
    assert examples["own_crossings"] == "chute.turns"
    assert examples["crossings"] is None
    assert examples["Line.places"] == "chute.steep"
    assert examples["Area.places"] == "pit.sides"


def test_words_keeps_positional_filters_and_evidence(compiled: Path) -> None:
    for name in ("chute_ends", "chute_crossings"):
        (compiled / f"rules/{name}.wasm").write_bytes(_module(PARK / f"rules/{name}.py"))

    water = hits(compiled, "Pit.depth", "--words", "water")
    assert list(water) == ["chute.ends"] and water["chute.ends"]["matches"][0]["name"] == "Pit.depth"
    assert hits(compiled, "--words", "water", "Pit.depth") == water
    assert hits(compiled, "--words", "water", "Pit.depth", "judge:Chute") == hits(
        compiled, "Pit.depth", "judge:Chute", "--words", "water"
    )


def test_words_before_folder_with_filter_after_json(compiled: Path) -> None:
    for name in ("post_pair", "post_passage"):
        (compiled / f"rules/{name}.wasm").write_bytes(_module(PARK / f"rules/{name}.py"))
    room = json.loads(find(compiled, "judge:Post", "--words", "room", "--json"))["rules"]
    assert {r["id"] for r in room} == {"post.pair", "post.passage", "post.room"}
    output = subprocess.check_output([LOX, "find", "--words", "room", compiled, "--json", "judge:Post"])
    assert json.loads(output)["rules"] == room


def test_unquoted_words_only_extend_measurement_search(compiled: Path) -> None:
    (compiled / "rules/chute_enters.wasm").write_bytes(_module(PARK / "rules/chute_enters.py"))
    assert "chute.enters" in hits(compiled, "--words", "crosses itself")
    result = json.loads(find(compiled, "--words", "crosses", "itself", "--json"))
    assert result["rules"] == []
    assert result["measurements"][0]["name"] == "own_crossings"


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("area of a polygon", {"square_meters"}),
        ("every drawn position", {"places"}),
        ("first drawn position", {"start"}),
        ("last drawn position", {"end"}),
        ("vertices of a line", {"places"}),
        ("nearest point on a line", {"nearest"}),
        ("equally near", {"nearest_pin"}),
        ("first edge drawn", {"nearest_pin"}),
        ("closest point on the border", {"border_nearest"}),
        ("height at a point", {"height_at"}),
        ("minimum", {"min"}),
        ("maximum", {"max"}),
        ("average", {"mean"}),
        ("is a pin inside a fence", {"holds"}),
        ("count the posts", {"how_many"}),
        ("count the pins", set()),
        ("width of a point", set()),
        ("distance between two points", {"distance_to"}),
        ("How far along the line is this point?", {"length_before"}),
        ("How far along the line?", {"length_before"}),
        ("How far is this point from the line?", {"distance_to"}),
        ("is a point inside a polygon", {"holds"}),
        ("is a post inside a pit", {"holds"}),
        ("temperature of the sand", set()),
        ("temperature of a line", set()),
        ("how deep is the sand", {"sand"}),
        ("depth of the sand", {"sand"}),
    ],
)
def test_question_needs_more_than_a_shared_noun(tmp_path: Path, question: str, expected: set[str]) -> None:
    shutil.copy(PARK / "schema.toml", tmp_path)
    for terms in ([question], question.split()):
        result = json.loads(find(tmp_path, "--words", *terms, "--json"))
        assert {m["name"] for m in result["measurements"]} == expected
    if not expected:
        assert "No matching measurements" in find(tmp_path, "--words", question)


def test_rule_text_is_not_measurement_evidence(compiled: Path) -> None:
    text = find(compiled, "--words", "temperature of the sand")
    assert "chute.drops" in text and "No matching measurements" in text and "--measurements" in text


def test_point_measurements_require_all_argument_types(tmp_path: Path) -> None:
    (tmp_path / "schema.toml").write_text("""
name = "pins"
crs = "OGC:CRS84"
version = 1
[kind.Pin]
about = "A survey mark."
[kind.Pin.position]
holds = "point"
required = true
about = "Its position."
[measure.offset]
about = "Distance from the pin to a path."
takes = { pin = "Pin", path = "Line" }
gives = "Length"
""")
    result = json.loads(find(tmp_path, "--measurements", "--json"))
    names = {w["name"] for w in result["measurements"]}
    assert {"distance_to", "near", "place", "line_through", "direction_deg", "turn_deg"} <= names
    assert not names & {
        "square_meters",
        "holds",
        "nearest_gap",
        "heights",
        "height_um",
        "max_rate",
        "between",
        "crossings",
        "own_crossings",
        "border_distance",
        "place_along",
        "vertex_turn_deg",
        "turns",
        "offset",
        "knows",
        "written",
        "links_to",
    }
    assert all(w["kinds"] == ["Pin"] for w in result["measurements"])
    assert not json.loads(find(tmp_path, "--words", "width", "--json"))["measurements"]


def test_knows_excludes_drawings_but_keeps_other_fields(tmp_path: Path) -> None:
    from loxodrome.rules.load import printed

    schema = tmp_path / "schema.toml"
    schema.write_text(
        Path("tests/survey/schema.toml").read_text()
        + """
[kind.Slide]
is = "Chute"
about = "A slide with a name."
[kind.Slide.name_tag]
holds = "text"
about = "Its name."
[kind.Pit]
about = "A pit with an optional outline."
[kind.Pit.outline]
holds = "polygon"
about = "The rim."
"""
    )
    for compiled in (False, True):
        if compiled:
            (tmp_path / "schema.json").write_text(printed("layout", schema))
            schema.unlink()
        words = json.loads(find(tmp_path, "--words", "knows", "--json"))["measurements"]
        assert {w["name"]: w["kinds"] for w in words} == {
            "knows": ["Slide", "Walk"],
            "knows_height": ["Chute", "Slide", "Walk"],
        }


def test_surveyed_height_needs_the_right_receiver(tmp_path: Path) -> None:
    def vertices(folder: Path) -> dict[str, tuple[list[str], str | None]]:
        words = json.loads(find(folder, "--measurements", "--json"))["measurements"]
        return {w["signature"]: (w["kinds"], w["rule"]) for w in words if w["name"] == "height_um"}

    survey = Path("tests/survey")
    required = {"Surveyed.height_um() -> int": (["Chute"], "chute.drop")}
    optional = "MaybeSurveyed.height_um() -> int | None"
    assert vertices(survey) == required | {optional: (["Walk"], None)}
    (tmp_path / "schema.toml").write_text(
        (survey / "schema.toml").read_text()
        + """
[kind.Path]
about = "A second survey."
[kind.Path.route]
holds = "line_maybe_z"
unit = "mm"
datum = "park-bench-1"
about = "Some heights are missing."
"""
    )
    (tmp_path / "rules").mkdir()
    source = survey / "rules/chute_drop.py"
    (tmp_path / "rules/chute_drop.py").write_text(source.read_text().replace("from tests.survey.kinds", "from kinds"))
    shutil.copy(source.with_suffix(".toml"), tmp_path / "rules")
    assert vertices(tmp_path) == required | {optional: (["Path", "Walk"], None)}


def test_optional_drawing_keeps_owner_methods_unless_a_field_hides_them(tmp_path: Path) -> None:
    schema = tmp_path / "schema.toml"
    line = (PLAY / "schema.toml").read_text().replace("required = true", "required = false")
    for hidden in (False, True):
        schema.write_text(
            line + ('\n[kind.Swing.length]\nholds = "Length"\nunit = "mm"\nabout = "Recorded."\n' if hidden else "")
        )
        words = json.loads(find(tmp_path, "--measurements", "--json"))["measurements"]
        lengths = {w["signature"] for w in words if w["name"] == "length"}
        assert "GeoLine.length() -> Length" in lengths
        assert ("Line.length() -> Length" in lengths) is not hidden
        names = {w["name"] for w in words}
        assert {"near_drawn", "is_drawn"} <= names
        assert "height_um" not in names
        for name in ("nearest_gap", "length_before", "line_through"):
            assert (name in names) is not hidden


def test_drawing_questions_match_optional_kinds_and_the_exact_call(tmp_path: Path) -> None:
    from loxodrome.rules.load import printed

    survey = Path("tests/survey")
    schema = tmp_path / "schema.toml"
    shutil.copy(survey / schema.name, schema)
    (tmp_path / "rules").mkdir()
    (tmp_path / "rules/bench_drawn.wasm").write_bytes(_module(survey / "rules/bench_drawn.py"))
    for compiled in (False, True):
        if compiled:
            (tmp_path / "schema.json").write_text(printed("layout", schema))
            schema.unlink()
        catalogue = json.loads(find(tmp_path, "--measurements", "--json"))["measurements"]
        words = {w["name"]: w for w in catalogue}
        for name, question in (
            ("is_drawn", "has a drawing"),
            ("is_drawn", "is drawn"),
            ("near_drawn", "only surveyed neighbours"),
        ):
            assert words[name]["kinds"] == ["Bench", "Edging", "Lawn", "Walk"]
            assert words[name]["rule"] == "bench.drawn"
            assert json.loads(find(tmp_path, "--words", question, "--json"))["measurements"][0] == words[name]
        assert words["near"]["rule"] is None
        assert words["near_if_covered"]["rule"] is None
        assert words["nearest_gap"]["kinds"] == ["Chute", "Edging", "Walk"]
        assert words["heights"]["kinds"] == ["Chute", "Walk"]


def test_a_plan_line_can_give_a_gap_but_not_a_slope() -> None:
    words = json.loads(find(PLAY, "--measurements", "--json"))["measurements"]
    names = {w["name"] for w in words}
    assert {"max_rate", "nearest_gap", "own_crossings"} <= names
    assert not {"holds", "height_um", "heights", "height_above", "change_over", "square_meters"} & names
    assert not json.loads(find(PLAY, "--words", "slope", "--json"))["measurements"]


@pytest.mark.parametrize(
    ("value", "called", "absent"),
    [
        ("1 if rope([frame], frame.start()).length() > mm(0) else 0", "Line.length", "Line.places"),
        ("1 if frame.knows(Frame.posts) else 0", "Thing.knows", "Thing.written"),
        ("1 if max(mm(0), nearest_gap(frame, frame).min().value) > mm(0) else 0", "Profile.min", "Profile.max"),
    ],
)
def test_example_needs_the_resolved_call(tmp_path: Path, value: str, called: str, absent: str) -> None:
    shutil.copy(PARK / "schema.toml", tmp_path)
    (tmp_path / "measures").mkdir()
    shutil.copy(PARK / "measures/park-measures.wasm", tmp_path / "measures")
    (tmp_path / "rules").mkdir()
    source = tmp_path / "rules/frame_check.py"
    source.write_text(f'''from loxodrome.rules import AtMost, Measured, mm, nearest_gap, rule
from kinds import Frame, rope

@rule("frame.check", version=1, limit=AtMost("most"))
def frame_check(frame: Frame) -> Measured:
    """Check the frame."""
    return Measured({value})
''')
    source.with_suffix(".toml").write_text('severity = "error"\nmost = 4\nwhy = "Check the frame."\n')
    result = json.loads(find(tmp_path, "--measurements", "--json"))
    examples = {m["signature"].split("(")[0]: m["rule"] for m in result["measurements"]}
    assert examples[called] == "frame.check"
    assert examples[absent] is None


def test_reverse_only_kind_has_no_property_for_knows(tmp_path: Path) -> None:
    from loxodrome.rules.load import printed

    schema = tmp_path / "schema.toml"
    schema.write_text("""
name = "lots"
crs = "OGC:CRS84"
version = 1
[kind.Bin]
about = "A bin."
[kind.Lot]
about = "Where bins stand."
[kind.Lot.bins]
links = "Bin"
about = "The bins on this lot."
[kind.Bin.lots]
links = "Lot"
reverse = "bins"
about = "Lots that name this bin."
[kind.Park]
is = "Lot"
about = "A public lot."
[kind.Pin]
about = "A marker."
[kind.Pin.bin]
link = "Bin"
about = "The bin it marks."
""")
    for compiled in (False, True):
        if compiled:
            (tmp_path / "schema.json").write_text(printed("layout", schema))
            schema.unlink()
        result = json.loads(find(tmp_path, "--measurements", "--json"))
        kinds = {word["name"]: word["kinds"] for word in result["measurements"]}
        assert kinds["incoming"] == ["Bin"]
        assert kinds["knows"] == ["Lot", "Park", "Pin"]
        assert kinds["links_to"] == ["Bin", "Lot", "Park", "Pin"]
        assert kinds["written"] == ["Lot", "Park"]


@pytest.mark.parametrize(
    ("properties", "example"),
    [
        ("Mark.position", None),
        ("Mark.rank, Mark.position", None),
        ("Mark.rank", "mark.presence"),
    ],
)
def test_knows_example_uses_the_recommended_property(tmp_path: Path, properties: str, example: str | None) -> None:
    (tmp_path / "schema.toml").write_text("""
name = "marks"
crs = "OGC:CRS84"
version = 1
[kind.Mark]
about = "A survey mark."
[kind.Mark.position]
holds = "point"
required = true
about = "Its position."
[kind.Mark.rank]
holds = "whole number"
about = "Its rank."
""")
    (tmp_path / "rules").mkdir()
    source = tmp_path / "rules/mark_presence.py"
    source.write_text(f'''from loxodrome.rules import AtMost, Measured, rule
from kinds import Mark

@rule("mark.presence", version=1, limit=AtMost("most"))
def mark_presence(mark: Mark) -> Measured:
    """Check a property of the mark."""
    return Measured(mark.rank if mark.knows({properties}) else 0).at(mark.place())
''')
    source.with_suffix(".toml").write_text('severity = "error"\nmost = 4\nwhy = "Check the mark."\n')
    [word] = json.loads(find(tmp_path, "--words", "knows", "--json"))["measurements"]
    assert word["kinds"] == ["Mark"]
    assert word["rule"] == example
