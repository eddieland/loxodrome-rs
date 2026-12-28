"""A reference mismatch remains inspectable when it has no drawable example."""

import json
import sys
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from loxodrome.rules import SchemaError
from loxodrome.rules.fuzz import _print, compare, worker
from loxodrome.rules.fuzz.example import Drawing
from loxodrome.rules.fuzz.maps import Layout


def _report() -> dict[str, Any]:
    book = {"key": "book.check/B2", "measured": 1, "unit": "", "at": None}
    return {
        "rule": "book.check",
        "cases": 2,
        "seed": 7,
        "checks": {"against": 2},
        "exceptions": {"total": 0, "missing": []},
        "branches": {"total": 0, "missing": []},
        "faulty": False,
        "untried": [],
        "skipped": [],
        "intended": 0,
        "advice": [],
        "failure": {
            "index": 1,
            "check": "against",
            "map": {"crs": "OGC:CRS84", "book": [{"id": "B2", "digit": 3}]},
            "minimal": True,
            "actual": {"findings": [], "passed": ["book.check/B2"]},
            "expected": compare.findings([book], ""),
            "differences": [{"key": "book.check/B2", "actual": [], "expected": [["", 1]]}],
        },
    }


def _exercise(report: dict[str, Any], tmp_path: Path) -> dict[str, Any]:
    kind = {"name": "book", "class": "Book", "is": [], "number": 0, "properties": []}
    layout = Layout({"quantities": {}, "kinds": [kind]}, [{"rule": {}}])
    with (
        patch.object(worker, "Builds") as builds,
        patch.object(worker, "printed", return_value="{}"),
        patch.object(worker.core, "budgets", return_value={}),
        patch.object(worker, "Search") as search,
        patch.object(worker.numbers, "rebuild", return_value={}),
        patch.object(sys, "stdin", StringIO("go\n")),
    ):
        builds.return_value.root = tmp_path
        search.return_value.configure_mock(id="book.check", layout=layout, language=".py", command=None, literals=None)
        search.return_value.run.return_value = report
        options = {"work": str(tmp_path), "seconds": 1, "seed": 7}
        return worker.exercise(Path("rules/isbn.py"), options, StringIO())


def test_worker_keeps_witness_without_replay(tmp_path: Path) -> None:
    original = _report()
    original["incomplete"] = "time exhausted shrinking"
    result = json.loads(json.dumps(_exercise(json.loads(json.dumps(original)), tmp_path)))
    assert result["failure"] == original["failure"] | {"example": ""}
    assert result["incomplete"].startswith("time exhausted shrinking. example replay refused for book.check/B2")
    assert result["literals"] == {"unavailable": "module supplies no source numbers"}
    assert {k: result[k] for k in original if k not in ("failure", "incomplete")} == {
        k: v for k, v in original.items() if k not in ("failure", "incomplete")
    }
    text = StringIO()
    with redirect_stdout(text):
        _print(dict(result, file="rules/isbn.py", last=original["failure"]))
    assert "example replay refused" in text.getvalue()
    assert "lox try" not in text.getvalue() and "Example(" not in text.getvalue()


def test_worker_propagates_other_drawing_errors(tmp_path: Path) -> None:
    with patch.object(Drawing, "example", side_effect=SchemaError("invalid drawing")):
        with pytest.raises(SchemaError, match="invalid drawing"):
            _exercise(_report(), tmp_path)
