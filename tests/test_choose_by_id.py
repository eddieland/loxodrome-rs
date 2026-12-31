"""Judge rows chosen by table and id while the rules still see the rest of the map."""

from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules import SchemaError, core
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map, Outcome

from tests.test_plain_build import SCHEMA, compile_rule

USE = Use(Path("tests/park"))
CRS: dict[str, Any] = {"crs": "OGC:CRS84"}
#: A and B stand 17 cm apart, and C far from both.
POSTS = [{"id": key, "geometry": [x, 0]} for key, x in (("A", 0), ("B", 1527), ("C", 900_000))]
CLOSE: dict[str, Any] = {**CRS, "post": POSTS, "net": [], "slide": []}


def choose(rows: dict[str, Any], rule: str, ids: Any, **recording: bool) -> Outcome:
    with closing(Map.of_rows(USE.schema, rows)), closing(Judge(USE.schema, USE.rule(rule))) as judge:
        judge.some(ids, **recording)
        return judge.said()[0]


def whole(rows: dict[str, Any], rule: str) -> Outcome:
    with closing(Map.of_rows(USE.schema, rows)), closing(Judge(USE.schema, USE.rule(rule))) as judge:
        return judge.all(record_passes=True)


def keys(entries: list[dict[str, Any]]) -> list[str]:
    return [one["key"] for one in entries]


def slide(key: str, *posts: str) -> dict[str, Any]:
    return {"id": key, "geometry": [[0, 0], [36_000, 0]], "age_group": None, "posts": list(posts)}


def test_a_chosen_post_still_sees_its_neighbour() -> None:
    assert keys(whole(CLOSE, "post.clear").findings) == ["post.clear/A", "post.clear/B"]
    assert keys(choose(CLOSE, "post.clear", {"post": ["A"]}).findings) == ["post.clear/A"]
    # Without B on the map nothing is close to A.
    assert not choose({**CLOSE, "post": POSTS[:1]}, "post.clear", {"post": ["A"]}).findings


def test_numbers_still_choose() -> None:
    with closing(Map.of_rows(USE.schema, CLOSE)), closing(Judge(USE.schema, USE.rule("post.clear"))) as judge:
        a = next(n for n in core.subjects(judge.judges) if core.id_of(n) == "A")
        for numbers in ([a], iter([a]), dict.fromkeys([a])):
            judge.some(numbers)
            assert keys(judge.said()[0].findings) == ["post.clear/A"]
        judge.some([a, a])
        assert keys(judge.said()[0].findings) == ["post.clear/A"] * 2
        for nothing in ([], {}, {"post": []}):
            judge.some(nothing)
            assert vars(judge.said()[0]) == vars(Outcome())


def test_a_repeated_id_is_judged_once() -> None:
    chosen = choose(CLOSE, "post.clear", {"post": iter(["B", "A", "B"])})
    assert vars(chosen) == vars(choose(CLOSE, "post.clear", {"post": ["A", "B"]}))
    assert keys(chosen.findings) == ["post.clear/A", "post.clear/B"]


@pytest.mark.parametrize(
    ("ids", "why"),
    [
        ({"post": ["A", "Z", "Y"]}, "not on the map: post Z, post Y"),
        ({"slide": ["A"]}, "not on the map: slide A"),  # A post.
        ({"post": ["Z"], "slide": ["Y"]}, "not on the map: post Z, slide Y"),
        ({"posts": ["A"]}, "posts: expected a table of .*post"),
        ({"frame": ["A"]}, "frame: expected a table of .*net.*slide"),  # Its rows stand under net and slide.
        ({"post": "A"}, "post: give a list of ids, and an id is a text"),
        ({"post": [10]}, "post: give a list of ids, and an id is a text"),
        ({"post": None}, "post: give a list of ids, and an id is a text"),
    ],
)
def test_refuse_what_the_map_does_not_hold(ids: Any, why: str) -> None:
    with closing(Map.of_rows(USE.schema, CLOSE)), closing(Judge(USE.schema, USE.rule("post.clear"))) as judge:
        judge.some({"post": ["B"]})
        with pytest.raises(SchemaError, match=why):
            judge.some(ids)
        # Nothing of a refused choice was judged, and the earlier answer waits.
        assert keys(judge.said()[0].findings) == ["post.clear/B"]


def test_an_id_known_only_from_a_link_is_not_on_the_map() -> None:
    rows = {**CLOSE, "slide": [slide("S", "Q")]}
    with pytest.raises(SchemaError, match="not on the map: post Q"):
        choose(rows, "post.clear", {"post": ["Q"]})


