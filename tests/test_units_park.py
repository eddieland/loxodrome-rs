"""Run both editions of the five park rules through Python and the native Wasm host."""

import json
from contextlib import closing
from copy import copy
from importlib import import_module
from pathlib import Path
from typing import Any

from loxodrome.rules import settings
from loxodrome.rules.check import check
from loxodrome.rules.load import Loaded, Use
from loxodrome.rules.run import Map

from tests.test_plain_park import build, compiled, interpreted
from tests.test_settings_decorator import PARK


def verdicts(report: dict[str, Any]) -> dict[str, Any]:
    """Compare outcomes, including where each finding points and the evidence for gaps."""
    return {
        "passed": report["passed"],
        "findings": [
            {key: value for key, value in finding.items() if key in ("key", "at", "shown", "severity", "measured")}
            for finding in report["findings"]
        ],
        "gaps": report["gaps"],
        "not_in_data": report["not_in_data"],
        "tried": report["tried"],
        "notes": report["notes"],
    }


def test_all_park_maps(tmp_path: Path) -> None:
    old = Use(PARK)
    new = copy(old)
    new.rules = []
    for file in sorted(Path("tests/units/rules").glob("*.py")):
        module = import_module(".".join(file.with_suffix("").parts))
        new.rules.append(Loaded(module, file, settings.read(file)))
    old.rules = [old.rule(one.rule.id) for one in new.rules]
    assert len(new.rules) == 5
    for rule in new.rules:
        assert not check(new.schema, rule)
    before, after = build(old, tmp_path), build(new, tmp_path)
    for path in sorted(PARK.glob("*.json")):
        rows = path.read_text()
        reports = []
        with closing(Map.of_rows(old.schema, rows)) as on:
            for use, modules in ((old, before), (new, after)):
                python = json.loads(interpreted(use, rows, ""))
                guest = json.loads(compiled(on, "", modules))
                for key in ("passed", "pass_readings", "findings", "gaps", "not_in_data", "tried", "notes"):
                    assert python.get(key) == guest.get(key), (path, key)
                if use is new:
                    units = {
                        "chute.grade": "mm/m",
                        "chute.steep": "mm/m",
                        "pit.size": "dm2",
                        "pit.sides": "mm",
                        "chute.ends": "mm",
                    }
                    for finding in python["findings"]:
                        if finding["rule"] in units:
                            assert finding["unit"] == units[finding["rule"]]
                reports.append(verdicts(python))
        assert reports[0] == reports[1], path
