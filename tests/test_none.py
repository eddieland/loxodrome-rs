"""The optional selector can have an explicit answer of none."""

from contextlib import closing
from copy import copy
from pathlib import Path

import pytest
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map


@pytest.mark.parametrize(("key", "reason"), [("corner", "missing_link"), ("age_group", "missing_value")])
def test_none_differs_from_unknown_and_from_a_named_value(key: str, reason: str) -> None:
    use = Use(Path("tests/park"))
    rule = copy(use.rule("net.tested"))
    rule.settings = f"""severity="error"
min_weight_kg=100
why="one child"
except=[{{where={{{key}=false}}, min_weight_kg=200}}]
"""
    net = {"geometry": [[0, 0], [1000, 1000]], "tested_with": 150}
    rows = {
        "crs": "OGC:CRS84",
        "units": {"net": {"tested_with": "kg"}},
        "corner": [{"id": "north", "part_of": None}],
        "net": [
            dict(net, id="blank", age_group=None, corner=None),
            dict(net, id="named", age_group="all", corner="north"),
            dict(net, id="unknown"),
        ],
    }
    with closing(Map.of_rows(use.schema, rows)), closing(Judge(use.schema, rule)) as judge:
        outcome = judge.all()
        [finding] = outcome.findings
        assert finding["subjects"] == ["blank"]
        assert finding["limit"]["where"] == {key: None}
        [gap] = outcome.gaps
        assert (gap["subjects"], gap["reason"], gap["about"]) == (["unknown"], reason, key)
