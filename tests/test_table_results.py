"""Arrow keeps result identity, including each end of a link and each emitted target."""

from contextlib import closing

import pytest
from loxodrome.ext.tables import to_arrow
from loxodrome.rules import SchemaError
from loxodrome.rules.run import Judge, Map, Outcome

from tests.test_combinations import rides, settings
from tests.test_numbers import RULE
from tests.test_results import ROWS, USE

pytest.importorskip("pyarrow")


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


def test_arrow_keeps_every_list_named_in_a_gap() -> None:
    out = Outcome()
    out.gaps.append(
        dict(
            rule="post.clear", key="post.clear/P", subjects=["P"], reason="missing_link", about="A", missing=["A", "B"]
        )
    )
    [row] = to_arrow(out).to_pylist()
    assert (row["about"], row["missing"]) == ("A", ["A", "B"])
