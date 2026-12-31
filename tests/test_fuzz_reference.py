"""A command that stays up must answer exactly the map it was sent."""

import json
import subprocess
import sys
from pathlib import Path
from time import monotonic
from typing import Any
from unittest.mock import patch

import pytest
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.fuzz import reference
from loxodrome.rules.fuzz.reference import Reference

LOX = Path(".venv/bin/lox")
SOURCE = "tests/park/rules/frame_posts.py"
EXAMPLE = Path("example/reference.py").read_text()
READ = """import json, sys
request = json.loads(sys.stdin.readline())
reply = json.dumps({"id": request["id"], "findings": []})
"""


def run(program: Path, *options: str, status: int, cases: int = 1) -> dict[str, Any]:
    result = subprocess.run(
        [
            LOX,
            "fuzz",
            SOURCE,
            "--against",
            f'stream:{sys.executable} "{program}"',
            "--json",
            "--cases",
            str(cases),
            *options,
        ],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == status, result.stdout + result.stderr
    [report] = json.loads(result.stdout)["rules"]
    if status == 2:
        assert program.name in (report.get("error") or report["incomplete"])
    return dict(report)


def test_slow_start_once_for_twenty_maps(tmp_path: Path) -> None:
    program = tmp_path / "slow reference.py"
    starts = tmp_path / "starts"
    # Start a real stream, charging it more than the default allowance
    # for a one-shot command before writing even the first request.
    program.write_text(EXAMPLE)
    command = Reference([sys.executable, str(program)], True, None)
    with patch.object(reference, "monotonic", side_effect=lambda: 3.5 if command.process else 0.0):
        try:
            command.ask({"slide": [], "net": []}, 60.0, "")
            command.finish(60.0)
        finally:
            command.close()

    program.write_text(f"open({str(starts)!r}, 'a').write('x')\n" + EXAMPLE)
    report = run(program, "--seconds", "60", cases=20, status=0)
    assert report["checks"]["against"] == 20
    assert starts.read_text() == "x"


def test_starting_a_command_counts_against_both_limits() -> None:
    command = Reference([sys.executable, "-c", "print('[]')"], False, None)
    with patch.object(reference, "monotonic", side_effect=[0.0, 3.5]):
        with pytest.raises(SchemaError, match="timed out"):
            command.ask({}, 60.0, "")
    command = Reference(command.args, False, 6.0)
    with patch.object(reference, "monotonic", side_effect=[0.0, 3.5]):
        command.ask({}, 60.0, "")
    with patch.object(reference, "monotonic", side_effect=[0.0, 3.5]):
        with pytest.raises(SchemaError, match="timed out"):
            command.ask({}, 3.0, "")


@pytest.mark.parametrize(
    "body",
    [
        "print('debug', flush=True)",
        "print(reply + '\\n' + reply, flush=True)",
        "print(reply, flush=True)\nsys.stdin.read()\nprint(reply)",
        "print(reply, end='')",
        "print('[]')",
        "print(json.dumps({'id': 'wrong', 'findings': []}))",
        "print(json.dumps({'id': request['id'], 'findings': [False]}))",
        "print(reply, flush=True)\nsys.stdin.read()\nsys.exit(7)",
    ],
)
def test_bad_reply_names_the_reference(tmp_path: Path, body: str) -> None:
    program = tmp_path / "broken.py"
    program.write_text(READ + body)
    run(program, status=2)


def test_stale_answer_during_reduction_cannot_change_a_witness(tmp_path: Path) -> None:
    program = tmp_path / "late.py"
    sent = tmp_path / "park.json"
    program.write_text(
        READ
        + f"open({str(sent)!r}, 'w').write(json.dumps(request['map']))\n"
        + """print(json.dumps({"id": request["id"], "findings": [{"key": "extra", "measured": 1}]}), flush=True)
sys.stdin.readline()
print(reply, flush=True)
"""
    )
    report = run(program, status=2)
    assert "wrong reply id" in report["incomplete"]
    failure = report["failure"]
    assert report["incomplete"].startswith(failure["error"] + ". example replay refused for extra")
    assert failure["map"] == json.loads(sent.read_text())
    assert failure["expected"]["findings"][0]["key"] == "extra"
    assert failure["actual"] and failure["differences"]
    assert not failure["minimal"] and failure["example"] == "" and "imports" not in failure


def test_only_one_restart_for_the_entire_search(tmp_path: Path) -> None:
    program = tmp_path / "dies.py"
    record = tmp_path / "maps"
    program.write_text(READ + f"open({str(record)!r}, 'a').write(json.dumps(request) + '\\n')\nsys.exit(9)\n")
    assert "restart" in run(program, status=2)["error"]
    first, retry = map(json.loads, record.read_text().splitlines())
    assert first["map"] == retry["map"]
    assert first["id"] != retry["id"]
    marker = tmp_path / "once"
    program.write_text(
        f"""from pathlib import Path
marker = Path({str(marker)!r})
if not marker.exists():
    marker.touch()
    raise SystemExit(7)
"""
        + EXAMPLE
    )
    assert run(program, status=0, cases=4)["checks"]["against"] == 4


@pytest.mark.parametrize("limit", ["0", "-1", "nan", "inf"])
def test_reference_seconds_must_be_positive_and_finite(limit: str) -> None:
    result = subprocess.run(
        [LOX, "fuzz", SOURCE, "--against", "stream:x", "--reference-seconds", limit], text=True, capture_output=True
    )
    assert result.returncode == 2
    assert "--reference-seconds must be positive and finite" in result.stderr


def test_partial_reply_has_a_deadline(tmp_path: Path) -> None:
    program = tmp_path / "stuck.py"
    program.write_text(READ + "import time\nprint(reply, flush=True, end='')\ntime.sleep(60)\n")
    assert "timed out" in run(program, "--reference-seconds", "0.3", status=2)["error"]


def test_a_full_pipe_is_also_bounded(tmp_path: Path) -> None:
    program = tmp_path / "no_input.py"
    program.write_text("import time\ntime.sleep(20)")
    command = Reference([sys.executable, str(program)], True, 0.3)
    try:
        with pytest.raises(SchemaError, match="no_input.py timed out"):
            command.ask({"data": "x" * 2_000_000}, monotonic() + 10, "")
    finally:
        command.close()


def test_null_pin_from_a_command_keeps_the_park_comparison(tmp_path: Path) -> None:
    program = tmp_path / "count.py"
    program.write_text("""import json, sys
rows = json.load(sys.stdin)
print(json.dumps([{"key": "frame.posts/" + row["id"], "measured": 3, "at": None} for row in rows["net"]]))
""")
    result = subprocess.run(
        [LOX, "fuzz", SOURCE, "--against", f'cmd:{sys.executable} "{program}"', "--cases", "1", "--json"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 2, result.stdout + result.stderr
    [report] = json.loads(result.stdout)["rules"]
    failure = report["failure"]
    assert failure["check"] == "against" and "null pin" in report["incomplete"]
    assert failure["example"] == "" and "imports" not in failure
    key = failure["differences"][0]["key"]
    assert any("frame.posts/" + row["id"] == key for row in failure["map"]["net"])
    assert any(f["key"] == key and f["at"] is None for f in failure["expected"]["findings"])
    assert not failure["actual"]["findings"]
