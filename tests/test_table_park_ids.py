"""One source id can name both ends of a tether in different park tables."""

import random
from contextlib import closing
from pathlib import Path

import pytest
from loxodrome.ext.tables import Table, open_map
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge

pytest.importorskip("numpy")

CRS = "OGC:CRS84"


def test_rejected_tether_keeps_the_post_as_its_second_source() -> None:
    use = Use(Path("tests/park"))
    posts = Table({"id": [1], "geometry": [[0, 0]]}, crs=CRS)
    slides = Table({"id": ["1"], "geometry": [[[0, 0], [0, 0.00001]]], "posts": [[1]]}, crs=CRS)
    with closing(open_map(use.schema, recover=True, post=posts, slide=slides)):
        with closing(Judge(use.schema, use.rule("post.tether"))) as judge:
            [gap] = judge.all().gaps
            assert gap["subjects"] == ["1", "1"]
            assert gap["sources"] == [{"kind": "slide", "id": "1"}, {"kind": "post", "id": 1}]


def test_two_post_claimants_still_leave_the_target_unknown() -> None:
    use = Use(Path("tests/park"))
    posts = Table({"id": [1, "1"], "geometry": [[0, 0], [0.00002, 0]]}, crs=CRS)
    slides = Table({"id": ["1"], "geometry": [[[0, 0], [0, 0.00001]]], "posts": [[1]]}, crs=CRS)
    with closing(open_map(use.schema, recover=True, post=posts, slide=slides)):
        with closing(Judge(use.schema, use.rule("post.tether"))) as judge:
            [gap] = judge.all().gaps
            assert gap["sources"] == [{"kind": "slide", "id": "1"}, None]


def test_neither_claimant_is_a_post() -> None:
    use = Use(Path("tests/park"))
    frames = Table({"id": ["1"], "geometry": [[[0, 0], [0, 0.00001]]], "posts": [[1]]}, crs=CRS)
    with closing(open_map(use.schema, recover=True, net=frames, slide=frames)):
        with closing(Judge(use.schema, use.rule("post.tether"))) as judge:
            gaps = judge.all().gaps
            assert sorted(g["sources"][0]["kind"] for g in gaps) == ["net", "slide"]
            assert all(g["sources"][1] is None for g in gaps)


def test_overlapping_id_ranges() -> None:
    use = Use(Path("tests/park"))
    rng = random.Random(1304)
    with closing(Judge(use.schema, use.rule("post.tether"))) as judge:
        for _ in range(128):
            ids = rng.sample(range(30), rng.randint(1, 5))
            targets = [rng.choices(ids, k=rng.randint(1, 4)) for _ in ids]
            far = set(rng.sample(ids, rng.randrange(len(ids) + 1)))
            posts = {"id": ids, "geometry": [[0.00002 if i in far else 0, 0] for i in ids]}
            slides = {"id": list(map(str, ids)), "geometry": [[[0, 0], [0, 0.00001]]] * len(ids), "posts": targets}
            raw = {"post": Table(posts, crs=CRS), "slide": Table(slides, crs=CRS)}
            with pytest.raises(SchemaError, match="appears twice"):
                open_map(use.schema, **raw)
            with closing(open_map(use.schema, recover=True, **raw)) as on:
                assert len(on.findings) == 2 * len(ids)
                assert all(f["rule"] == "schema.duplicate_id" for f in on.findings)
                said = judge.all(record_passes=True)
                assert said.passed == [] and not said.findings
                expected = sorted((str(i), j) for i, links in zip(ids, targets) for j in links)
                assert sorted((g["sources"][0]["id"], g["sources"][1]["id"]) for g in said.gaps) == expected
            # Prefixing each kind makes all claims distinct. The far posts
            # are over 2 m away, beyond the 1.5 m limit.
            for recovery in (False, True):
                with closing(
                    open_map(
                        use.schema,
                        recover=recovery,
                        post=Table(posts, crs=CRS, prefix="P:"),
                        slide=Table(slides, crs=CRS, prefix="S:"),
                    )
                ) as on:
                    assert on.findings == []
                    said = judge.all(record_passes=True)
                    assert not said.gaps
                    assert said.passed == sorted(f"post.tether/S:{i}/P:{j}" for i, j in expected if j not in far)
                    assert [f["key"] for f in said.findings] == sorted(
                        f"post.tether/S:{i}/P:{j}" for i, j in expected if j in far
                    )
