"""What an author reads after a likely mistake in the signature of a rule, in the words that check and try both show."""

from pathlib import Path

import pytest
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.load import Loaded

LIMIT = 'max_tether_mm: AtMost[Length] = limit(mm(300), round_to=mm(1), why="Short")'
RULE = """from loxodrome.rules import AtMost, Length, Result, check, limit, mm, rule, setting
from tests.park.kinds import Chute, Pit, Post, Slide


@rule("post.some", version=1, severity="error")
def some({takes}) -> Result:
    return check({reading} <= max_tether_mm)
"""
NO_NUMBER = 'limit(mm(…), round_to=mm(1), why="…")'

#: The ten mistakes, and then one in the spelling of a type.
MISTAKES = {
    f"post, {LIMIT}": "post has no type. Write the kind that the rule judges, such as chute: Chute",
    f"posts: list[Post], {LIMIT}": "posts is a list, and a rule judges one thing at a time. Write post: Post",
    f"post: Post | None, {LIMIT}": (
        "post is never None, because the rule runs only for what is there. Write post: Post"
    ),
    f"post: Pots, {LIMIT}": "the type of `post` is a kind by its own name, such as `slide: Slide`",
    f"chute: Chute, pit: Pit, {LIMIT}": (
        "the rule takes Chute and Pit. To judge each Chute with its Pit, write each=Chute.into on @rule"
    ),
    f"slide: Slide, length: Length, {LIMIT}": (
        "loxodrome does not fill in length. Measure it in the rule. "
        'For a fixed number write length_mm: Length = setting(mm(…), why="…")'
    ),
    "post: Post, max_tether_mm: AtMost[Length]": (
        f"max_tether_mm has no number. Write max_tether_mm: AtMost[Length] = {NO_NUMBER}"
    ),
    f"post: Post, {LIMIT.replace('AtMost[Length]', 'Length')}": (
        "max_tether_mm is a plain Length. If check(…) compares with it, its type is AtMost[Length]"
    ),
    f"post: Post, *, {LIMIT}": "write the subjects and numbers as ordinary parameters",
    f"post: Post, passage_mm: Length = setting(), {LIMIT}": "passage_mm has no number, here or in a .toml file",
    f"post: Post, {LIMIT.replace('AtMost[Length]', '"AtMost[Length]"')}": (
        "max_tether_mm: write its type without quotes: max_tether_mm: AtMost[Length]"
    ),
}


@pytest.mark.parametrize(("takes", "words"), MISTAKES.items(), ids=range(1, len(MISTAKES) + 1))
def test_a_mistake_in_a_signature(tmp_path: Path, takes: str, words: str) -> None:
    file = tmp_path / "some.py"
    file.write_text(RULE.format(takes=takes, reading="passage_mm" if "passage_mm" in takes else "mm(200)"))
    # Both commands load a rule so, and the compiler looks at it before Python runs it.
    with pytest.raises(SchemaError) as refused:
        Loaded(None, file, kinds="tests.park.kinds")
    assert words in str(refused.value)
