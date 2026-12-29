"""Small hand calculations for the independent reference."""

from fractions import Fraction

from tests.everywhere.reference import Park, Row, rounded, steps


def test_arithmetic() -> None:
    assert rounded(Fraction(-3, 2)) == -2
    assert rounded(Fraction(1, 2)) == 1
    assert steps({"steps": [{"op": "floor", "k": 2}]}, -3) == -2
    assert steps({"steps": [{"op": "mod", "k": 2}]}, -3) == 1
    assert steps({"steps": [{"op": "loop", "k": 2}]}, -3, 5) == 0


def test_millimetres() -> None:
    # The same survey reads 4.125 mm. At 4 mm the default passes and exact fails.
    r = dict(family="units", limit=4, factor=8, offset=1)
    rows: Row = {
        "crs": "OGC:CRS84",
        "units": {"pit": {"depth": "m"}},
        "chute": [{"id": "C", "geometry": [[0, 0, 0], [9000, 0, 0]], "into": "D"}],
        "pit": [{"id": "D", "geometry": {"shell": [[0, 0], [9000, 0], [0, 9000]]}, "depth": 0.032}],
        "post": [],
    }
    assert Park(r, rows, False, False).run()["passed"] == ["park.check/C"]
    assert Park(dict(r, exact=True), rows, False, True).run()["findings"][0]["measured"] == 4.125
    rows["units"]["pit"]["depth"] = "mm"
    rows["pit"][0]["depth"] = Fraction("4.0005")
    exact = Park(dict(r, factor=1, offset=0, exact=True), rows, False, True).run()
    assert exact["pass_readings"][0]["readings"][0]["measured"] == 4


def test_rollback_and_short_circuit() -> None:
    # A later missing age cancels the first emission. A loop ending at the
    # first explicit null never asks for that age, but still loads the list.
    rows: Row = {
        "crs": "OGC:CRS84",
        "slide": [{"id": "S", "geometry": [[0, 0], [9000, 0]], "posts": ["P", "Q"]}],
        "post": [{"id": "P", "geometry": [0, 0], "age_group": None}, {"id": "Q", "geometry": [9000, 0]}],
        "pit": [],
    }
    r = dict(family="emit", limit=0, start=0, steps=[])
    emitted = Park(r, rows, False, True).run()
    assert not emitted["findings"] and not emitted["passed"]
    assert emitted["gaps"] == [dict(key="park.check/S", subjects=["S"], reason="missing_value", about="Q")]
    early = Park(dict(r, family="links"), rows, False, False).run()
    assert early["passed"] == ["park.check/S"]
    assert early["reads"] == {"S": ["P", "Q", "S"]}


def test_overflow_only_on_checked_product() -> None:
    r = dict(family="overflow", factor=2**31, limit=0)
    rows = {
        "crs": "OGC:CRS84",
        "slide": [{"id": "S", "geometry": [[0, 0], [9000, 0]], "posts": ["A", "B", "C"]}],
        "post": [{"id": name, "geometry": [0, 0]} for name in "ABC"],
        "pit": [],
    }
    assert Park(r, rows, False, False).run()["passed"] == ["park.check/S"]
    assert Park(r, rows, False, True).run() == {"stop": "overflow", "subject": "S"}


def test_unknown_cells_and_repeated_judgements() -> None:
    r = dict(family="pair", limit=1, steps=[])
    slide = dict(id="S", geometry=[[0, 0], [1, 0]], posts=["P"])
    rows: Row = {"slide": [slide], "post": [dict(id="P", geometry=[0, 0])], "pit": []}
    gap = dict(key="park.check/S/P", subjects=["S", "P"], reason="missing_value", about="P")
    sole = Park(r, rows, False, False).run()
    assert sole["gaps"] == [gap] and sole["not_in_data"] == {}

    rows["post"].append(dict(id="Q", geometry=[1, 0], age_group=None))
    slide["posts"] = ["P", "P", "Q"]
    repeated = Park(r, rows, False, False).run()
    assert repeated["gaps"] == [gap, gap]
    assert repeated["passed"] == ["park.check/S/Q"]


def test_link_count_requires_known_targets() -> None:
    slide = dict(id="S", geometry=[[0, 0], [1, 0]], posts=[])
    rows: Row = {"slide": [slide], "post": [dict(id="P", geometry=[0, 0])], "pit": []}
    for family in ("sum", "precision", "pair"):
        rule = dict(family=family, limit=0, fromPosts=True, factor=2**52)
        empty = Park(rule, rows, False, False).run()
        assert empty["gaps"] == [dict(key="park.check/S", subjects=["S"], reason="missing_link", about="posts")]

    slide["posts"] = ["lost", "P"]
    rule = dict(family="precision", limit=0, fromPosts=True, factor=2**52)
    broken = Park(rule, rows, False, True, True).run()
    assert broken["reads"] == {"S": ["S", "lost"]}
    assert broken["gaps"] == [
        dict(key="park.check/S", subjects=["S"], reason="schema", about="lost", cause="schema.missing_target/S@posts")
    ]
