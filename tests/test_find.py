"""Search the compiled dependencies and the words of invented rules separately."""

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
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
    (rules / "repair.py").write_text('''from loxodrome.rules import AtMost, Measured, rule
from kinds import Post
from words import priority

@rule("post.repair",version=1,limit=AtMost("most"))
def repair(post: Post) -> Measured:
    """How many repairs can wait?"""
    total = 0
    if post.rank > 1:
        for frame in post.carries:
            total += priority(frame)
    return Measured(total)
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