def test_a_removed_post_is_not_on_the_map() -> None:
    with closing(Map.of_rows(USE.schema, CLOSE)) as on, closing(Judge(on.schema, USE.rule("post.clear"))) as judge:
        on.change({**CRS, "removed": ["A"]})
        with pytest.raises(SchemaError, match="not on the map: post A"):
            judge.some({"post": ["A"]})


def test_one_choice_serves_several_rules() -> None:
    rows = {**CLOSE, "slide": [slide("S", "C"), slide("T", "C")]}
    both = Outcome()
    for rule in ("post.clear", "post.near"):
        both.add(choose(rows, rule, {"post": ["A"], "slide": ["S"]}, record_passes=True, record_skips=True))
    # post.clear starts on posts and post.near on slides. Neither starts on what is meant for the other.
    assert keys(both.sorted().findings) == ["post.clear/A", "post.near/S/C"]
    assert both.passed == both.skipped == both.gaps == []
    assert vars(choose(rows, "post.clear", {"slide": ["S"]})) == vars(Outcome())


def test_a_link_belongs_to_the_row_that_names_it() -> None:
    rows = {**CLOSE, "slide": [slide("S", "A", "C", "A")], "net": [slide("N", "C")]}
    # The rule starts on Frame, so a slide and a net can be chosen by their own tables.
    chosen = choose(rows, "post.near", {"slide": ["S"]}, record_passes=True)
    assert keys(chosen.findings) == ["post.near/S/C"] and chosen.passed == ["post.near/S/A"] * 2
    assert keys(choose(rows, "post.near", {"net": ["N"]}).findings) == ["post.near/N/C"]
    # The far end of a link starts nothing.
    assert vars(choose(rows, "post.near", {"post": ["C"]})) == vars(Outcome())


def test_a_pair_whose_owner_is_not_chosen_leaves_a_gap() -> None:
    [found] = whole(CLOSE, "post.pair").findings
    assert found["key"] == "post.pair/A@B"
    assert choose(CLOSE, "post.pair", {"post": ["A"]}).findings == [found]
    late = choose(CLOSE, "post.pair", {"post": ["B"]}, record_passes=True)
    assert [(g["key"], g["reason"], g["about"]) for g in late.gaps] == [("post.pair/A@B", "owner_not_selected", "A")]
    assert not late.findings and late.passed == []


def test_a_pair_of_two_kinds_starts_on_the_first(tmp_path: Path) -> None:
    rule, _ = compile_rule(
        tmp_path,
        '''from loxodrome.rules import AtLeast, Length, Result, check, distance, limit, m, mm, pairs, rule
from tests.park.kinds import Pit, Post

@rule("post.pit", version=1, each=pairs(Post, Pit, within=m(2)), severity="error")
def post_pit(
    post: Post, pit: Pit, apart_mm: AtLeast[Length] = limit(mm(1000), round_to=mm(1), why="Land clear of posts")
) -> Result:
    """Posts stand clear of the sand."""
    return check(distance(post, pit) >= apart_mm, at=post)
''',
    )
    pit = {"id": "S", "geometry": {"shell": [[4500, 0], [9000, 0], [9000, 4500]]}}
    with closing(Map.of_rows(SCHEMA, {**CLOSE, "pit": [pit]})), closing(Judge(SCHEMA, rule)) as judge:
        found = judge.all().findings
        assert keys(found) == ["post.pit/A@S", "post.pit/B@S"]
        judge.some({"post": ["A"]})
        assert judge.said()[0].findings == found[:1]
        # Unlike the later end of a pair of one kind, the second kind starts nothing and leaves no gap.
        judge.some({"pit": ["S"]})
        assert vars(judge.said()[0]) == vars(Outcome())


def test_a_rejected_row_gives_its_gap() -> None:
    rows = {**CLOSE, "post": [*POSTS, {"id": "Bad"}]}
    [gap] = choose(rows, "post.load", {"post": ["Bad"]}).gaps
    assert (gap["key"], gap["cause"]) == ("post.load/Bad", "schema.geometry/Bad@geometry")


def test_an_id_in_two_tables_is_rejected_in_both() -> None:
    # Ids are unique across the map. post.load starts on posts and frame.posts on nets and slides.
    rows = {**CLOSE, "post": [*POSTS, {"id": "X", "geometry": [90_000, 0]}], "slide": [slide("X", "C")]}
    for rule, table, other in (("post.load", "post", "slide"), ("frame.posts", "slide", "post")):
        expected = [gap for gap in whole(rows, rule).gaps if gap["subjects"][0] == "X"]
        assert [gap["reason"] for gap in expected] == ["schema"]
        assert choose(rows, rule, {table: ["X"]}).gaps == expected
        assert choose(rows, rule, {"post": ["X"], "slide": ["X"]}).gaps == expected
        assert vars(choose(rows, rule, {other: ["X"]})) == vars(Outcome())
    # A rule that starts on both tables has one judgement for the id.
    rows = {**CLOSE, "net": [slide("X", "C")], "slide": [slide("X", "C")]}
    expected = whole(rows, "frame.posts").gaps
    assert expected and choose(rows, "frame.posts", {"net": ["X"], "slide": ["X"]}).gaps == expected


