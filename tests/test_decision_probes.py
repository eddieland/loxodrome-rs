"""The private Wasm copy observes the same jobs as the selected explanation."""

import base64
import json
from pathlib import Path

from loxodrome.rules import core
from loxodrome.rules.difference.record import compile_rule

PARK = Path("tests/park")


def test_decisions_keep_emissions_in_order_and_leave_the_answers_intact() -> None:
    rule = PARK / "rules/post_room.py"
    build = compile_rule(rule, make=False)
    layout, rows, key = build["layout"], (PARK / "results.json").read_text(), "post.room/P@C"
    modules = [base64.b64decode(build["observed"])]
    files = json.dumps(build["files"])
    seen = json.loads(core.decisions(layout, rows, key, modules, files, 1))
    events = seen.pop("events")
    assert seen == json.loads(core.explain(layout, rows, key, modules, files, 1))
    assert {e["call"] for e in events} == {1}
    assert any(e["kind"] == "branch" and e["taken"] for e in events)
    assert any(e["kind"] == "branch" and not e["taken"] for e in events)
    exits = [e for e in events if e["kind"] == "exit"]
    assert [e["key"] for e in exits] == ["post.room/P@A", "post.room/P@B", key, "post.room/P"]
    [read] = [e for e in events if e["op"] == "thing_distance" and e["other"] == "C"]
    assert read["code"] == exits[2]["code"] == {"file": str(rule), "line": 28}
    assert read["value"] == exits[2]["value"] and read["unit"] == exits[2]["unit"] == "mm"
    assert 1658 < exits[2]["value"] < 1659
    assert seen["occurrences"][0]["readings"][0]["measured"] == 1659
    assert exits[-1]["op"] == "nothing" and exits[-1]["code"]["line"] == 30
    modules = [base64.b64decode(build["plain"])]
    stripped = json.loads(core.decisions(layout, rows, key, modules, files, 1))
    assert stripped["status"] == "stopped" and "events" not in stripped
