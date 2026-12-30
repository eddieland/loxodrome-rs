"""Compare pair rules with the explicit search, ownership test and emission."""

from contextlib import closing
from pathlib import Path

import pytest
from loxodrome.rules import SchemaError, core
from loxodrome.rules.check import check
from loxodrome.rules.run import Judge, Map

from tests.test_plain_build import SCHEMA, compile_rule

LOOP = '''from loxodrome.rules import (
    AtLeast, Done, Example, Length, Result, check, distance, draw, emit, fails, limit, meters, mm, near, rule,
)
from tests.park.kinds import Post

@rule("post.pair", version=1, reach=meters(2), horizon=meters(2), severity="error")
def post_pair(
    post: Post,
    min_apart_mm: AtLeast[Length] = limit(mm(1000), round_to=mm(1), why="Leave room"),
) -> Result:
    """Posts stand far enough apart."""
    for other in near(Post, post, meters(2)):
        if post.precedes(other):
            emit(other, check(distance(post, other) >= min_apart_mm, at=post, other=other))
    return Done()

EXAMPLES = [
    Example("Three pairs", [draw(Post, "C", [(1.5, 0)]), draw(Post, "B", [(0.5, 0)]), draw(Post, "A", [(0, 0)])],
            fails("A@B", mm(500), at=(0, 0), other=(0.5, 0))),
]
'''
ONCE = LOOP.replace("meters(2)):\n        if post.precedes(other):\n    ", "meters(2), once_per_pair=True):\n")
ROWS = {
    "crs": "OGC:CRS84",
    "post": [{"id": key, "geometry": [x, 0]} for key, x in [("C", 13500), ("B", 4500), ("A", 0)]],
}


def test_once_per_pair(tmp_path: Path) -> None:
    rule, wasm = compile_rule(tmp_path, ONCE)
    assert not check(SCHEMA, rule)
    host = core.WatchRule(SCHEMA.layout, wasm, [], 1)
    host.lay(SCHEMA.layout, "", "")
    assert host.check(SCHEMA.layout, core.rule_section(wasm)) == [("Three pairs", [])]
    with closing(Map.of_rows(SCHEMA, ROWS)), closing(Judge(SCHEMA, rule)) as judge:
        out = judge.all(record_passes=True)
        assert out.passed == ["post.pair/A@C", "post.pair/B@C"]
        assert [one["key"] for one in out.findings] == ["post.pair/A@B"]


def test_stop_after_first_partner(tmp_path: Path) -> None:
    source = ONCE.replace("    return Done()", "        break\n    return Done()")
    rule, wasm = compile_rule(tmp_path, source)
    with closing(Map.of_rows(SCHEMA, ROWS)), closing(Judge(SCHEMA, rule)) as judge:
        assert judge.all(record_passes=True).passed == ["post.pair/B@C"]
        host = core.WatchRule(SCHEMA.layout, wasm, [], 1)
        host.lay(SCHEMA.layout, "", "")
        assert host.check(SCHEMA.layout, core.rule_section(wasm)) == [("Three pairs", [])]


def test_once_needs_same_kind(tmp_path: Path) -> None:
    with pytest.raises(SchemaError, match="once_per_pair needs a thing"):
        compile_rule(tmp_path, ONCE.replace("near(Post, post,", "near(Post, post.place(),"))
