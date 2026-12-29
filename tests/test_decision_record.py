"""Verify recording and replay without rebuilding or reading the original sources."""

import json
from pathlib import Path

import pytest
from loxodrome.rules.difference.record import capture, compile_rule, load, replay, save, stable
from loxodrome.rules.errors import SchemaError

PARK = Path("tests/park")
RULE = PARK / "rules/post_room.py"


def test_two_revisions_survive_moving_the_recording(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    built = compile_rule(RULE, make=False)
    for status, profile in [("pass", None), ("finding", PARK / "room.toml")]:
        record = capture(built, "post.room/P@C", PARK / "results.json", profile)
        path = tmp_path / (status + ".loxdec")
        save(path, record)
        assert record["evidence"]["status"] == status
        assert ("profile" in record["build"]["files"]) == bool(profile)
        assert load(path) == record
    monkeypatch.chdir(tmp_path)
    second = load(Path("finding.loxdec"))
    assert stable(replay(second, second["rows"])["evidence"]) == stable(second["evidence"])
    [answer] = second["evidence"]["occurrences"]
    site = answer["code"]
    assert "distance_to" in built["sources"][site["file"]].splitlines()[site["line"] - 1]
    assert answer["ends"][0]["cases"][0]["limits"][0]["source"]["line"] == 3


def test_damaged_recording_or_report_is_not_evidence(tmp_path: Path) -> None:
    path = tmp_path / "bad"
    save(path, {"format": 1, "key": "park.room/P"})
    path.write_bytes(path.read_bytes().replace(b"room", b"walk"))
    with pytest.raises(SchemaError, match="intact"):
        load(path)
    path.write_text(json.dumps({"findings": []}))
    with pytest.raises(SchemaError, match="record"):
        load(path)
