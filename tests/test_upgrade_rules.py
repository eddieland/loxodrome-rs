import subprocess
import sys
from pathlib import Path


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
