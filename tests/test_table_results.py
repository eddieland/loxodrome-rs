"""Arrow keeps result identity, including each end of a link and each emitted target."""

from contextlib import closing
from pathlib import Path

import pytest
from loxodrome.ext.tables import to_arrow
from loxodrome.rules import SchemaError
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map, Outcome

from tests.test_combinations import rides, settings
from tests.test_numbers import RULE
from tests.test_results import ROWS, USE

pytest.importorskip("pyarrow")


def test_a_permit_has_no_wkb_point() -> None:
    park = Use(Path("tests/park"))
    rows = {"crs": "OGC:CRS84", "permit": [{"id": "P", "signed": False}]}
    with closing(Map.of_rows(park.schema, rows)), closing(Judge(park.schema, park.rule("permit.signed"))) as judge:
        [row] = to_arrow(judge.all(), geometry=True).to_pylist()
    assert row["key"] == "permit.signed/P" and row["no_place"] is True
    assert row["geometry"] is row["lon_ndeg"] is row["lat_ndeg"] is None


def test_a_shown_witness_on_a_gap_does_not_become_a_pin() -> None:
    outcome = Outcome()
    point = {"lon_ndeg": 123, "lat_ndeg": 456}
    outcome.gaps.append(
        dict(
            rule="walk.middle",
            key="walk.middle/S",
            subjects=["S"],
            reason="missing_value",
            about="path",
            shown={"middle": point},
        )
    )
    [row] = to_arrow(outcome, geometry=True).to_pylist()
    assert row["shown"] == [dict(name="middle", **point)]
    assert row["no_place"] is row["geometry"] is row["lon_ndeg"] is row["lat_ndeg"] is None


def test_arrow_findings_and_gaps_share_key_and_subjects() -> None:
    out = Outcome()
    with closing(Map.of_rows(USE.schema, ROWS)):
        for rule in USE.rules:
            with closing(Judge(USE.schema, rule)) as judge:
                out.add(judge.all())
    table = to_arrow(out, geometry=True)
    rows = table.to_pylist()
    assert "subject" not in table.column_names
    assert table.column("key").null_count == table.column("subjects").null_count == 0
    assert len([row for row in rows if row["rule"] == "post.room"]) == 2
    assert len([row for row in rows if row["status"] == "gap"]) == 4
    for row, original in zip(rows, out.findings + out.gaps, strict=True):
        assert (row["key"], row["subjects"]) == (original["key"], original["subjects"])
        if row["status"] == "gap":
            assert "subject" not in row
            assert row["reason"] == original["reason"]
            assert row["measured"] is None and row["geometry"] is None
        else:
            assert row["limit_certain"] == original["limit"]["certain"]
            assert row["limit_alternatives"] == original["limit"]["alternatives"]
            assert row["measured"] == original["measured"]
            assert row["geometry"] is not None
    out.gaps[0]["subject"] = "L"
    with pytest.raises(SchemaError, match="key and a subjects list"):
        to_arrow(out)
    del out.findings[0]["limit"]["certain"]
    with pytest.raises(SchemaError, match="certainty and alternatives"):
        to_arrow(out)


def test_arrow_names_the_limit_that_depends_on_a_flag() -> None:
    with closing(Map.of_rows(USE.schema, rides())), closing(Judge(USE.schema, RULE)) as judge:
        judge.lay(file=settings()[0])
        row = to_arrow(judge.all().sorted()).to_pylist()[0]
        assert row["subjects"] == ["ride00"]
        assert row["limit_name"] == "max_start_mm" and row["limit_certain"] is False
        assert row["limit_alternatives"] == ["max_end_mm"] and row["severity"] == "error"
