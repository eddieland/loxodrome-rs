"""Compare a fractional clearance against every possible staffing arrangement."""

import random
from contextlib import closing
from copy import deepcopy
from fractions import Fraction
from pathlib import Path

from loxodrome.rules import Band, Length
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map

from tests.park_checks import Row


def test_fractional_clearance_with_unknown_staffing() -> None:
    use = Use(Path("tests/park"))
    for exact in (False, True):
        rule = deepcopy(use.rule("chute.band"))
        rule.rule.limit = Band("level_mm", "room_mm", Length, exact=exact)
        rng = random.Random(59701)
        with closing(Judge(use.schema, rule)) as judge:
            for _ in range(256):
                edge = rng.choice([1000, 1200, 2800, 3000])
                m, n = rng.randint(1, 8), rng.randint(1, 8)
                left, right = edge + rng.randint(-2, 2), edge + rng.randint(-2, 2)
                base = rng.choice([-2_000_000_000, 0, 500, -500, 2_000_000_000])
                staffed = rng.choice([True, False, None])
                a: Row = {"id": "A", "geometry": [[-m * 313, 0, left + base], [n * 313, 0, right + base]]}
                if staffed is not None:
                    a["staffed"] = staffed
                b = {"id": "B", "geometry": [[0, -101, base], [0, 101, base]]}
                rows = {"crs": "OGC:CRS84", "chute": [a, b]}

                # At x = 0 the common height datum cancels. A step of 313
                # nanodegrees projects to 34843 µm on this short walk.
                gap = Fraction(left * n + right * m, m + n)
                if not exact:
                    gap = Fraction(int(gap + Fraction(1, 2)))
                choices = [True, False] if staffed is None else [staffed]
                fails = [1200 < gap < 2800 if present else 1000 < gap < 3000 for present in choices]
                with closing(Map.of_rows(use.schema, rows)) as on:
                    assert not on.findings
                    said = judge.all(record_passes=True)
                    assert len(said.passed or []) == int(not any(fails)), (exact, rows, gap)
                    assert len(said.findings) == int(all(fails)), (exact, rows, gap)
                    assert len(said.gaps) == int(any(fails) and not all(fails)), (exact, rows, gap)
