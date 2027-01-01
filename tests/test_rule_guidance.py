"""The messages and the repairs a rule author sees."""

import json
import os
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.clock import clock_from

PARK = Path("tests/park")
LOX = Path(".venv/bin/lox").resolve()


def park_copy(folder: Path, name: str) -> Path:
    shutil.copy(PARK / "schema.toml", folder)
    (folder / "rules").mkdir()
    (folder / "rules/__init__.py").touch()
    shutil.copy(PARK / f"rules/{name}.toml", folder / "rules")
    return Path(f"rules/{name}.py")


def test_an_unsigned_permit_has_a_reading_without_a_place(tmp_path: Path) -> None:
    rule = park_copy(tmp_path, "permit_signed")
    (tmp_path / rule).write_text((PARK / rule).read_text().replace("tests.park.kinds", "kinds"))
    rows = tmp_path / "map.json"
    rows.write_text('{"crs":"OGC:CRS84","permit":[{"id":"P","signed":false}]}')
    subprocess.run([LOX, "check", "."], cwd=tmp_path, check=True)
    args: list[str | Path] = [LOX, "judge", ".", "--map", rows]
    machine = subprocess.run([*args, "--json"], cwd=tmp_path, text=True, capture_output=True)
    assert machine.returncode == 4, machine.stderr
    report = json.loads(machine.stdout)
    [finding] = report["findings"]
    assert finding["key"] == "permit.signed/P" and finding["measured"] == 1
    assert finding["no_place"] is True and finding["at"] is None and finding["shown"] == {}
    assert report["gaps"] == report["stopped"] == []
    text = subprocess.run([*args, "--text"], cwd=tmp_path, text=True, capture_output=True)
    assert text.returncode == 4, text.stderr
    assert "permit.signed: P: no place: 1" in text.stdout


def test_try_names_the_source_of_unknown_incoming(tmp_path: Path) -> None:
    rows = {
        "crs": "OGC:CRS84",
        "net": [],
        "slide": [{"id": "S", "geometry": [[0, 0], [100, 0]]}],
        "post": [{"id": "P", "geometry": [0, 0]}],
    }
    data = tmp_path / "park.json"
    data.write_text(json.dumps(rows))
    text = subprocess.check_output([LOX, "try", PARK / "rules/post_load.py", "--map", data], text=True)
    assert "no verdict: 1 times unknown_incoming (S)" in text


@pytest.mark.parametrize("command", ["try", "fuzz"])
def test_link_annotation_and_helper_line(tmp_path: Path, command: str) -> None:
    rule = park_copy(tmp_path, "frame_posts")
    (tmp_path / rule).write_text('''from loxodrome.rules import AtMost, Example, Measured, draw, fails, rule

from kinds import Frame, Post, Slide
from words import count


@rule("frame.posts", version=1, limit=AtMost("max_posts"))
def frame_posts(frame: Frame) -> Measured:
    """Count posts."""
    return Measured(count(frame.posts))


POST = draw(Post, "P", [(0, 0)])
EXAMPLES = [
    Example("One", [POST, draw(Slide, "S", [(0, 0), (1, 0)], posts=["P"])]),
    Example(
        "Repeats count",
        [POST, draw(Slide, "S", [(0, 0), (1, 0)], posts=["P", "P", "P"])],
        fails("S", 3, at=(0, 0)),
    ),
]
''')
    helper = tmp_path / "words.py"
    source = """from loxodrome.rules import Links

from kinds import Post


def count(posts: Links[Post]) -> int:
    if len(posts) > 900:
        return 0
    return len(posts)
"""
    args = [str(LOX), command, str(rule)]
    if command == "fuzz":
        args.extend(["--cases", "2"])
    helper.write_text(source.replace("Links[Post]", "tuple[Post, ...]"))
    bad = subprocess.run(args, cwd=tmp_path, capture_output=True, text=True)
    assert bad.returncode == 2
    assert "words.py:6:" in bad.stderr
    assert "tuple[Post, ...]" in bad.stderr and "Links[Post]" in bad.stderr and "loxodrome.rules" in bad.stderr
    assert "a value is missing" not in bad.stderr

    helper.write_text(source)
    text = subprocess.check_output(args, cwd=tmp_path, text=True)
    report = json.loads(subprocess.check_output([*args, "--json"], cwd=tmp_path, text=True))
    branches = (report["rules"][0] if command == "fuzz" else report)["branches"]
    missed = branches["missing"]
    assert 5 < len(missed) < branches["total"]
    assert any("words.py:7 " in side for side in missed)
    assert text.index(f"reached {branches['total'] - len(missed)}/{branches['total']} branch sides") < text.index(
        "missed "
    )
    assert text.count("    missed ") == 5
    assert f"{len(missed) - 5} more missed branch sides" in text
    assert "missed words.py:7 " in text
    assert "--json" in text


def test_time_expired_inside_a_cycle_keeps_the_exact_map(tmp_path: Path) -> None:
    rule = park_copy(tmp_path, "post_depth")
    # A horizon above 12 makes the generator close the walk. Remove the
    # judge's stop so the parent must interrupt the very first judgement.
    source = (PARK / rule).read_text().replace("tests.park.kinds", "kinds").replace("HORIZON = 4", "HORIZON = 13")
    source = source.replace(
        '            if depth == HORIZON:\n                return Measured(depth).lower_bound("horizon", frame)\n', ""
    )
    (tmp_path / rule).write_text(source)
    # Give the compiled walk enough fuel that the wall clock always wins,
    # before the shrinker can start deleting rows.
    (tmp_path / "budgets.toml").write_text('["post.depth"]\ntimes = 20\nwhy = "Follow a long chain"\n')
    args = [str(LOX), "fuzz", str(rule), "--seed", "17", "--cases", "1", "--seconds", "0.1"]
    # The time starts when the worker has written down the map that it will judge.
    env = dict(os.environ, TMPDIR=str(tmp_path), PYTHONPATH=clock_from(tmp_path, "lox_fuzz_*/last-0.json"))
    result = subprocess.run([*args, "--json"], cwd=tmp_path, capture_output=True, text=True, env=env)
    assert result.returncode == 2
    [report] = json.loads(result.stdout)["rules"]
    assert "time expired judging a map" in report["incomplete"]
    assert report["seed"] == 17 and report["last"]["index"] == 0
    assert report["cases"] == report["refused"] == 0
    rows = report["last"]["map"]
    assert rows["corner"][-1]["part_of"] == rows["corner"][0]["id"]
    again = subprocess.run(args, cwd=tmp_path, capture_output=True, text=True, env=env)
    assert again.returncode == 2
    assert "seed 17" in again.stderr and "case 0" in again.stderr
    assert "0 maps   0 refused" in again.stderr
    line = next(line for line in again.stderr.splitlines() if line.startswith("printf "))
    assert json.loads(shlex.split(line)[2]) == rows
    assert "lox try rules/post_depth.py --map fuzz-17-0.json" in line
