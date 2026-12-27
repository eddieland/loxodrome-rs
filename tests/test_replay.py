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
    """The post has no known age group. A is 498 mm away, B 995 mm and C 1659 mm."""
    # Literal expectations keep a shared encoding bug from passing the comparison.
    a = ("post.room/P%40%2F%25@A%40%2F%25", ["P@/%", "A@/%"])
    b = ("post.room/P%40%2F%25@B%2540%2F%40", ["P@/%", "B%40/@"])
    c = ("post.room/P%40%2F%25@C%2F%252F%40", ["P@/%", "C/%2F@"])
    cases = []
    for profile, fails, gaps in [
        (UNKNOWN, [a], [b]),
        (UNKNOWN.replace("1500", "1800"), [a], [b, c]),
        ("", [a, b], []),
        (BUSY, [a, b, c], []),
        (UNKNOWN, [a], [b]),
    ]:
        fresh = judge(USE, ROWS, profile, record_passes=True)
        assert fresh["passed"] == ([] if c in fails + gaps else [c[0]])
        assert fresh["tried"]["passed"] == []
        assert not fresh["stopped"]
        assert [(f["key"], f["subjects"]) for f in fresh["findings"]] == fails
        assert [(g["key"], g["subjects"]) for g in fresh["gaps"]] == gaps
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
    with closing(Map.of_rows(USE.schema, ROWS)), closing(Judge(USE.schema, counted)) as rule:
        rule.remember()
        for case in cases:
            rule.lay(profile=case["profile"])
            results = Lists()
            results.out.add(rule.all(record_passes=True))
            assert rule.all().passed is None
            assert sorted(calls) == ["P@/%", "Q"]
            assert {
                **results.said(),
                "problems": [],
                "builds": {"post.room": {"version": original.rule.version, "source": original.source}},
                "tried": Lists(record_passes=True).said(),
                "notes": [{"rule": "post.room", "text": text} for text in sorted(rule.notes())],
            } == case["fresh"]


if __name__ == "__main__":
    print(json.dumps(reviews()))
