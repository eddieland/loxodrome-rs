"""What an author reads after a likely mistake in the signature of a rule, in the words that check and try both show."""

import re
import subprocess
import sys
from pathlib import Path

import pytest
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.load import Loaded

from tests.test_settings_decorator import PARK, command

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
    f"posts: list[Post], {LIMIT}": "posts is a list, and a rule judges one thing at a time. Write posts: Post",
    f"post: Post | None, {LIMIT}": (
        "post is never None, because the rule runs only for what is there. Write post: Post"
    ),
    f"post: Pots, {LIMIT}": "the type of `post` is a kind by its own name, such as `slide: Slide`",
    f"chute: Chute, pit: Pit, {LIMIT}": (
        "the rule takes Chute and Pit. To judge both ends of a link, "
        "take chute: Chute, pit: Pit and write each=Chute.into on @rule"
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


ADVISED = '''from typing import Optional

from loxodrome.rules import AtMost, Example, Length, Result, check, draw, fails, limit, m, mm, pairs, rule, setting
from tests.park.kinds import Chute, Corner, Frame, Pit, Post, Slide, Weight


@rule("post.some{number}", version=1, {each}severity="error")
def some({takes}) -> Result:
    """Some number is small."""
    return check({reading} <= {limit})


EXAMPLES = [
    Example(
        "One",
        [
            draw(Chute, "C", [(0, 0), (1, 0)], into="P", corner="K"),
            draw(Corner, "K"),
            draw(Pit, "P", [(1, 0), (2, 0), (2, 1)]),
            draw(Slide, "S", [(0, 9), (0.301, 9)], posts=["Q"]),
            draw(Post, "Q", [(1, 1)]),
        ],
        fails({key}, {found}, at={at}),
    ),{more}
]
'''
#: Where the first subject of a key has its pin.
PINS = {"C": (0, 0), "K": (0, 0), "P": (1, 0), "Q": (1, 1), "S": (0, 9)}
#: What the rule takes before its limit, its `each=`, and the key of a finding once somebody did what the message says.
#: The parameter to change is the last one.
FOLLOW = [
    (["post"], "", "C"),
    (["post: 'Post'"], "", "Q"),
    (["post: list[Post]"], "", "Q"),
    (["post: Optional[Post]"], "", "Q"),
    (["slide: Slide", "length: Length"], "", "S"),
    (["slide: Slide", "length: Length | None"], "", "S"),
    (["slide: Slide", "lengths: list[Length]"], "", "S"),
    (["slide: Slide", "loads: list[Weight]"], "", "S"),
    (["slide: Slide", "load: Weight"], "", "S"),
    (["chute: Chute", "pit: Pit"], "", "C/P"),
    (["pit: Pit", "chute: Chute"], "", "C/P"),
    (["slide: Slide", "post: Post"], "", "S/Q"),
    (["post: Post", "slide: Slide"], "", "S/Q"),
    (["corner: Corner", "chute: Chute"], "", "C/K"),
    (["pit: Pit", "post: Post"], "", "P@Q"),
    (["chute: Chute", "pit: Pit"], "Frame.posts", "C/P"),
    (["pit: Pit", "chute: Chute"], "Chute.into", "C/P"),
    (["slide: Slide", "post: Post"], "Frame.posts", "S/Q"),
    (["chute: Chute"], "Chute.into", "C"),
    (["post: Post", "frame: Frame"], "Post.carries", "S/Q"),
    (["post: Post", "most = limit(3, why='Few')"], "", "Q"),
    (["post: Post", "most_mm = limit(mm(300), exact=True, why='Few')"], "", "Q"),
    (["post: Post", "most_mm: 'AtMost[Length]' = limit(mm(300), exact=True, why='Few')"], "", "Q"),
    (["post: Post", "most_mm: Optional[AtMost[Length]] = limit(mm(300), exact=True, why='Few')"], "", "Q"),
    (["post: Post", "most_mm: Optional[AtMost[Length]]"], "", "Q"),
]


def advised(number: int, takes: list[str], each: str, key: str) -> str:
    """The source of such a rule."""
    limit = next((one.split(":")[0].split(" ")[0] for one in takes if one.startswith("most")), "max_tether_mm")
    found = reading = "4" if limit == "most" else "mm(400)"
    more = ""
    if "length_mm" in str(takes):
        found, reading = "mm(301)", "max(slide.length(), length_mm)"
        more = 'Example("Short", [draw(Slide, "S", [(0, 0), (0.1, 0)], posts=[])]),'
    return ADVISED.format(
        number=number,
        each=f"each={each}, " if each else "",
        takes=", ".join([*takes, *([LIMIT] if limit == "max_tether_mm" else [])]),
        reading=reading,
        limit=limit,
        key=repr(key),
        at=PINS[key[0]],
        found=found,
        more=more,
    )


def follow(said: str, takes: list[str], each: str) -> tuple[list[str], str]:
    """Do literally what a message says."""
    if found := re.search(r"write each=(.*?) on @rule", said):
        each = found[1]
    elif "leave out each=" in said:
        each = ""
    if found := re.search(r"take (\w+: \w+), (\w+: \w+) and", said):
        return [found[1], found[2]], each
    if re.search(r"Take the (\w+) first, then the (\w+)", said):
        return takes[::-1], each
    *others, last = takes
    if found := re.search(r"(?:Write|write|quotes:|such as) (\w+: [^,]+?(?: = .*)?)(?:,|$)", said):
        default = "" if "=" in found[1] or " = " not in last else last[last.index(" = ") :]
        return [*others, found[1].replace('"…"', '"Short"').replace("…", "300") + default], each
    return (others if "does not fill in" in said else takes), each


def test_the_advice_leads_to_a_rule_that_check_accepts(tmp_path: Path) -> None:
    rules = tmp_path / PARK / "rules"
    rules.mkdir(parents=True)
    (rules.parent / "schema.toml").write_text((PARK / "schema.toml").read_text())
    for number, (takes, each, key) in enumerate(FOLLOW):
        (rules / f"some{number}.py").write_text(advised(number, takes, each, key))
    refused = command(tmp_path, "check", PARK, "--text", status=1)
    messages = dict(re.findall(r"^FAILS \S*some(\d+)\.py: (.*)$", refused, re.M))
    for number, (takes, each, key) in enumerate(FOLLOW):
        said = messages[str(number)].replace(" (after Ruff rewrites the file)", "")
        after = follow(said, takes, each)
        assert after != (takes, each), f"{takes} {each}: {said}"
        (rules / f"some{number}.py").write_text(advised(number, *after, key))
    said = command(tmp_path, "check", PARK, "--text", status=0)
    assert said.count("ok    post.some") == len(FOLLOW), said


def test_kinds_that_nothing_joins_hear_just_that(tmp_path: Path) -> None:
    file = tmp_path / "some.py"
    file.write_text(advised(0, ["corner: Corner", "pit: Pit"], "", "K"))
    with pytest.raises(SchemaError, match="the rule takes Corner and Pit, and no link joins them$"):
        Loaded(None, file, kinds="tests.park.kinds")


#: A helper that no rule calls has the first fault of mypy, the rule itself the one of the compiler.
TWO_FAULTS = '''from loxodrome.rules import AtMost, Length, Result, check, limit, mm, rule
from tests.park.kinds import Chute, Pit


def unused(pit: Pit) -> None:
    """Help nobody."""
    assert {helper}


@rule("chute.some", version=1, severity="error")
def some(chute: Chute, max_run_mm: AtMost[Length] = limit(mm(300), exact=True, why="Short")) -> Result:
    """Some chute is short."""
    if {test}:
        return check(chute.length() <= max_run_mm)
    return check(chute.length() <= max_run_mm)


EXAMPLES = []
'''


@pytest.mark.parametrize(
    ("helper", "test", "first", "advice"),
    [
        ("nowhere", "chute.length() > 0", 'Name "nowhere" is not defined', "For zero use Length.zero()"),
        ("pit.depht", "lenght(chute) > mm(1)", 'has no attribute "depht"', "lenght"),
    ],
)
def test_a_fault_in_a_helper_hides_no_advice(tmp_path: Path, helper: str, test: str, first: str, advice: str) -> None:
    rules = tmp_path / PARK / "rules"
    rules.mkdir(parents=True)
    (rules.parent / "schema.toml").write_text((PARK / "schema.toml").read_text())
    file = PARK / "rules/some.py"
    (tmp_path / file).write_text(TWO_FAULTS.replace("{helper}", helper).replace("{test}", test))
    checked = command(tmp_path, "check", PARK, "--text", status=1)
    tried = subprocess.run(
        [sys.executable, "-m", "loxodrome.rules.command", "try", file], cwd=tmp_path, text=True, capture_output=True
    )
    assert tried.returncode == 1
    assert first in tried.stderr and advice in tried.stderr, tried.stderr
    # Check has one line of mypy for each file. The repair of an operator comes first there.
    assert advice in checked and (first in checked or "For zero" in advice), checked
