"""A rewritten file can keep helpers that only old rules use."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from loxodrome.rules import SchemaError, settings

NEW = '''from loxodrome.rules import AtMost, Example, Length, Measured, Result, also, check, draw, fails, limit, meters, mm, rule, setting

from kinds import Post
{more}

@rule("post.a", version=1, severity="error")
def a(post: Post, max_deep_mm: AtMost[Length] = limit(mm(900), round_to=mm(1), why="Frost")) -> Result:
    """Is the hole shallow enough?"""
    return check({reading} <= max_deep_mm)


EXAMPLES = [
    Example("Shallow", [draw(Post, "P", [(0, 0)], depth=mm(SHALLOW))]),
    Example("Deep", [draw(Post, "P", [(0, 0)], depth=mm(OVER))], fails("P", mm(DEEP), at=(0, 0))),
]
'''
OLD = '''from loxodrome.rules import AtMost, Example, Input, Length, Measured, draw, fails, mm, rule

from kinds import Post
from rules.a import shared


@rule(
    "post.b",
    version=1,
    severity="error",
    limit=AtMost("max_deep_mm", Length, value=900, why="Frost"),
    numbers=[Input("extra_mm", Length, value=5, why="Gravel")],
)
def b(post: Post) -> Measured:
    """Is the hole shallow enough?"""
    return {answer}


EXAMPLES = [
    Example("Shallow", [draw(Post, "P", [(0, 0)], depth=mm(SHALLOW))]),
    Example("Deep", [draw(Post, "P", [(0, 0)], depth=mm(OVER))], fails("P", mm(DEEP), at=(0, 0))),
]
'''
#: What the rewritten file still holds, and how the old rule uses it.
SHARED = {
    "answer": (
        'def shared(post: Post) -> Measured:\n    """Measure it."""\n    return Measured(post.depth).at(post.place())',
        "shared(post)",
    ),
    "setting": (
        'def shared(depth: Length) -> Length:\n    """Add the gravel."""\n    return depth + setting("extra_mm", Length)',
        "Measured(shared(post.depth))",
    ),
}


@pytest.mark.parametrize("held", SHARED)
def test_an_old_rule_keeps_the_helper_of_a_rewritten_file(tmp_path: Path, held: str) -> None:
    helper, answer = SHARED[held]
    (tmp_path / "rules").mkdir()
    shutil.copy("tests/rewrite/schema.toml", tmp_path)
    new = NEW.format(more=f"\n\n{helper}\n", reading="post.depth")
    extra = 5 if held == "setting" else 0
    for file, text, more in [("a", new, 0), ("b", OLD.format(answer=answer), extra)]:
        for word, count in {"SHALLOW": 900 - more, "OVER": 901 - more, "DEEP": 901}.items():
            text = text.replace(word, str(count))
        (tmp_path / f"rules/{file}.py").write_text(text)
    lox = [sys.executable, "-m", "loxodrome.rules.command", "--text", "check", "."]
    run = subprocess.run(lox, cwd=tmp_path, capture_output=True, text=True, check=False)
    assert run.returncode == 0, run.stdout + run.stderr


@pytest.mark.parametrize("word", ["also", "Measured"])
def test_a_new_rule_can_name_its_helper_like_an_old_word(tmp_path: Path, word: str) -> None:
    file = tmp_path / "a.py"
    text = NEW.format(more=f"\n\ndef {word}(one: object) -> Length:\n    return mm(1)\n", reading=f"{word}(post.depth)")
    file.write_text(text.replace(f" {word},", "").replace(f", {word}\n", "\n"))
    settings.read(file)
    file.write_text(NEW.format(more="from helpers import also\n", reading="also(post.depth)").replace(" also,", ""))
    settings.read(file)


@pytest.mark.parametrize(
    ("helper", "says"),
    [
        ("def far(post: Post) -> Length:\n    also(post.depth)\n    return mm(1)", "also(…) belongs to the old form"),
        ('def far(post: Post) -> Length:\n    return setting("extra_mm", Length)', "write extra_mm itself"),
    ],
)
def test_a_helper_that_the_new_rule_uses_is_still_named(tmp_path: Path, helper: str, says: str) -> None:
    """Through another helper too."""
    file = tmp_path / "a.py"
    near = "def near_one(post: Post) -> Length:\n    return far(post)"
    file.write_text(NEW.format(more=f"\n\n{helper}\n\n\n{near}\n", reading="near_one(post)"))
    with pytest.raises(SchemaError) as refused:
        settings.read(file)
    assert says in str(refused.value)