def test_an_omitted_table_is_named_and_not_refused() -> None:
    rows = {**CRS, "net": [], "post": POSTS}
    out = Outcome()
    for rule in ("post.near", "post.clear"):
        one = choose(rows, rule, {"post": ["A"], "slide": ["S"]})
        # Even a rule that starts elsewhere says that nobody looked for S.
        assert one.missing_tables == {"slide": ["post.near"] if rule == "post.near" else []}
        out.add(one)
    assert out.missing_tables == {"slide": ["post.near"]}
    assert choose(rows, "post.clear", {"post": ["A"], "slide": []}).missing_tables == {}
    assert choose({**CRS, "net": [], "slide": []}, "post.clear", {"post": ["A"]}).missing_tables == {
        "post": ["post.clear"]
    }


def test_every_choice_of_one_adds_up_to_all() -> None:
    rows = {**CLOSE, "post": [*POSTS, {"id": "Bad"}], "slide": [slide("S", "A", "C"), slide("T", "Gone")]}
    ids = {table: [row["id"] for row in rows[table]] for table in ("post", "slide")}
    for rule in ("post.clear", "post.load", "post.near", "frame.posts"):
        parts = Outcome()
        for table, some in ids.items():
            for one in some:
                parts.add(choose(rows, rule, {table: [one]}, record_passes=True))
        assert vars(parts.sorted()) == vars(whole(rows, rule).sorted())
        assert vars(choose(rows, rule, ids, record_passes=True).sorted()) == vars(parts)


def test_skips_and_passes_follow_the_choice(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = tmp_path / "gates"
    (folder / "rules").mkdir(parents=True)
    (folder / "schema.toml").write_text("""name = "gates"
version = 1
crs = "OGC:CRS84"
[kind.Gate]
about = "A way into the park."
[kind.Gate.seats]
holds = "whole number"
about = "Benches beside it."
""")
    (folder / "rules" / "seats.py").write_text('''from gates.kinds import Gate
from loxodrome.rules import AtMost, Result, Skip, check, limit, rule

@rule("gate.seats", version=1, severity="error")
def seats(gate: Gate, most: AtMost[int] = limit(3, why="Leave the way free")) -> Result:
    """Few benches stand beside a gate."""
    if gate.seats == 0:
        return Skip("no benches")
    return check(gate.seats <= most)
''')
    monkeypatch.chdir(tmp_path)
    use = Use(folder)
    gates = [{"id": key, "seats": seats} for key, seats in (("East", 0), ("North", 2), ("South", 9), ("West", 0))]
    with closing(Map.of_rows(use.schema, {**CRS, "gate": gates})):
        with closing(Judge(use.schema, use.rule("gate.seats"))) as judge:
            judge.some({"gate": ["West", "North"]}, record_passes=True, record_skips=True)
            with pytest.raises(SchemaError, match="said"):
                judge.some({"gate": ["South"]})
            out = judge.said()[0]
            assert out.passed == ["gate.seats/North"] and not out.findings
            assert [(one["key"], one["reason"]) for one in out.skipped or []] == [("gate.seats/West", "no benches")]
            judge.some({"gate": ["South", "West"]})
            out = judge.said()[0]
            assert keys(out.findings) == ["gate.seats/South"] and out.passed is out.skipped is None


def test_reading_the_ids_can_neither_break_nor_mix_a_choice() -> None:
    playground = Use(Path("example/playground"))
    with closing(Map.of_rows(USE.schema, CLOSE)) as on, closing(Judge(on.schema, USE.rule("post.clear"))) as judge:

        def nested() -> Iterator[str]:
            judge.some({"post": ["B"]}, record_passes=True)
            yield "A"

        with pytest.raises(SchemaError, match="said"):
            judge.some({"post": nested()})
        assert judge.said()[0].passed == []

        with closing(Map.of_rows(playground.schema, CRS)):
            with pytest.raises(SchemaError, match="post.clear: the open map has another schema"):
                judge.some({"post": ["A"]})
        on.use()
        judge.some({"post": ["A"]})
        assert keys(judge.said()[0].findings) == ["post.clear/A"]
