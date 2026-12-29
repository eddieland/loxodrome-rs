"""Compare known, absent and bad evidence using the checkout's invented parks."""

from pathlib import Path
from typing import Any

from loxodrome.rules.load import Use

from example.judge import judge

BEAM = [[0, 0], [17966, 0]]


def _show(use: Use, **tables: Any) -> None:
    result = judge(use, {"crs": "OGC:CRS84", **tables}, record_passes=True)
    assert not result["stopped"] and not result["problems"]
    print(
        [(f["key"], f.get("measured")) for f in result["findings"]],
        [(g["rule"], g["reason"], g.get("cause")) for g in result["gaps"]],
        result["passed"],
    )


def main() -> None:
    """Show the findings, gaps and recorded passes, in that order."""
    play = Use(Path("example/playground"))
    swings: list[dict[str, Any]] = [
        {},
        {"seats": 0},
        {"seats": 2},
        {"seats": 2, "age_group": None},
        {"seats": 2, "age_group": "toddlers"},
        {"seats": 2, "age_group": "teens"},
        {"seats": -1},
        {"seats": None},
    ]
    for fields in swings:
        print(fields, end=" ")
        _show(play, swing=[dict(id="S", geometry=BEAM, **fields)])

    park = Use(Path("tests/park"))
    park.rules = [park.rule(name) for name in ["frame.sheet", "frame.posts", "post.load"]]
    slides: list[dict[str, Any]] = [{}, {"posts": []}, {"posts": ["P", "Q", "P"]}, {"posts": ["P"]}]
    for posts in slides:
        print(posts, end=" ")
        _show(
            park,
            net=[],
            slide=[dict(id="S", geometry=BEAM, age_group="all", **posts)],
            post=[dict(id="P", geometry=[0, 0])],
        )


if __name__ == "__main__":
    main()
