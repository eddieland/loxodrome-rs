"""Arrow keeps result identity, including each end of a link and each emitted target."""

from contextlib import closing

import pytest
from loxodrome.rules.run import Judge, Map, Outcome

from tests.test_results import ROWS, USE

pytest.importorskip("pyarrow")
tables = pytest.importorskip("loxodrome.ext.tables")


def test_arrow_report_preserves_both_shapes() -> None:
    out = Outcome()
    with closing(Map.of_rows(USE.schema, ROWS)):
        for rule in USE.rules:
            with closing(Judge(USE.schema, rule)) as judge:
                out.add(judge.all())
    rows = tables.to_arrow(out, geometry=True).to_pylist()
    assert len([row for row in rows if row["rule"] == "post.room"]) == 2
    assert len([row for row in rows if row["status"] == "gap"]) == 4
    for row, original in zip(rows, out.findings + out.gaps, strict=True):
        assert (row["key"], row["subjects"]) == (original["key"], original["subjects"])
        if row["status"] == "gap":
            assert row["subject"] == row["subjects"][0]
            assert row["reason"] == original["reason"]
            assert row["measured"] is None and row["geometry"] is None
        else:
            assert row["measured"] == original["measured"]
            assert row["geometry"] is not None
