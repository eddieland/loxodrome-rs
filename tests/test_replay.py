"""One post, three emitted distances. Supply independent reports to tests/pieces.mjs."""

import json
from contextlib import closing
from copy import copy
from pathlib import Path
from typing import Any

from loxodrome.rules import Measured
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map

from example.judge import Lists, judge
from tests.park.kinds import Post

PARK = Path("tests/park")
USE = Use(PARK, only=PARK / "rules/post_room.py")
ROWS = json.loads((PARK / "three.json").read_text())
UNKNOWN = (PARK / "room-unknown.toml").read_text()
BUSY = (PARK / "room.toml").read_text()


def reviews() -> list[dict[str, Any]]:
    """P has no known age group. A is 498 mm away, B 995 mm and C 1659 mm."""
    cases = []
    for profile, fails, gaps in [
        (UNKNOWN, "A", "B"),
        (UNKNOWN.replace("1500", "1800"), "A", "BC"),
        ("", "AB", ""),
        (BUSY, "ABC", ""),
        (UNKNOWN, "A", "B"),
    ]:
        fresh = judge(USE, ROWS, profile)
        assert not fresh["stopped"]
        assert [f["key"] for f in fresh["findings"]] == [f"post.room/P/{target}" for target in fails]
        assert [g["key"] for g in fresh["gaps"]] == [f"post.room/P/{target}" for target in gaps]
        cases.append({"profile": profile, "fresh": fresh})
    return cases


def test_replay_all_three_without_calling_the_rule_again() -> None:
    original = USE.rule("post.room")
    counted = copy(original)
    calls = []

    def measure(post: Post) -> Measured:
        calls.append(post.id)
        return original.judge(post)

    counted.judge = measure
    cases = reviews()
    with closing(Map.of_rows(USE.schema, ROWS)) as data, closing(Judge(USE.schema, counted)) as rule:
        rule.remember()
        for case in cases:
            rule.lay(profile=case["profile"])
            results = Lists()
            results.out.add(rule.all())
            assert sorted(calls) == ["P", "Q"]
            assert {
                **results.said(),
                "problems": data.problems,
                "tried": Lists().said(),
                "notes": [{"rule": "post.room", "text": text} for text in sorted(rule.notes())],
            } == case["fresh"]


if __name__ == "__main__":
    print(json.dumps(reviews()))
