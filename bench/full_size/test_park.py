"""Small checks on the generator, independent of a rule build."""

import json
from pathlib import Path

from .park import TABLES, Row, district_count, faults, generate, origin


def test_replacements(tmp_path: Path) -> None:
    """A hundred replacements produce exactly the second ten thousand rows."""
    path = tmp_path / "park.json"

    def read(seed: int = 42, second: bool = False, edit: bool = False) -> dict[str, Row]:
        generate(path, 10000, seed, int(second or edit), edit)
        tables = json.loads(path.read_bytes())
        return {row["id"]: row for name in TABLES for row in tables[name]}

    first = read()
    assert len(first) == 10000
    assert first == read() and first != read(19)
    delta = read(edit=True)
    assert len(delta) == 100 and all(first[key] != row for key, row in delta.items())
    assert first | delta == read(second=True)
    assert sum("letter" not in row for key, row in first.items() if key.startswith("S")) == 300
    for key, row in first.items():
        if key.startswith("W"):
            assert 10 <= len(row["geometry"]) <= 200
            for other in row["ahead"]:
                assert row["geometry"][-1] == first[other]["geometry"][0]
    for night in (0, 1):
        assert [len(faults(n, night)) for n in (1000, 10000, 50000, 100000)] == [1, 6, 30, 60]


def test_distinct_sites_beyond_ten_million() -> None:
    """Extending the sweep must not stack towns on one another."""
    districts = district_count(35_000_000)
    assert len({origin(d, 42) for d in range(0, districts, 100)}) == 3500
    assert len(faults(districts, 0)) == 210
