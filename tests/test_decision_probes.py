"""The private Wasm copy observes the same jobs as the selected explanation."""

import base64
import json
from pathlib import Path

from loxodrome.rules import core
from loxodrome.rules.difference.record import _answers, compile_rule, stable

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


def test_live_probe_keeps_repeated_links_and_the_selected_map() -> None:
    built = compile_rule(PARK / "rules/post_near.py", make=False)
    layout, files = built["layout"], json.dumps(built["files"])
    observed, plain = ([base64.b64decode(built[name])] for name in ("observed", "plain"))
    data = json.loads((PARK / "results.json").read_text())
    data["slide"][1].update(id="A@/%2F#", posts=["Q", "P", "Q"])
    rows, key = json.dumps(data), "post.near/A%40%2F%252F%23/Q"
    full = json.loads(core.decisions(layout, rows, key, observed, files, 1))
    assert len(full["occurrences"]) == 2
    previous = core.selected()
    opened = core.open_map(layout)
    try:
        core.edit(rows)
        for independent in (False, True):
            seen = json.loads(core.live_decisions(layout, key, observed, files, 1, independent))
            answer = json.loads(core.live_decisions(layout, key, plain, files, 1, independent, record=False))
            assert stable(seen) == stable(full)
            assert _answers(seen) == _answers(answer)
            assert core.selected() == opened
        missing = json.loads(core.live_decisions(layout, "post.near/absent/Q", observed, files, 1, True))
        assert missing["status"] == "stopped" and "events" not in missing
        assert core.selected() == opened
    finally:
        core.drop_map(opened)
        core.select(previous)
