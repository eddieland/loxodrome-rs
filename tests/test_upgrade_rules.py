import json
import subprocess
import sys
from pathlib import Path

import pytest


def test_upgrade(tmp_path: Path) -> None:
    folder = tmp_path / "rules"
    folder.mkdir()
    for suffix, call in [
        ("py", 'no_verdict("S/P", "missing_thing")'),
        ("ts", 'noVerdict("S/P", "missing_thing")'),
        ("rs", 'example("absent", [slide()]).no_verdict("S/P", "missing_thing")'),
    ]:
        comment = "#" if suffix == "py" else "//"
        lines = f"{comment} {call}\r\n{call}\r\n"
        (folder / f"near.{suffix}").write_bytes(lines.encode())
    other = folder / "other.py"
    other.write_text('raise NoVerdict("missing_thing", slide)\n')
    before = {p: p.read_bytes() for p in folder.iterdir()}
    command = [sys.executable, "-m", "loxodrome.rules.command", "upgrade", str(tmp_path)]
    preview = subprocess.check_output(command)
    assert preview.count(b'"schema"') == 3
    assert preview.count(b"+++ ") == 3
    assert before == {p: p.read_bytes() for p in folder.iterdir()}
    assert subprocess.check_output([*command, "--write"]) == preview
    assert other.read_bytes() == before[other]
    for p, data in before.items():
        if p != other:
            assert p.read_bytes() == b"schema".join(data.rsplit(b"missing_thing", 1))
    assert not subprocess.check_output(command)


def test_read_before_write(tmp_path: Path) -> None:
    rules = tmp_path / "rules"
    rules.mkdir()
    good = rules / "a.py"
    good.write_text('no_verdict("N", "missing_thing")\n')
    bad = rules / "z.py"
    bad.write_text("if (")
    command = [sys.executable, "-m", "loxodrome.rules.command", "upgrade", str(tmp_path), "--write"]
    for _ in range(2):
        result = subprocess.run(command, capture_output=True)
        assert result.returncode == 2 and b"z.py" in result.stderr
        assert "missing_thing" in good.read_text()
        bad.unlink()
        bad.symlink_to(good)


def test_missing_target_examples(tmp_path: Path) -> None:
    """Reintroduce the six old expectations, then recover the exact sources built by test-frozen."""
    rules = tmp_path / "rules"
    rules.mkdir()
    originals = {}
    for name in ("chute_ends", "post_near"):
        for suffix in ("py", "ts", "rs"):
            file = f"{name}.{suffix}"
            text = (Path("tests/frozen/rules") / file).read_bytes()
            old = text.replace(b'"schema"', b'"missing_thing"')
            assert old != text
            (rules / file).write_bytes(old)
            originals[file] = text
    subprocess.run([sys.executable, "-m", "loxodrome.rules.command", "upgrade", str(tmp_path), "--write"], check=True)
    assert {f.name: f.read_bytes() for f in rules.iterdir()} == originals


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    # The released loxodrome 0.1.0 wheel wrote the fixture with lox judge . --map map.json.
    (tmp_path / "schema.toml").write_text(
        """\
name = "garden"
version = 1
crs = "OGC:CRS84"

[kind.Post]
about = "A support."
[kind.Post.seats]
links = "Seat"
reverse = "posts"
about = "Seats on this support."

[kind.Seat]
about = "A seat."
[kind.Seat.posts]
links = "Post"
about = "Its supports."
[kind.Seat.geometry]
holds = "point"
required = false
about = "The position when surveyed."
"""
    )
    kinds = tmp_path / "kinds.py"
    kinds.write_bytes(Path("tests/kinds-0.1.0.py.txt").read_bytes())
    return kinds


def test_judge_fresh_checkout(checkout: Path) -> None:
    folder = checkout.parent
    rules = folder / "rules"
    rules.mkdir()
    (rules / "seat_load.py").write_text(
        '''\
from loxodrome.rules import AtMost, Example, Measured, draw, fails, rule

from kinds import Post, Seat


@rule("seat.load", version=1, limit=AtMost("max_posts"))
def seat_load(seat: Seat) -> Measured:
    """Count supports."""
    return Measured(len(seat.posts))


S = draw(Seat, "S", [(0, 0)], posts=["P"])
EXAMPLES = [Example("One", [S, draw(Post, "P")], fails("S", 1, at=(0, 0)))]
'''
    )
    (rules / "seat_load.toml").write_text('severity = "error"\nmax_posts = 0\nwhy = "No support here."\n')
    (folder / "map.json").write_text(
        '{"crs":"OGC:CRS84","seat":[{"id":"S","geometry":[0,0],"posts":["P"]}],"post":[{"id":"P"}]}\n'
    )
    others = [folder / "kinds.ts", folder / "kinds.rs"]
    for other in others:
        other.write_text("// local")
    assert not (folder / "__pycache__").exists()
    result = subprocess.run(
        [Path(".venv/bin/lox").resolve(), "judge", ".", "--map", "map.json", "--json"],
        cwd=folder,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 4, result.stderr
    assert len(result.stderr.splitlines()) <= 1
    assert [item["key"] for item in json.loads(result.stdout)["findings"]] == ["seat.load/S"]
    assert "class Seat(Point)" in checkout.read_text()
    assert all(other.read_text() == "// local" for other in others)


@pytest.mark.parametrize("changed", ["body", "schema"])
def test_leave_unverified_old_kinds_alone(checkout: Path, changed: str) -> None:
    path = checkout if changed == "body" else checkout.with_name("schema.toml")
    path.write_text(path.read_text().replace("A support.", "A local support."))
    original = checkout.read_bytes()
    result = subprocess.run(
        [Path(".venv/bin/lox").resolve(), "check", ".", "--text"],
        cwd=checkout.parent,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 2
    assert "kinds.py" in result.stderr and "lox check ." in result.stderr
    assert checkout.read_bytes() == original
