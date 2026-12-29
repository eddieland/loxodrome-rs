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


def test_blocked_link_read_is_a_gap_at_the_read() -> None:
    rule = PARK / "rules/chute_ends.py"
    build = compile_rule(rule, make=False)
    chute = {"id": "C", "geometry": [[0, 0, 2000], [20000, 0, 500]], "into": "Z", "is_wet": False}
    rows = json.dumps({"crs": "OGC:CRS84", "chute": [chute], "pit": []})
    modules = [base64.b64decode(build["observed"])]
    seen = json.loads(core.decisions(build["layout"], rows, "chute.ends/C", modules, json.dumps(build["files"]), 1))
    assert seen["status"] == "gap"
    exit_event = seen["events"][-1]
    assert (exit_event["op"], exit_event["code"]["file"], exit_event["code"]["line"]) == ("gap", str(rule), 19)


def test_exchange_only_in_the_selected_replay() -> None:
    build = compile_rule(PARK / "rules/post_room.py", make=False)
    rows = (PARK / "results.json").read_text()
    modules = [base64.b64decode(build["observed"])]

    def replay(edits: object) -> dict[str, object]:
        files = json.dumps({**build["files"], "experiment": edits})
        result: dict[str, object] = json.loads(
            core.decisions(build["layout"], rows, "post.room/P@C", modules, files, 1)
        )
        return result

    site = {
        "op": "thing_distance",
        "id": "P",
        "other": "C",
        "code": {"file": str(PARK / "rules/post_room.py"), "line": 28},
    }
    change = {"site": site, "visit": 0, "expected": 1658614.0, "give": 1300000.0}
    original = replay(None)
    assert original["status"] == "pass" and "experiment" not in original
    assert replay([change])["status"] == "finding"
    assert replay([dict(change, visit=1)])["status"] == "pass"
    assert replay([dict(change, expected=1)])["status"] == "pass"
    assert replay(None)["status"] == "pass"
