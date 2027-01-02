"""The Rust command against the Python one, byte for byte.

Both run in folders of the same name. The Python one has the sources and the
Rust one the modules built from them. `docs/rust-command.md` gives the reason
for each difference that is removed here before the comparison.
"""

import json
import os
import pty
import re
import select
import shlex
import shutil
import subprocess
import sys
import time
import zlib
from collections.abc import Iterator
from pathlib import Path
from struct import pack
from typing import Any

import pytest
from loxodrome import console
from loxodrome.rules import core

from tests.test_pairs import LOOP, ONCE, PAIR

pytestmark = pytest.mark.usefixtures("rust_command")

LOX = Path(sys.executable).with_name("lox")
RUST = Path("target/debug/lox-rs").resolve()
PARK = Path("tests/park").resolve()
KEPT = sorted(Path("tests").resolve().glob("*.lox"))
PUBLISHING = ("--address", "--allow-http", "--artifact", "--dry-run", "--title", "--to")
SHELLS = ("bash", "zsh", "fish")
SCHEMAS = ("tests/survey", "example/playground", "tests/frozen", "tests/notices")
MAPS = sorted(file.name for file in PARK.glob("*.json"))

DEEP = '''from loxodrome.rules import AtMost, Example, Length, Measured, draw, fails, mm, rule

from kinds import Bin


@rule("bin.deep", version=1, severity="warning", TRIALlimit=AtMost("max_level_mm", Length, value=LIMIT, range=(1, 900), why="Try it."))
def bin_deep(bin: Bin) -> Measured:
    """Is the bin deep?"""
    count = 0
    while bin.level > mm(900) and count < 4_000_000_000:
        count += 1
    return Measured(bin.level)


EXAMPLES = [
    Example("Low", [draw(Bin, "A", [(0, 0)], level=mm(LOW))]),
    Example("Deep", [draw(Bin, "A", [(0, 0)], level=mm(850))], fails("A", mm(850), at=(0, 0))),
]
'''


class Pair:
    """The same project for both commands."""

    def __init__(self, folder: Path, use: str = ".") -> None:
        self.python, self.rust, self.use = folder / "python" / "place", folder / "rust" / "place", use
        for side in (self.python, self.rust):
            (side / use).mkdir(parents=True)

    def build(self) -> None:
        """Judge once, which compiles, and give the modules to the other side."""
        done = subprocess.run([LOX, "compile", self.use], cwd=self.python, capture_output=True, text=True)
        assert done.returncode == 0, done.stderr
        shutil.rmtree(self.rust / self.use / "rules", ignore_errors=True)
        (self.rust / self.use / "rules").mkdir()
        for module in (self.python / "target/try" / self.use).glob("*.wasm"):
            shutil.copy(module, self.rust / self.use / "rules")
        for file in (self.python / self.use).iterdir():
            if file.suffix in (".json", ".toml"):
                shutil.copy(file, self.rust / self.use)
        if (self.python / self.use / "measures").is_dir():
            shutil.copytree(self.python / self.use / "measures", self.rust / self.use / "measures", dirs_exist_ok=True)

    def write(self, name: str, data: bytes) -> None:
        for side in (self.python, self.rust):
            (side / name).parent.mkdir(parents=True, exist_ok=True)
            (side / name).write_bytes(data)

    def same(self, line: str, code: int, /, **env: str) -> str:
        """Run both at the same time. Give back what they agree on."""
        out, found = self._run(line, env)
        assert found == code, line
        return out

    def any(self, line: str) -> int:
        """The exit code that they agree on."""
        return self._run(line, {})[1]

    def _run(self, line: str, env: dict[str, str]) -> tuple[str, int]:
        runs = [
            subprocess.Popen(
                [program, *line.split()],
                cwd=side,
                env={**os.environ, **env},
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            for program, side in ((LOX, self.python), (RUST, self.rust))
        ]
        (out, err), (rust_out, rust_err) = [run.communicate(timeout=100) for run in runs]
        assert b"Traceback" not in err, err
        # A rule that Python sets aside is named by its source.
        out, err = (re.sub(rb"\b(rules/\w+)\.py\b", rb"\1.wasm", text) for text in (out, RUFF.sub(b"", err)))
        assert _built(out) == _built(rust_out), line
        assert _built(err) == _built(rust_err), line
        assert runs[0].returncode == runs[1].returncode, (line, err)
        return rust_out.decode(), runs[1].returncode


RUFF = re.compile(
    rb"Ruff may rewrite (?:[^\n]*\.py|\d+ files) to format it and apply lint fixes, including removing unused imports\.\n"
)


def _built(text: bytes) -> bytes:
    """Remove what only a run from sources can say, and where its modules lie."""
    text = RUFF.sub(b"", text)
    text = re.sub(rb',\s*"source": ?"[0-9a-f]{16}"(?=\s*\})', b"", text)
    return re.sub(rb"(?:target/try/(?:tests/park/)?|(?:tests/park/)?rules/)(\w+\.wasm)", rb"MODULES/\1", text)


@pytest.fixture(scope="module", autouse=True)
def own_cache(tmp_path_factory: pytest.TempPathFactory) -> Iterator[None]:
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("LOX_PYTHON", "off")
        patch.setenv("LOX_MODULE_CACHE", str(tmp_path_factory.mktemp("code") / "modules"))
        yield


@pytest.fixture(scope="module")
def park(tmp_path_factory: pytest.TempPathFactory) -> Pair:
    """All Python rules of the park. The other languages need the checkout."""
    pair = Pair(tmp_path_factory.mktemp("park"), "tests/park")
    skip = shutil.ignore_patterns("*.rs", "*.ts", "Cargo.toml", "docs", "__pycache__", "kinds.*")
    shutil.copytree(PARK, pair.python / "tests/park", ignore=skip, dirs_exist_ok=True)
    pair.build()
    return pair


def _mill(folder: Path) -> Pair:
    pair = Pair(folder)
    subprocess.run([LOX, "init"], cwd=pair.python, check=True, capture_output=True)
    pair.build()
    return pair


@pytest.fixture(scope="module")
def mill(tmp_path_factory: pytest.TempPathFactory) -> Pair:
    pair = _mill(tmp_path_factory.mktemp("mill"))
    pair.write("broken.json", b"{")
    pair.write("broken.toml", b"x = [")
    pair.write("twice.json", b'{"crs":"OGC:CRS84","bin":[{"id":"B"},{"id":"B"}]}')
    pair.write("low.toml", b'["bin.fill"]\nversion = 1\nmax_level_mm = 750\nwhy = "Low roof"\n')
    pair.write("wrong/schema.toml", b'name = "mill"\nversion = 1\n[kind.Bin]\nabou = "A bin."\n')
    pair.write("bare/readme.txt", b"")
    return pair


@pytest.fixture(scope="module")
def built(park: Pair, tmp_path_factory: pytest.TempPathFactory) -> Pair:
    """The compiled park on both sides. All but judge read modules in Python too."""
    folder = tmp_path_factory.mktemp("built")
    pair = Pair(folder, "tests/park")
    for side in (pair.python, pair.rust):
        shutil.copytree(park.rust / "tests/park", side / "tests/park", dirs_exist_ok=True)
    for name, options, code in (("run", "", 4), ("low", "--profile tests/park/room.toml", 4), ("empty", "", 0)):
        file = "empty" if name == "empty" else "three"
        line = f"judge tests/park --map tests/park/{file}.json {options} --record-passes --json --keep {name}.lox"
        report = rust(*line.split(), cwd=pair.rust, code=code).stdout
        pair.write(f"{name}.json", report.encode())
        pair.write(f"{name}.lox", (pair.rust / f"{name}.lox").read_bytes())
    pair.write("broken.json", b"{")
    pair.write("tests/other/schema.toml", Path("tests/survey/schema.toml").read_bytes())
    pair.write("tests/play/schema.toml", Path("example/playground/schema.toml").read_bytes())
    return pair


@pytest.mark.parametrize("name", MAPS)
@pytest.mark.xdist_group("maps")
def test_every_map_of_the_park(park: Pair, name: str) -> None:
    report = json.loads(park.same(f"--json judge tests/park --map tests/park/{name}", 0 if name == "empty.json" else 4))
    assert len(report["builds"]) == len(list((PARK / "rules").glob("*.py")))
    assert not report["stopped"]


@pytest.mark.xdist_group("park")
def test_the_formats_of_a_park_report(park: Pair) -> None:
    run = "judge tests/park --map tests/park/three.json"
    for options in ("", "--text", "--json", "--record-passes", "--record-passes --text --jobs 3"):
        park.same(f"{run} {options}", 4)
    assert "longitude" in park.same(f"{run} --profile tests/park/room.toml", 4)


@pytest.mark.parametrize(
    ("line", "code"),
    [
        ("judge . --map map.json", 4),
        ("judge --map map.json --text", 4),
        ("judge ./ --map ./map.json --json", 4),
        ("--json judge .// --map ./map.json", 4),
        ("--json judge . --map map.json --profile low.toml --record-passes", 4),
        ("judge . --map map.json --profile low.toml", 4),
        ("judge . --map map.json --limit 1", 4),
        ("judge . --map map.json --limit 1 --offset 1", 4),
        ("--json judge . --map map.json --full", 4),
        ("judge . --map map.json --limit 0", 2),
        ("judge . --map map.json --offset -1", 2),
        ("judge . --map map.json --full --offset 2", 2),
        ("--text judge . --map map.json --limit 2", 2),
        ("judge . --map map.json --jobs 0", 2),
        ("--json judge . --map map.json --jobs none", 2),
        ("judge . --map map.json --spill .", 2),
        ("judge . --map map.json --spill . --json", 4),
        ("--json judge . --map map.json --spill .", 4),
        ("--json judge . --map broken.json --spill .", 3),
        ("--json judge . --map map.json --spill . --limit 2", 2),
        ("judge . --map map.json --spill . --keep run.lox", 2),
        ("judge . --map twice.json", 4),
        ("--json judge . --map twice.json", 4),
        ("judge . --map broken.json", 3),
        ("judge . --map broken.json --text", 3),
        ("judge . --map broken.json --json", 3),
        ("--json judge . --map broken.json", 3),
        ("judge . --map map.json --packed", 3),
        ("--json judge . --map map.json --packed", 3),
        ("judge . --map none.json", 2),
        ("judge .", 2),
        ("--json judge .", 2),
        ("judge bare", 2),
        ("--json judge bare", 2),
        ("judge . --map map.json --profile none.toml", 2),
        ("judge . --map map.json --profile broken.toml", 2),
        ("--json judge . --map map.json --profile broken.toml", 2),
        ("--json --version", 0),
    ],
)
@pytest.mark.xdist_group("mill")
def test_calls_of_judge(mill: Pair, line: str, code: int) -> None:
    said = mill.same(line, code)
    if line.startswith("--json"):
        assert json.loads(said)["cli"]["exit"] == code
    if code == 4:
        # Both share the host, so a fault there gives the same bytes twice.
        _is_right(said, line)


def _is_right(said: str, line: str) -> None:
    """The answers for map.json by hand: A holds 800 mm, B 801 and F does not say whether it is open."""
    if "twice" in line:
        keys = [f"schema.duplicate_id/B/bin/{row}@id" for row in (1, 2)]
        if said.startswith("{"):
            report = json.loads(said)
            assert [one["key"] for one in report["findings"]] == keys
            assert [one["key"] for one in report["gaps"]] == ["bin.fill/B"]
        assert "duplicate_id" in said and "was left out" in said
        return
    limit = 750 if "low.toml" in line else 800
    found = [(id, level) for id, level in (("A", 800), ("B", 801)) if level > limit]
    if not said.startswith("{"):
        for id, level in found:
            lon = {"A": "0.000000000", "B": "0.000010000"}[id]
            why = f"{level} mm, the limit is {limit} mm (max_level_mm)"
            assert f"warning: bin.fill: {id}: longitude {lon}°, latitude 0.000000000°: {why}" in said
        assert f"findings: {len(found)}, without a verdict: 1, rules that stopped: 0" in said
        if "--text" in line:
            assert f"First finding key: bin.fill/{found[0][0]} " in said
        return
    report = json.loads(said)
    start = 1 if "--offset" in line else 0
    seen = [(one["key"], one["measured"], one["limit"]["value"]) for one in report["findings"]]
    assert seen == [(f"bin.fill/{id}", level, limit) for id, level in found[start:]]
    assert [one["key"] for one in report["gaps"]] == ["bin.fill/F"][start:]
    assert report["stopped"] == report["problems"] == []


@pytest.mark.xdist_group("park")
def test_schemas(mill: Pair, park: Pair) -> None:
    for name in SCHEMAS:
        mill.write(f"{name}/schema.toml", Path(name, "schema.toml").read_bytes())
    for command in ("layout", "json-schema", "describe", "types"):
        for form in (command, f"--json {command}", f"--text {command}"):
            park.same(f"{form} tests/park", 0)
            mill.same(f"{form} wrong", 2)
            mill.same(f"{form} bare", 2)
        for folder in (".", *SCHEMAS):
            mill.same(f"{command} {folder}", 0)


def _flat(pair: Pair) -> None:
    schema = (pair.python / "schema.toml").read_bytes()
    assert schema.count(b'crs = "OGC:CRS84"') == 1
    pair.write("schema.toml", schema.replace(b'"OGC:CRS84"', b'{ flat = "mower", resolution = "1 mm" }'))


def test_no_command_calls_a_flat_frame_longitude_and_latitude(tmp_path: Path) -> None:
    pair = _mill(tmp_path)
    _flat(pair)
    for line, name in (
        ("describe .", "describe"),
        ("--json describe .", "describe"),
        ("types .", "types"),
        ("--json types .", "types"),
        ("json-schema .", "json-schema"),
        ("--json json-schema .", "json-schema"),
        ("--text layout .", "layout --text"),
    ):
        pair.same(line, 2)
        said = rust(*line.split(), cwd=pair.rust, code=2)
        assert f'the flat frame "mower". lox {name} cannot say what its positions mean yet' in said.stderr
        assert "longitude" not in said.stdout.lower()
    for line in ("layout .", "--json layout ."):
        assert json.loads(pair.same(line, 0))["crs"] == {"flat": "mower", "resolution_um": 1000}


def test_no_command_judges_a_flat_schema(tmp_path: Path) -> None:
    """Python refuses while it compiles, so the words around the refusal differ."""
    pair = _mill(tmp_path)
    pair.same("judge . --map map.json --keep run.lox", 4)
    _flat(pair)
    layout = pair.same("layout .", 0).encode()
    (tmp_path / "built").mkdir()
    shutil.copy(pair.rust / "rules/bin_fill.wasm", tmp_path / "built")
    (tmp_path / "built/schema.json").write_bytes(layout)
    python = subprocess.run([LOX, "judge", ".", "--map", "map.json"], cwd=pair.python, capture_output=True, text=True)
    here = rust("judge", ".", "--map", "map.json", cwd=pair.rust, code=2)
    built = rust("judge", str(tmp_path / "built"), "--map", "map.json", cwd=pair.rust, code=2)
    for done in (python, here, built):
        assert done.returncode == 2 and not done.stdout
        assert 'the flat frame "mower". Flat maps are not built yet' in done.stderr
        assert "Rebuild" not in done.stderr
    # A run that only the test opening of docs/flat-maps.md can keep.
    head, _, packed = (pair.rust / "run.lox").read_bytes().partition(b"\n")
    manifest, body = json.loads(head), zlib.decompress(packed)
    first = manifest["parts"][0]
    assert first["name"] == "schema"
    body = layout + body[first["bytes"] :]
    first.update(bytes=len(layout), digest=core.digest(layout))
    pair.write("flat.lox", json.dumps(manifest, separators=(",", ":")).encode() + b"\n" + zlib.compress(body))
    pair.same("replay flat.lox", 2)
    pair.same("--json replay flat.lox", 2)
    assert "Flat maps are not built yet" in rust("replay", "flat.lox", cwd=pair.rust, code=2).stderr
    for line in ("explain bin.fill/B flat.lox", "report flat.lox --out page.html"):
        for form in (line, f"--json {line}"):
            pair.same(form, 2)
        assert "Flat maps are not built yet" in rust(*line.split(), cwd=pair.rust, code=2).stderr
    assert not (pair.rust / "page.html").exists()


def test_no_command_looks_into_a_flat_schema(tmp_path: Path) -> None:
    pair = _mill(tmp_path)
    pair.write("round.toml", (pair.python / "schema.toml").read_bytes())
    _flat(pair)
    # Both read the same module here. Python would refuse a source while it builds that.
    shutil.rmtree(pair.python / "rules")
    shutil.copytree(pair.rust / "rules", pair.python / "rules")
    unknown, closed = "cannot say what its positions mean yet", "Flat maps are not built yet"
    for line, code, words in (
        ("explain bin.fill/B . --map map.json", 3, closed),
        ("explain bin.fill/B . --map map.json --rule rules/bin_fill.wasm", 3, closed),
        ("explain schema.duplicate_id/B/bin/1@id . --map map.json", 3, closed),
        ("find . Bin", 2, closed),
        ("find . --words full", 2, closed),
        ("find . --unused", 2, closed),
        # One of them would say that nothing changed from one frame to the other.
        ("schema-change . round.toml", 2, unknown),
        ("schema-change round.toml .", 2, unknown),
        ("schema-change round.toml schema.toml", 2, unknown),
        ("schema-change . .", 2, unknown),
    ):
        for form in (line, f"--json {line}"):
            pair.same(form, code)
        said = rust(*line.split(), cwd=pair.rust, code=code)
        assert (
            f'The schema mill uses the flat frame "mower". {"lox schema-change " if words == unknown else ""}{words}'
            in (said.stdout + said.stderr)
        )
    pair.same("schema-change round.toml round.toml", 0)
    line = "report . --map map.json --out page.html".split()
    python = subprocess.run([LOX, *line], cwd=pair.python, capture_output=True, text=True)
    other = rust(*line, cwd=pair.rust, code=2)
    assert python.returncode == 2 and closed in other.stderr and not python.stdout and not other.stdout
    # Python writes the layout first and names that.
    assert python.stderr.replace("target/try/schema.json", "schema.toml") == other.stderr
    assert not (pair.python / "page.html").exists() and not (pair.rust / "page.html").exists()


def test_the_cache_of_compiled_modules(tmp_path: Path) -> None:
    """Both commands use it, and no state of it changes a byte of the answer."""
    pair = _mill(tmp_path / "mill")
    folder = tmp_path / "code/modules"
    judge = "judge . --map map.json --json"

    def entries() -> dict[str, bytes]:
        return {file.name: file.read_bytes() for file in folder.iterdir()}

    without = pair.same(judge, 4, LOX_MODULE_CACHE="off")
    assert not folder.parent.exists()
    assert pair.same(judge, 4, LOX_MODULE_CACHE=str(folder)) == without
    whole = entries()
    assert folder.stat().st_mode & 0o777 == 0o700
    assert whole and all((folder / name).stat().st_mode & 0o777 == 0o600 for name in whole)
    assert pair.same(judge, 4, LOX_MODULE_CACHE=str(folder)) == without
    assert entries() == whole
    for change in (lambda data: data[:-1] + bytes([data[-1] ^ 1]), lambda data: data[:99], lambda data: b""):
        for name, data in whole.items():
            (folder / name).write_bytes(change(data))
        assert pair.same(judge, 4, LOX_MODULE_CACHE=str(folder)) == without
        assert entries().keys() == whole.keys() and all(map(len, entries().values()))
    # Another limit is another module, so the old one is not asked.
    rule = pair.python / "rules/bin_fill.py"
    higher = rule.read_text().replace("mm(800), round_to", "mm(801), round_to").replace('"B", mm(801)', '"B", mm(802)')
    higher = higher.replace('"B", [(0, 0)], level=mm(801)', '"B", [(0, 0)], level=mm(802)')
    assert higher.count("mm(802)") == 2
    rule.write_text(higher)
    pair.build()
    assert json.loads(pair.same(judge, 0, LOX_MODULE_CACHE=str(folder)))["findings"] == []
    # Somebody else could write there.
    shutil.rmtree(folder)
    folder.mkdir(mode=0o755)
    folder.chmod(0o755)
    pair.same(judge, 0, LOX_MODULE_CACHE=str(folder))
    assert not list(folder.iterdir())


@pytest.mark.parametrize("program", [LOX, RUST], ids=["lox", "lox-rs"])
def test_the_cache_leaves_the_files_of_others(program: Path, mill: Pair, tmp_path: Path) -> None:
    here, folder = mill.python if program is LOX else mill.rust, tmp_path / "mine"
    folder.mkdir(mode=0o700)
    line = [str(program), "judge", "--map", "map.json", "--json"]
    env = {**os.environ, "LOX_MODULE_CACHE": str(folder)}
    subprocess.run([*line, "--keep", str(folder / "saved.lox")], cwd=here, env=env, capture_output=True)
    names = ["saved.lox", "old.part", "large.lox", "0123456789abcdef.lox"]
    for name in names[1:]:
        (folder / name).write_bytes(b"mine")
        (folder / name).chmod(0o600)
    # More than the cache may hold. The file has a hole in place of the bytes.
    os.truncate(folder / "large.lox", 65 << 20)
    before = {name: (folder / name).stat().st_size for name in names}
    for name in names:
        os.utime(folder / name, (0, 0))
    left = folder / "0123456789abcdef.1-2.part"
    left.touch(mode=0o600)
    os.utime(left, (0, 0))
    for entry in folder.glob("*.lox"):
        if entry.name not in names:
            entry.unlink()
    assert subprocess.run(line, cwd=here, env=env, capture_output=True).returncode == 4
    assert {name: (folder / name).stat().st_size for name in names} == before
    assert not left.exists() and len(list(folder.iterdir())) > len(names)


@pytest.mark.parametrize("program", [LOX, RUST], ids=["lox", "lox-rs"])
def test_a_cache_that_cannot_be_written(program: Path, mill: Pair, tmp_path: Path) -> None:
    here = mill.python if program is LOX else mill.rust

    def judge(before: str, folder: str) -> tuple[int, bytes, bytes]:
        line = f'{before}; exec "$@"'
        words = ["bash", "-c", line, "bash", str(program), "judge", "--map", "map.json", "--json"]
        done = subprocess.run(words, cwd=here, env={**os.environ, "LOX_MODULE_CACHE": folder}, capture_output=True)
        # The type checker of lox has a cache of its own, which complains.
        return done.returncode, done.stdout, b"" if program is LOX else done.stderr

    without = judge("true", "off")
    assert without[0] == 4
    # Neither may a larger file end the process, nor may a full disk stop it.
    assert judge("ulimit -f 8", str(tmp_path / "small")) == without
    assert not list((tmp_path / "small").iterdir())
    pipes = tmp_path / "pipes"
    assert judge("true", str(pipes)) == without
    for entry in list(pipes.iterdir()):
        entry.unlink()
        os.mkfifo(entry, 0o600)
    assert judge("true", str(pipes)) == without
    (tmp_path / "file").touch()
    for folder in (tmp_path / "file", tmp_path / "file/inside", Path("/proc/none")):
        assert judge("true", str(folder)) == without


@pytest.mark.xdist_group("mill")
def test_the_choice_of_a_format(mill: Pair) -> None:
    judge = "judge . --map map.json"
    assert mill.same(judge, 4, CLAUDECODE="1").startswith('{"cli"')
    assert mill.same(judge, 4, CODEX_THREAD_ID="x").startswith('{"cli"')
    assert mill.same(judge, 4, LOX_OUTPUT="json", CLAUDECODE="1").startswith('{"cli"')
    assert "First finding key" in mill.same(judge, 4, LOX_OUTPUT="text", CLAUDECODE="1")
    assert mill.same(f"{judge} --record-passes", 4, CLAUDECODE="1").startswith("{\n")
    assert mill.same("types .", 0, OPENCODE="1").startswith("//")
    assert mill.same("types .", 0, LOX_OUTPUT="json").startswith('{"cli"')


@pytest.mark.parametrize(
    ("maps", "code"),
    [
        ({"a.json": "low", "a.1.json": "high"}, 4),  # a.1.json comes first.
        ({"a.json": "high", "a.1.json": "low"}, 0),
        ({"a.json": "low", "0.json": "nowhere"}, 3),
        ({"a.json": "low", "b.json": "nowhere"}, 0),
        ({"a.json": "low", "0.json": "folder"}, 3),
        ({"a.json": "low", ".0.json": "high"}, 4),
        ({"a.json": "low", "0.JSON": "high"}, 0),
    ],
)
@pytest.mark.xdist_group("first")
def test_which_map_comes_first(mill: Pair, maps: dict[str, str], code: int) -> None:
    rows = (mill.python / "map.json").read_bytes()
    for side in (mill.python, mill.rust):
        shutil.rmtree(side / "data", ignore_errors=True)
        (side / "data").mkdir()
        for name, what in maps.items():
            if what == "nowhere":
                (side / "data" / name).symlink_to("nowhere")
            elif what == "folder":
                (side / "data" / name).mkdir()
            else:
                (side / "data" / name).write_bytes(rows if what == "high" else rows.replace(b"801", b"799"))
    said = json.loads(mill.same("--json judge", code))
    assert [one["key"] for one in said.get("findings", [])] == (["bin.fill/B"] if code == 4 else [])
    mill.same("judge", code)


def test_a_source_that_cannot_be_read_is_never_passed_over(tmp_path: Path) -> None:
    """Python sets it aside with 1. Without Python nothing can be said, so 2."""
    pair = _mill(tmp_path)
    line = ["judge", "--map", "low.json"]
    pair.write("low.json", (pair.python / "map.json").read_bytes().replace(b"801", b"799"))
    pair.same(" ".join(line), 0)
    pair.write("rules/__init__.py", b"")
    pair.same(" ".join(line), 0)
    for name in ("fault__init__.py", "other.py"):
        for is_link in (False, True):
            for side in (pair.python, pair.rust):
                file = side / "rules" / name
                file.symlink_to("nowhere.py") if is_link else file.write_text("def (")
            assert subprocess.run([LOX, *line], cwd=pair.python, capture_output=True).returncode == 1
            assert name in rust(*line, cwd=pair.rust, code=2).stderr
            for side in (pair.python, pair.rust):
                (side / "rules" / name).unlink()
    # A module that cannot be read is missing from the answer as well.
    (pair.rust / "rules/other.wasm").symlink_to("nowhere")
    assert "stopped: a file: [Errno 2]" in rust(*line, cwd=pair.rust, code=1).stdout


def test_two_rules_with_one_id(tmp_path: Path) -> None:
    """Neither is judged, even if the last one is on trial."""
    pair = _mill(tmp_path)
    rule = (pair.python / "rules/bin_fill.py").read_text()
    pair.write("low.json", (pair.python / "map.json").read_bytes().replace(b"801", b"799"))
    twins = [rule.replace("version=1,", "version=1, trial=True,"), rule.replace("version=1,", "version=2,")]
    assert rule not in twins
    for n, text in enumerate(twins):
        # Compile it alone. A folder with both sets them aside.
        alone = tmp_path / f"alone{n}"
        shutil.copytree(pair.python, alone, ignore=shutil.ignore_patterns("target", "kinds.py", "__pycache__"))
        (alone / "rules/bin_fill.py").write_text(text)
        subprocess.run([LOX, "compile", "rules/bin_fill.py"], cwd=alone, check=True, capture_output=True)
        (pair.python / f"rules/twin_{n}.py").write_text(text)
        shutil.copy(alone / "target/try/bin_fill.wasm", pair.rust / f"rules/twin_{n}.wasm")
        for form in ("judge --map low.json", "--json judge --map low.json", "judge --map low.json --json"):
            report = pair.same(form, 1)
            assert ("two rules are called bin.fill" if n == 0 else "duplicate id bin.fill") in report
        assert json.loads(report)["builds"] == {}
        assert not json.loads(pair.same("--json judge --map low.json", 1))["cli"]["ok"]
        for form in ("judge --map low.json --keep run.lox", "--json judge --map low.json --keep run.lox"):
            pair.same(form, 2)
        assert not (pair.rust / "run.lox").exists()
        # One of them can pass, so its answer alone could hide a finding.
        for form in ("explain bin.fill/B . --map low.json", "--json explain bin.fill/B --map low.json"):
            pair.same(form, 2)
        said = rust("explain", "bin.fill/B", "--map", "low.json", cwd=pair.rust, code=2)
        names = ["rules/bin_fill.wasm", "rules/twin_0.wasm", "rules/twin_1.wasm"][: n + 2]
        assert "The id bin.fill is not clear" in said.stderr and all(name in said.stderr for name in names)
        assert (
            "Pass"
            in rust("explain", "bin.fill/B", "--map", "low.json", "--rule", names[-1], cwd=pair.rust, code=0).stdout
        )
        _same_report(pair, "report --map low.json --time now --out page.html", 1)
        assert json.loads(pair.same("--json report --map low.json --time now --out page.html", 1))["stopped"]
    # Another rule is judged and explained as usual.
    pair.write("rules/bin_deep.py", DEEP.replace("TRIAL", "").replace("LIMIT", "mm(800)").replace("LOW", "5").encode())
    (pair.rust / "rules/bin_deep.py").unlink()
    subprocess.run([LOX, "compile", ".", "--out", "built"], cwd=pair.python, capture_output=True)
    shutil.copy(pair.python / "built/bin_deep.wasm", pair.rust / "rules")
    report = json.loads(pair.same("judge --map map.json --json", 1))
    assert [one["key"] for one in report["findings"]] == ["bin.deep/B"] and len(report["stopped"]) == 3
    _same_report(pair, "report --map map.json --time now --out page.html", 1)
    assert "Finding" in rust("explain", "bin.deep/B", "--map", "map.json", cwd=pair.rust, code=0).stdout
    assert "Finding" in subprocess.check_output(
        [LOX, "explain", "bin.deep/B", "--map", "map.json", "--text"], cwd=pair.python, text=True
    )
    # The saved report of judge fits the page, rules set aside included.
    for side, program in ((pair.python, LOX), (pair.rust, RUST)):
        saved = subprocess.run([program, "judge", "--map", "map.json", "--json"], cwd=side, capture_output=True)
        (side / "saved.json").write_bytes(saved.stdout)
    pair.same("report --report saved.json --map map.json --time now --out page.html", 1)


FOREIGN = 'export default rule({ id: "bin.fill", version: 1 });\n'


def _limits(folder: Path) -> tuple[Pair, dict[int, bytes], dict[int, str]]:
    """The starter without rules, and its rule at two limits. Bin B reads 801 mm."""
    pair = _mill(folder)
    rule = (pair.python / "rules/bin_fill.py").read_text()
    text = {
        mm: rule.replace("mm(800), round_to", f"mm({mm}), round_to").replace("801", f"{mm + 1}") for mm in (800, 900)
    }
    assert text[900].count("mm(900)") == 2 and rule == text[800]
    modules = {}
    for mm, one in text.items():
        alone = folder / f"limit{mm}"
        shutil.copytree(pair.python, alone, ignore=shutil.ignore_patterns("target", "kinds.py", "__pycache__"))
        (alone / "rules/bin_fill.py").write_text(one)
        subprocess.run([LOX, "compile", "rules/bin_fill.py"], cwd=alone, check=True, capture_output=True)
        modules[mm] = (alone / "target/try/bin_fill.wasm").read_bytes()
    for side in (pair.python, pair.rust):
        shutil.rmtree(side / "rules")
        (side / "rules").mkdir()
    return pair, modules, text


def test_explain_counts_the_rules_that_judge_takes(tmp_path: Path) -> None:
    pair, modules, _ = _limits(tmp_path)
    forms = ("explain bin.fill/B . --map map.json", "--json explain bin.fill/B --map map.json")

    def named(*names: str) -> None:
        words = f"The id bin.fill is not clear because {names[0]} and {names[1]} share it."
        for form in forms:
            assert words in pair.same(form, 2) or not form.startswith("--json")
        assert words in rust(*forms[0].split(), cwd=pair.rust, code=2).stderr

    # A module says which rule the source beside it is. The first one alone would say Pass.
    for name, mm in (("a", 900), ("z", 800)):
        pair.write(f"rules/{name}.ts", FOREIGN.encode())
        pair.write(f"rules/{name}.wasm", modules[mm])
    named("rules/a.wasm", "rules/z.wasm")
    assert "Pass" in pair.same("explain bin.fill/B . --map map.json --rule rules/a.wasm --text", 0)
    # Nobody can know the id of a source without its module, whether its text has it or not.
    ids = 'import { FILL } from "../ids";\nexport default rule({ id: FILL, version: 1 });\n'
    for side in (pair.python, pair.rust):
        (side / "rules/z.wasm").unlink()
    for text in (FOREIGN, ids, "// Stricter than `bin.fill`\n" + FOREIGN.replace("bin.fill", "bin.low")):
        pair.write("rules/z.ts", text.encode())
        for more in ("", " --rule rules/a.wasm"):
            said = pair.same(forms[0] + more + " --text", 0)
            assert (
                said.startswith("Pass")
                and said.count("Warning · Left out: rules/z.ts (not compiled). This answer") == 1
            )
            pair.same(forms[1] + more, 0)
    pair.same(forms[0] + " --html page.html", 0)
    assert (pair.python / "page.html").read_bytes() == (pair.rust / "page.html").read_bytes()
    pair.write("rules/b.rs", b"")
    pair.write("rules/b.ts", b"")
    words = "Left out: rules/b.rs (not compiled), rules/b.ts (not compiled), rules/z.ts (not compiled). This answer"
    assert words + " says nothing about them" in pair.same(forms[0] + " --text", 0)
    for side in (pair.python, pair.rust):
        (side / "rules/b.rs").unlink()
        (side / "rules/b.ts").unlink()
        (side / "rules/a.wasm").rename(side / "a.wasm")
    assert pair.same(forms[0] + " --text", 0).startswith("Unknown rule")
    pair.same(forms[1], 0)
    for side in (pair.python, pair.rust):
        (side / "a.wasm").rename(side / "rules/a.wasm")
    # A module that says no id is none, beside a source or alone. Nor is a link a source.
    broken = {"empty": b"", "cut": modules[800][:300], "none": b"\0asm\1\0\0\0"}
    for data in broken.values():
        pair.write("rules/z.wasm", data)
        for form in (forms[0] + " --text", forms[0] + " --rule rules/a.wasm --text", forms[1]):
            words = "Left out: rules/z.ts (not compiled), rules/z.wasm (no id). This answer"
            assert words in pair.same(form, 0) or form.startswith("--json")
        for side in (pair.python, pair.rust):
            (side / "rules/a.ts").rename(side / "a.ts")
            (side / "rules/z.ts").rename(side / "z.ts")
        said = pair.same(forms[0] + " --text", 0)
        assert said.startswith("Pass") and "Left out: rules/z.wasm (no id). This answer" in said
        for side in (pair.python, pair.rust):
            (side / "a.ts").rename(side / "rules/a.ts")
            (side / "z.ts").rename(side / "rules/z.ts")
    for side in (pair.python, pair.rust):
        (side / "rules/z.wasm").unlink()
        (side / "rules/z.ts").unlink()
        (side / "rules/z.ts").symlink_to("nowhere")
    said = pair.same(forms[0] + " --text", 0)
    assert said.startswith("Pass") and said.count("Left out: rules/z.ts (cannot be read). This answer") == 1
    pair.same(forms[1], 0)
    # A module that is a link to nothing is none either, and lox-rs cannot load a rule in Python.
    for side in (pair.python, pair.rust):
        (side / "rules/z.wasm").symlink_to("nowhere")
    words = "Left out: rules/z.ts (cannot be read), rules/z.wasm (cannot be read). This answer"
    assert words in pair.same(forms[0] + " --text", 0)
    for side in (pair.python, pair.rust):
        (side / "rules/z.wasm").unlink()
        (side / "rules/z.py").symlink_to("nowhere")
    line = f"{forms[0]} --rule rules/a.wasm --text".split()
    done = subprocess.run([LOX, *line], cwd=pair.python, capture_output=True, text=True)
    assert "Left out: rules/z.py (cannot be read), rules/z.ts (cannot be read). This answer" in done.stdout
    assert done.stdout == rust(*line, cwd=pair.rust, code=0).stdout
    assert "rules/z.py: lox-rs" in rust(*forms[0].split(), cwd=pair.rust, code=2).stderr
    pair.write("rules/fine.py", b"")
    said = rust(*line, cwd=pair.rust, code=0).stdout
    assert (
        "Left out: rules/fine.py (not loaded), rules/z.py (cannot be read), rules/z.ts (cannot be read). This" in said
    )
    for side in (pair.python, pair.rust):
        (side / "rules/z.py").unlink()
        (side / "rules/fine.py").unlink()
    # Another module is left over, whatever its limit. Judge does not take it, and a pass would hide that.
    for side in (pair.python, pair.rust):
        (side / "rules/z.ts").unlink()
        (side / "rules/a.wasm").write_bytes(modules[800])
        (side / "rules/old.wasm").write_bytes(modules[900])
    said = pair.same(forms[0] + " --text", 0)
    assert "Finding" in said and "Left out: rules/old.wasm (bin.fill). This answer" in said
    pair.same(forms[1], 0)
    # Without any source each module is a rule.
    for side in (pair.python, pair.rust):
        (side / "rules/a.ts").unlink()
    named("rules/a.wasm", "rules/old.wasm")
    # One from elsewhere needs no rule in the folder, and without one there is nothing to explain.
    for side in (pair.python, pair.rust):
        (side / "rules/a.wasm").rename(side / "one.wasm")
        (side / "rules/old.wasm").unlink()
    assert pair.same(forms[0] + " --rule one.wasm --text", 0).startswith("Finding")
    pair.same(forms[0], 2)


def _same_report(pair: Pair, line: str, code: int, **env: str) -> None:
    pair.same(line, code, **env)
    python, other = ((side / "page.html").read_bytes() for side in (pair.python, pair.rust))
    python = re.sub(rb"\b((?:bin|twin)_\w+)\.py\b", rb"\1.wasm", python)
    assert re.sub(rb',"source":"[0-9a-f]{16}"', b"", python) == other and b"set aside" not in other


def test_a_kept_run_with_two_rules_of_one_id(mill: Pair, tmp_path: Path) -> None:
    """judge refuses to keep one, but the Python library can."""
    module = (mill.rust / "rules/bin_fill.wasm").read_bytes()
    builds: list[tuple[str, bytes, str | None, str]] = [
        (f"rules/{name}.wasm", module, None, "") for name in ("one", "two")
    ]
    layout = subprocess.check_output([LOX, "layout", "."], cwd=mill.python, text=True)
    from loxodrome.rules import core

    run = core.Kept.capture(layout, "", "", False, builds, (mill.rust / "map.json").read_text())
    line, body = run.pack()
    mill.write("twins.lox", line.encode() + b"\n" + zlib.compress(body))
    mill.same("explain bin.fill/B twins.lox", 2)
    said = rust("explain", "bin.fill/B", "twins.lox", cwd=mill.rust, code=2).stderr
    assert "The id bin.fill is not clear because rules/one.wasm and rules/two.wasm share it." in said


@pytest.mark.xdist_group("mill")
def test_a_report_replaces_no_input(mill: Pair) -> None:
    for name in ("schema.toml", "rules/../schema.toml", "budgets.toml", "map.json", "low.toml", "rules/bin_fill.toml"):
        before = [(side / name).read_bytes() if (side / name).exists() else None for side in (mill.python, mill.rust)]
        for form in (
            "report --map map.json --profile low.toml --out",
            "--json report --map map.json --profile low.toml --out",
        ):
            assert "separate" in mill.same(f"{form} {name}", 2) or form.startswith("report")
        after = [(side / name).read_bytes() if (side / name).exists() else None for side in (mill.python, mill.rust)]
        assert before == after, name
    # Each has another file for the rule itself.
    for program, side, name in ((LOX, mill.python, "bin_fill.py"), (RUST, mill.rust, "bin_fill.wasm")):
        rule = side / "rules" / name
        module = rule.read_bytes()
        line = [str(program), "report", "--map", "map.json", "--out", f"rules/{name}"]
        assert subprocess.run(line, cwd=side, capture_output=True).returncode == 2 and rule.read_bytes() == module


@pytest.mark.xdist_group("mill")
def test_a_kept_run_replaces_no_input(mill: Pair) -> None:
    for side in (mill.python, mill.rust):
        (side / "away").mkdir(exist_ok=True)
        # The file does not exist yet, whichever name it has.
        for name, target in (("to-budgets.toml", "budgets.toml"), ("round.lox", "away/../budgets.toml")):
            (side / name).symlink_to(target)
        (side / "here").symlink_to(".")
    for name in ("rules/../budgets.toml", "to-budgets.toml", "round.lox", "here/budgets.toml", "none/../budgets.toml"):
        for form in ("judge --map map.json --keep", "--json judge --map map.json --keep"):
            assert "separate" in mill.same(f"{form} {name}", 2) or form.startswith("judge")
        assert not (mill.rust / "budgets.toml").exists()
    for name in ("rules/../schema.toml", "here/map.json"):
        mill.same(f"judge --map map.json --keep {name}", 2)
    mill.same("judge --map map.json --keep away/../run.lox", 4)


@pytest.mark.xdist_group("mill")
def test_a_kept_run_leaves_the_files_of_others(mill: Pair) -> None:
    """The names that lox-rs would take for a file that is not finished."""
    folder = mill.rust / "crowd"
    folder.mkdir()
    # exec keeps the process id, so the files are there under that very id.
    names = "crowd/.run.lox.$$.tmp crowd/.lox-$$-0.tmp crowd/.lox-$$-1.tmp"
    line = f"for f in {names}; do echo mine > $f; done; exec {RUST} judge --map map.json --keep crowd/run.lox"
    done = subprocess.run(["bash", "-c", line], cwd=mill.rust, capture_output=True)
    assert done.returncode == 4, done.stderr
    left = sorted(folder.iterdir())
    assert len(left) == 4 and [file.read_text() for file in left[:3]] == ["mine\n"] * 3
    mill.write("run.lox", (folder / "run.lox").read_bytes())
    mill.same("replay run.lox", 0)


@pytest.mark.xdist_group("mill")
def test_a_map_in_scratch_files(mill: Pair, tmp_path: Path) -> None:
    """LOX_PAGING=always pages where the disk can, and says so where it cannot."""
    env = {"LOX_PAGING": "always", "TMPDIR": str(tmp_path)}
    judge = "judge . --map map.json"
    for line in (
        judge,
        f"{judge} --text",
        f"--json {judge} --jobs 2",
        f"{judge} --json --spill .",
        f"--json {judge} --spill .",
    ):
        usual = mill.same(line, 4)
        assert mill.same(line, 4, **env) == usual, line
    assert not list(tmp_path.iterdir())
    for line, code in (
        ("judge . --map broken.json", 3),
        ("--json judge . --map broken.json", 3),
        ("--json judge . --map map.json --profile broken.toml", 2),
        (f"{judge} --keep paged.lox", 4),
    ):
        mill.same(line, code, **env)
    for form in ("", "--json "):
        mill.same(form + judge, 2, LOX_PAGING="on")
    _same_report(mill, "report . --map map.json --time now --out page.html", 4, **env)
    mill.same("report . --map map.json --out page.html", 2, LOX_PAGING="on")
    # A limit for files is one reason not to page.
    for line in (judge, f"--json {judge}"):
        done = [
            subprocess.run(
                ["sh", "-c", f"ulimit -f 20000; exec {program} {line}"],
                cwd=side,
                env={**os.environ, **env},
                capture_output=True,
            )
            for program, side in ((LOX, mill.python), (RUST, mill.rust))
        ]
        assert [run.returncode for run in done] == [4, 4], done
        assert _built(done[0].stdout) == _built(done[1].stdout) and _built(done[0].stderr) == _built(done[1].stderr)
        assert sys.platform != "linux" or b"note: The map stays in memory" in done[1].stderr


def test_a_first_map_and_budgets(tmp_path: Path) -> None:
    pair = _mill(tmp_path)
    rows = (pair.python / "map.json").read_bytes()
    pair.write("data/b.json", rows)
    pair.write("data/a.json", rows.replace(b"801", b"799"))
    assert "findings: 0" in pair.same("judge", 0)
    pair.same("--json judge", 0)
    for name, code in ((b"times = 2\nwhy = 'Many bins'", 0), (b"times = 2", 2)):
        pair.write("budgets.toml", b'["bin.fill"]\n' + name)
        if code == 0:
            pair.build()
        pair.same("judge .", code)
        pair.same("--json judge .", code)


def test_rules_that_stop_or_are_on_trial(tmp_path: Path) -> None:
    pair = _mill(tmp_path)
    for name, words in {
        "bin_deep": ("", "800", "5"),  # It stops on the map alone.
        "bin_hall": ("", "1", "5"),  # Its example does not hold.
        "bin_shed": ("trial=True, ", "10", "5"),
    }.items():
        text = DEEP.replace("deep", name[4:]).replace("TRIAL", words[0])
        text = text.replace("LIMIT", words[1]).replace("LOW", words[2])
        (pair.python / "rules" / f"{name}.py").write_text(text)
    pair.build()
    rows = (pair.python / "map.json").read_bytes()
    pair.write("map.json", rows)
    pair.write("deep.json", rows.replace(b"801", b"901"))
    for file in ("map.json", "deep.json"):
        for form in ("judge . --map {}", "--json judge . --map {}", "--text judge . --map {}"):
            said = pair.same(form.format(file), 1)
            assert "bin.hall" in said and "bin.shed" in said
    assert "budgets.toml" in said


@pytest.mark.xdist_group("kept")
def test_keep_and_replay(mill: Pair) -> None:
    lines = {
        "plain": ("judge . --map map.json --keep {}", 4),
        "text": ("judge . --map map.json --keep {} --text --profile low.toml", 4),
        "json": ("--json judge . --map map.json --keep {} --jobs 2", 4),
        "passes": ("judge . --map map.json --record-passes --keep {}", 4),
        "refused": ("judge . --map broken.json --keep {} --text", 3),
        "refused-json": ("--json judge . --map broken.json --keep {}", 3),
    }
    for name, (line, code) in lines.items():
        mill.same(line.format(f"{name}.lox"), code)
        # Each reads the file of the other. Only the two zlibs differ.
        for one, other in ((mill.python, mill.rust), (mill.rust, mill.python)):
            assert (one / f"{name}.lox").stat().st_mode & 0o777 == 0o600
            shutil.copy(one / f"{name}.lox", other / f"{name}-crossed.lox")
        mill.same(f"replay {name}.lox", 0)
        mill.same(f"--json replay {name}-crossed.lox --jobs 2", 0)
        head, _, python = (mill.python / f"{name}.lox").read_bytes().partition(b"\n")
        assert json.loads(head)["format"] == 1 and zlib.decompress(python)
    for line in (
        "judge . --map map.json --keep map.json",
        "judge . --map map.json --keep ./schema.toml",
        "judge . --map map.json --keep budgets.toml --jobs x",
        "judge . --map map.json --keep other.lox --packed",
        "--json judge . --map map.json --keep other.lox --profile broken.toml",
        "replay plain.lox --jobs x",
        "replay plain.lox --packed",
        "--json replay plain.lox --spill .",
        "replay none.lox",
        "--json replay none.lox",
        "replay bare",
    ):
        mill.same(line, 2)
    assert not (mill.rust / "other.lox").exists()


def _keys(report: dict[str, Any]) -> list[str]:
    """One key of each rule and part of the report."""
    found: dict[tuple[str, str], str] = {}
    for part in ("findings", "gaps", "passed"):
        for item in report[part]:
            key = item if isinstance(item, str) else item["key"]
            found.setdefault((part, key.split("/")[0]), key)
    return [*found.values()]


def test_rules_about_pairs(tmp_path: Path) -> None:
    """Written with pairs, with once_per_pair and as a loop. Each judges a pair once."""
    pair = Pair(tmp_path, "tests/park")
    rules = pair.python / "tests/park/rules"
    rules.mkdir(parents=True)
    shutil.copy(PARK / "schema.toml", rules.parent)
    maps = [file for file in sorted(PARK.glob("*.json")) if b'"post"' in file.read_bytes()]
    for file in maps:
        shutil.copy(file, rules.parent)
    for name, text in (("pair", PAIR), ("once", ONCE), ("loop", LOOP)):
        (rules / f"post_{name}.py").write_text(text.replace("post.pair", f"post.{name}"))
    posts = [dict(id=id, geometry=[x, 0]) for id, x in (("C", 13500), ("B", 4500), ("A", 0), ("D", 17000))]
    # The survey ends 2 to 3 dm from the posts, so another one can stand beyond.
    shell = [[-2000, -2000], [20000, -2000], [20000, 2000], [-2000, 2000]]
    for name, more in (("near", {}), ("edge", {"covers": {"shell": shell}})):
        (rules.parent / f"{name}.json").write_text(json.dumps(dict(crs="OGC:CRS84", post=posts, **more)))
    pair.build()
    seen = set()
    for file in (*maps, Path("edge.json"), Path("near.json")):
        said = pair.any(f"judge tests/park --map tests/park/{file.name} --record-passes --json")
        report = json.loads(
            rust("judge", "tests/park", "--map", f"tests/park/{file.name}", "--json", cwd=pair.rust, code=said).stdout
        )
        seen.update(part for part in ("findings", "gaps") if report[part])
    assert seen == {"findings", "gaps"}
    found = {item["key"]: item["measured"] for item in report["findings"]}
    # A and B stand 4500 nanodegrees apart, 111.3 km to a degree.
    assert found == {
        f"post.{name}/{key}": mm for name in ("pair", "once", "loop") for key, mm in (("A@B", 501), ("C@D", 390))
    }
    pair.same("judge tests/park --map tests/park/near.json --keep run.lox", 4)
    pair.same("replay run.lox", 0)
    # From here on both read the modules.
    shutil.rmtree(pair.python)
    shutil.copytree(pair.rust, pair.python)
    use = "tests/park --map tests/park/near.json"
    for name in ("pair", "once", "loop"):
        for key in ("A@B", "B@A", "B@C", "C@D", "D"):
            for form in ("explain post.{}/{} {} --text", "explain post.{}/{} {} --json"):
                pair.same(form.format(name, key, use), 0)
        pair.same(f"explain post.{name}/A@B run.lox", 0)
        pair.same(f"explain post.{name}/A tests/park --map tests/park/edge.json", 0)
    pair.same(f"report {use} --time now --out page.html", 4)
    assert (pair.python / "page.html").read_bytes() == (pair.rust / "page.html").read_bytes()
    for terms in ("Post", "search:Post", "search:near_pair", "near_pair", "--words pair", "--measurements", "--unused"):
        pair.same(f"find tests/park {terms}", 0)
        pair.same(f"find tests/park {terms} --json", 0)


@pytest.mark.xdist_group("built")
def test_explain(built: Pair) -> None:
    use = "tests/park --map tests/park/three.json"
    keys = _keys(json.loads((built.rust / "run.json").read_text()))
    assert len(keys) > 15
    forms = ("explain {} {}", "explain {} {} --json", "--json explain {} {}", "explain {} {} --html page.html")
    for n, key in enumerate(keys):
        # Each form several times, without the product of both.
        built.same(forms[n % 4].format(key, use), 0)
        if n % 4 == 3:
            assert (built.python / "page.html").read_bytes() == (built.rust / "page.html").read_bytes()
        built.same(forms[(n + 1) % 3].format(key, "run.lox"), 0)
    [key, *_] = keys
    for line, code in (
        (f"explain {key} {use} --profile tests/park/room.toml", 0),
        (f"explain {key} tests/park --report run.json --map tests/park/three.json", 0),
        (f"explain {key} tests/park --report broken.json", 2),
        (f"--json explain {key} tests/park --map broken.json", 3),
        ("explain nope/A tests/park --map tests/park/three.json", 0),
        ("--json explain nope tests/park --map tests/park/three.json", 2),
        (f"explain {key} none.lox", 2),
    ):
        built.same(line, code)


@pytest.mark.xdist_group("built")
def test_report(built: Pair) -> None:
    use = "tests/park --map tests/park/three.json"
    for line in (
        f"report {use} --time 2026-01-02T03:04:05Z --out page.html",
        f"report {use} --time 2026-01-02T03:04:05Z --out page.html --record-passes",
        f"report {use} --time 2026-01-02T03:04:05Z --out page.html --profile tests/park/room.toml",
        "report tests/park --map tests/park/chutes.json --time 2026-01-02T03:04:05Z --out page.html",
        "report tests/park --map tests/park/empty.json --time 2026-01-02T03:04:05Z --out page.html",
        "--json report run.lox --time 2026-01-02T03:04:05Z --out page.html",
        "report low.lox --time 2026-01-02T03:04:05Z --out page.html",
    ):
        for side in (built.python, built.rust):
            (side / "page.html").unlink(missing_ok=True)
        code = built.any(line)
        assert code in (0, 4), line
        python, other = (built.python / "page.html").read_bytes(), (built.rust / "page.html").read_bytes()
        assert python == other and len(other) > 10_000, line
    for line in ("report none.lox", "report tests/park --map none.json", "--json report tests/park --map none.json"):
        built.same(line, 2)


def _changes(text: str) -> list[str]:
    """A few edits for each way in which a schema can change."""
    lines = text.splitlines(keepends=True)
    out = [text, text + '\n[kind.Lamp]\nabout = "A light."\n']
    starts = [n for n, line in enumerate(lines) if line.startswith("[")]
    out += ["".join(lines[:a] + lines[b:]) for a, b in zip(starts, [*starts[1:], len(lines)], strict=True)][::4]
    for before, after in (
        ('"one"', '"several"'),
        ('"several"', '"one"'),
        ("true", "false"),
        ('"text"', '"yes or no"'),
        ('"number"', '"text"'),
        ('"whole number"', '"number"'),
        ('"point"', '"line"'),
        ('about = "', "about = \"New 'é' "),
        ("= 1000", "= 1100.5"),
        ('", "', 'x", "'),
        (".geometry]", ".drawing]"),
    ):
        places = [n for n, line in enumerate(lines) if before in line]
        out += ["".join([*lines[:n], lines[n].replace(before, after, 1), *lines[n + 1 :]]) for n in places[::5]]
    return out


@pytest.mark.xdist_group("find")
def test_schema_change(built: Pair) -> None:
    counts = {0: 0, 1: 0}
    text = (built.rust / "tests/park/schema.toml").read_text()
    for n, changed in enumerate(_changes(text)):
        built.write("new.toml", changed.encode())
        if subprocess.run(
            [RUST, "schema-change", "new.toml", "new.toml"], cwd=built.rust, capture_output=True
        ).returncode:
            continue  # Not a schema. One case below is enough.
        form = (
            "schema-change {}",
            "schema-change {} --json",
            "--json schema-change {}",
            "--json schema-change {} --limit 2",
        )
        counts[built.any(form[n % 4].format("tests/park new.toml"))] += 1
    assert min(counts.values()) > 5, counts
    for line, code in (
        ("schema-change tests/park tests/park", 0),
        ("schema-change new.toml tests/other", 1),
        ("schema-change tests/other/schema.toml tests/play", 1),
        ("schema-change tests/park none", 2),
        ("--json schema-change none tests/park", 2),
    ):
        built.same(line, code)


@pytest.mark.xdist_group("find")
def test_find(built: Pair) -> None:
    found = 0
    for query in (
        "Swing",
        "judge:Swing",
        "direct:Post.near report:Post",
        "search:near --json",
        "geometry:point",
        "height --json",
        "angle",
        "crossings",
        "text:contains",
        "required:link",
        "--any Swing Chute --without angle",
        "--only Chute Bench --json",
        "--unused",
        "--unused --json",
        "Swing --unused",
        "--measurements",
        "--measurements --json",
        "--words crosses itself",
        "--words width --json",
        "--words how deep",
        "--words turnstile",
        "--words steepest slope",
        "--words average slope",
        "measure:change_over",
        "--words tested --any Net Post",
        "--like post_room.wasm",
        "--like chute_run.wasm --json",
        "nothing",
    ):
        found += len(built.same(f"find tests/park {query}", 0))
        built.same(f"--json find tests/park {query.replace('--json', '')} --limit 2", 0)
    assert found > 100_000
    for query in ("nope:x", "judge:", "--words the", "--like none.wasm"):
        built.same(f"find tests/park {query}", 2)
    built.same("find tests/play --words width", 0)
    built.same("find none x", 2)


def test_the_table_of_measurements() -> None:
    done = subprocess.run([sys.executable, "cli/library.py"], capture_output=True, text=True, check=True)
    assert done.stdout == Path("cli/src/find/library.json").read_text(), (
        "Run cli/library.py > cli/src/find/library.json"
    )


@pytest.mark.xdist_group("kept")
def test_kept_runs_of_earlier_versions(mill: Pair) -> None:
    assert KEPT
    for file in KEPT:
        mill.write(file.name, file.read_bytes())
        code = 1 if file.name.startswith("chute-gap") else 0
        mill.same(f"replay {file.name}", code)
        mill.same(f"--json replay {file.name}", code)


@pytest.mark.xdist_group("kept")
def test_damaged_runs(mill: Pair) -> None:
    whole = KEPT[-1].read_bytes()
    head, _, packed = whole.partition(b"\n")
    body = zlib.decompress(packed)
    future = json.dumps({**json.loads(head), "format": 2}).encode()
    for data in (
        whole[:-9],
        whole + b"x",
        head,
        b"",
        b"{}\n",
        b"LOXROW1\n",
        b"a" * 70000 + b"\n",
        head + b"\n" + bytes(100),
        head + b"\n" + zlib.compress(body[:-1]),
        head + b"\n" + zlib.compress(body + b"x"),
        head + b"\n" + zlib.compress(body[:-1] + bytes([body[-1] ^ 1])),
        future + b"\n" + packed,
        whole + bytes(2 * len(body)),
    ):
        mill.write("damaged.lox", data)
        mill.same("replay damaged.lox", 2)


@pytest.mark.xdist_group("kept")
def test_a_packed_map(mill: Pair) -> None:
    digest = json.loads(mill.same("layout .", 0))["digest"]
    block = b"\0" + pack("<I", 1) + b"B" + pack("<IqqBdBd", 1, 10000, 0, 2, 801_000, 2, 0)
    mill.write("map.row", b"LOXROW1\n" + digest.encode() + pack("<I", len(block)) + block + pack("<I", 0))
    mill.write("bad.row", b"LOXROW1\n\xff")
    for options in ("", " --json", " --text", " --spill . --json", " --keep packed.lox"):
        assert "bin.fill" in mill.same(f"judge . --map map.row --packed{options}", 4)
    assert json.loads(mill.same("--json judge . --map map.row --packed", 4))["cli"]["next"] == "lox help explain"
    mill.same("replay packed.lox", 0)
    mill.same("judge . --map bad.row --packed", 3)
    mill.same("judge . --map bad.row --packed --keep bad.lox", 2)


def rust(*args: str, cwd: Path, code: int, **env: str) -> subprocess.CompletedProcess[str]:
    done = subprocess.run([RUST, *args], cwd=cwd, capture_output=True, text=True, env={**os.environ, **env})
    assert done.returncode == code, (args, done.stdout, done.stderr)
    return done


@pytest.mark.xdist_group("kept")
def test_usage_errors_share_the_exit_code_and_the_stream(mill: Pair) -> None:
    """clap has its own words for them."""
    for line in (
        "",
        "jduge",
        "check",
        "layout",
        "replay",
        "judge --mapp x",
        "judge . --map",
        "completion csh",
        "help x",
    ):
        for words in (line.split(), ["--json", *line.split()] if line else []):
            both = [
                subprocess.run([program, *words], cwd=mill.python, capture_output=True, text=True)
                for program in (LOX, RUST)
            ]
            assert [one.returncode for one in both] == [2, 2], (words, both)
            assert both[0].stderr and both[1].stderr
            if not words or words[0] != "--json":
                assert not both[0].stdout and not both[1].stdout
                continue
            [python, other] = [json.loads(one.stdout)["cli"] for one in both]
            for cli in (python, other):
                assert cli["problems"][0].pop("message")
            assert python == other
    assert "Did you mean --map?" in rust("--text", "judge", "--mapp", "x", cwd=mill.rust, code=2).stderr


def test_sources_and_empty_folders_are_never_passed_over(tmp_path: Path) -> None:
    """A module beside its source can be an older build. Nothing judged is no pass."""
    pair = _mill(tmp_path)
    rules = pair.rust / "rules"
    for name in ("bin_fill.py", "other.rs", "other.ts"):
        (rules / name).write_text("")
        done = rust("judge", ".", "--map", "map.json", cwd=pair.rust, code=2)
        assert name in done.stderr and "compile" in done.stderr and not done.stdout
        (rules / name).unlink()
    module = (rules / "bin_fill.wasm").rename(pair.rust / "bin_fill.wasm")
    assert "no compiled rules" in rust("judge", ".", "--map", "map.json", cwd=pair.rust, code=2).stderr
    # Measurements alone judge nothing either.
    shutil.copy(PARK / "measures/park-measures.wasm", rules)
    assert "no compiled rules" in rust("judge", ".", "--map", "map.json", cwd=pair.rust, code=2).stderr
    # A module of another schema stops. It does not pass.
    module.rename(rules / "bin_fill.wasm")
    (rules / "park-measures.wasm").unlink()
    schema = pair.rust / "schema.toml"
    schema.write_text(schema.read_text().replace('unit = "mm"', 'unit = "cm"'))
    report = json.loads(rust("judge", ".", "--map", "map.json", "--json", cwd=pair.rust, code=1).stdout)
    assert report["stopped"] and not report["findings"]


def test_python_answers_for_a_rule_in_python(tmp_path: Path) -> None:
    """Handed over with the same words, so the answer is that of lox."""
    pair = _mill(tmp_path)
    here = pair.python

    for line, code in [
        ("check .", 0),
        ("check . nope", 2),
        ("--json check .", 0),
        ("said . bin.fill", 0),
        ("help check", 0),
        ("try --help", 0),
        ("try . --nope", 2),
        ("try . --map map.json", 0),
        ("watch rules/bin_fill.py --map map.json --once --json", 0),
        ("upgrade .", 0),
        ("shadow . . --map map.json", 4),
        ("shadow . . --map map.json --json", 4),
        ("shadow . . --map none.json", 2),
        ("help shadow", 0),
        ("judge . --map map.json", 4),
        ("judge . --map map.json --text", 4),
        ("--json judge . --map map.json --limit 1", 4),
        ("explain bin.fill/B . --map map.json", 0),
        ("explain bin.fill/B --rule rules/bin_fill.py --map map.json", 0),
        ("--json explain bin.fill/B . --rule rules/bin_fill.py --map map.json", 0),
        ("explain bin.fill/B rules/bin_fill.py --map map.json", 0),
        ("explain bin.fill/B --rule rules/none.py --map map.json", 2),
        ("report . --map map.json --time now --out page.html", 4),
        ("report . --map map.json --out schema.toml", 2),
        ("find . Bin.level", 0),
        ("find . --like rules/bin_fill.py", 0),
        ("schema-change . schema.toml", 0),
        ("judge . --map map.json --make", 0),
        ("judge . --map map.json --keep broken.lox", 2),
        ("judge . --map map.json", 1),
        ("--json judge . --map map.json", 1),
    ]:
        if code == 1 or "broken" in line:
            # One source that is not there. It is set aside, not passed over.
            (here / "rules/other.py").unlink(missing_ok=True)
            (here / "rules/other.py").symlink_to("nowhere.py")
        runs = [
            subprocess.run(
                [program, *line.split()], cwd=here, capture_output=True, env={**os.environ, "LOX_PYTHON": str(LOX)}
            )
            for program in (LOX, LOX, RUST)  # The first one can still build.
        ][1:]
        assert [run.returncode for run in runs] == [code, code], (line, runs)
        assert runs[0].stdout == runs[1].stdout and runs[0].stderr == runs[1].stderr, line
    (here / "rules/other.py").unlink()
    # The same through PATH, and only there.
    ways: list[tuple[dict[str, str], int]] = [
        ({"LOX_PYTHON": "", "PATH": f"{LOX.parent}:{os.environ['PATH']}"}, 0),
        ({"LOX_PYTHON": "", "PATH": "/nowhere:.:"}, 2),
        ({"LOX_PYTHON": "off", "PATH": str(LOX.parent)}, 2),
        ({"LOX_PYTHON": "lox"}, 2),
        ({"LOX_PYTHON": str(RUST)}, 2),  # It would start itself for ever.
    ]
    (here / "lox").write_text("#!/bin/sh\necho planted\n")
    (here / "lox").chmod(0o755)
    for env, code in ways:
        done = rust("check", ".", cwd=here, code=code, **env)
        assert "planted" not in done.stdout and ("LOX_PYTHON" in done.stderr) == (code == 2), done


def test_profile_of_compiled_rules(tmp_path: Path) -> None:
    """The Python lox takes none either, so nobody should be told to install it."""
    here = _mill(tmp_path / "mill").python
    subprocess.run([LOX, "compile", ".", "--out", "flat"], cwd=here, check=True, capture_output=True)
    (here / "zebra/rules").mkdir(parents=True)
    shutil.copy(here / "schema.toml", here / "zebra")
    shutil.copy(here / "flat/bin_fill.wasm", here / "zebra/rules")
    why = "lox: lox profile takes rules in Python, and this folder has only compiled ones.\n"
    for python in ("off", str(LOX)):
        for line in (
            "profile zebra",
            "profile flat --map map.json",
            "profile --map map.json zebra --share out.txt",
            "profile --json --anonymous --map=map.json zebra",
            "profile --anon --js -- zebra",
            "--json profile zebra --share out.txt --key key.txt",
        ):
            done = rust(*line.split(), cwd=here, code=2, LOX_PYTHON=python)
            assert done.stderr == why and "zebra" not in done.stdout, line
            assert (why[5:-1] in done.stdout) == line.startswith("--json"), line
        assert not (here / "out.txt").exists() and not (here / "key.txt").exists()
    # A rule in Python, one word of help and a folder without rules are still for lox.
    (here / "empty").mkdir()
    for line in ("profile . --map map.json", "profile zebra --help", "help profile", "profile empty", "profile"):
        assert "needs the Python lox" in rust(*line.split(), cwd=here, code=2, LOX_PYTHON="off").stderr, line
    (here / "zebra/rules/other.py").write_text("")
    assert "needs the Python lox" in rust("profile", "zebra", cwd=here, code=2, LOX_PYTHON="off").stderr
    done = rust("profile", ".", "--map", "map.json", "--share", "out.txt", cwd=here, code=0, LOX_PYTHON=str(LOX))
    assert "bin.fill" not in done.stdout and (here / "out.txt").is_file()


def test_what_a_handed_over_lox_starts(tmp_path: Path) -> None:
    """A rule file runs as Python, so it can start lox-rs, which hands over again."""
    pair = _mill(tmp_path)
    rule = pair.rust / "rules/bin_fill.py"
    # The rule itself may only give names to values, but it can import.
    (pair.rust / "starts.py").write_text(f"""import os, subprocess
if "INNER" not in os.environ:
    done = subprocess.run([{str(RUST)!r}, "layout", "."], capture_output=True)
    done = subprocess.run([{str(RUST)!r}, "said", ".", "bin.fill"], env={{**os.environ, "INNER": "1"}}, capture_output=True)
    open("inner.txt", "w").write(f"{{done.returncode}} {{done.stderr.decode()}}")
""")
    (pair.rust / "rules/bin_fill.wasm").unlink(missing_ok=True)
    rule.write_text("import starts\n" + (pair.python / "rules/bin_fill.py").read_text())
    env = {**os.environ, "LOX_PYTHON": str(LOX)}
    done = subprocess.run([RUST, "said", ".", "bin.fill"], cwd=pair.rust, env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert (pair.rust / "inner.txt").read_text().startswith("0 ")


def test_explain_of_a_shared_id_is_handed_over(tmp_path: Path) -> None:
    """The module beside a.ts says Pass, and the rule in Python has a finding."""
    pair, modules, text = _limits(tmp_path)
    env = {**os.environ, "LOX_PYTHON": str(LOX)}

    def same(line: str, code: int) -> str:
        """Python answers for both, so not even a name differs."""
        sides = ((LOX, pair.python), (RUST, pair.rust))
        lox, other = (subprocess.run([p, *line.split()], cwd=c, env=env, capture_output=True) for p, c in sides)
        assert (lox.returncode, lox.stdout, lox.stderr) == (other.returncode, other.stdout, other.stderr)
        assert other.returncode == code, other.stderr
        return (other.stdout + other.stderr).decode()

    pair.write("rules/a.ts", FOREIGN.encode())
    pair.write("rules/a.wasm", modules[900])
    pair.write("rules/z.py", text[800].encode())
    shares = "The id bin.fill is not clear because rules/a.wasm and rules/z.py share it."
    for form in ("explain bin.fill/B . --map map.json", "--json explain bin.fill/B --map map.json"):
        assert shares in same(form, 2)
    # A left over module beside the source, and what judge suggests.
    for side in (pair.python, pair.rust):
        (side / "rules/a.ts").unlink()
        (side / "rules/a.wasm").rename(side / "rules/z_old.wasm")
    same("judge . --map map.json --text", 4)
    old = "rules/z_old.wasm (bin.fill)"
    said = same("explain bin.fill/B . --map map.json --text", 0)
    assert "Finding" in said and f"Left out: {old}. This answer" in said
    same("report . --map map.json --time now --out page.html", 4)
    # A comment gives a source no id. Without its module nobody knows it.
    pair.write("rules/bin_low.ts", b"// Stricter than `bin.fill`\n" + FOREIGN.replace("bin.fill", "bin.low").encode())
    said = same("explain bin.fill/B . --map map.json --text", 0)
    assert said.startswith("Finding") and said.count(f"Left out: rules/bin_low.ts (not compiled), {old}. This") == 1
    assert '"files": [' in same("explain bin.fill/B . --map map.json --json", 0)
    # Nor does an empty module say one, and it does not stop the rule in Python.
    pair.write("rules/bin_low.wasm", b"")
    named = f"Left out: rules/bin_low.ts (not compiled), rules/bin_low.wasm (no id), {old}. This answer"
    assert named in same("explain bin.fill/B . --map map.json --text", 0)
    # A rule in Python that does not load is named as well.
    pair.write("rules/gone.py", b"import nothing_there\n")
    done = subprocess.run(
        [RUST, *"explain bin.fill/B . --map map.json --text".split()],
        cwd=pair.rust,
        env=env,
        capture_output=True,
        text=True,
    )
    named = f"rules/bin_low.ts (not compiled), rules/bin_low.wasm (no id), rules/gone.py (not loaded), {old}. This"
    assert done.returncode == 0 and f"Left out: {named}" in done.stdout
    assert "rules/gone.py: left out: " in done.stderr


@pytest.mark.parametrize("start", ["exec ", ""])
def test_a_lox_that_starts_this_one_again(start: str, tmp_path: Path) -> None:
    """It ran for ever, and without exec it took a new process each time."""
    script = tmp_path / "bin/lox"
    script.parent.mkdir()
    script.write_text(f'#!/bin/sh\necho start >> {tmp_path}/log\n{start}{RUST} "$@"\n')
    script.chmod(0o755)
    for env in ({"LOX_PYTHON": "", "PATH": f"{script.parent}:{os.environ['PATH']}"}, {"LOX_PYTHON": str(script)}):
        for line in (["check", "."], ["--json", "check", "."]):
            (tmp_path / "log").unlink(missing_ok=True)
            done = subprocess.run([RUST, *line], env={**os.environ, **env}, capture_output=True, text=True, timeout=20)
            assert done.returncode == 2 and (tmp_path / "log").read_text() == "start\n"
            assert done.stderr == f"lox: {script} starts lox-rs again, so it is not the Python lox.\n"
            assert bool(done.stdout) == (line[0] == "--json")


def test_the_folder_that_compile_writes(tmp_path: Path) -> None:
    pair = _mill(tmp_path)
    subprocess.run([LOX, "compile", ".", "--out", "built"], cwd=pair.python, check=True, capture_output=True)
    python = subprocess.run([LOX, "judge", "--map", "map.json", "--json"], cwd=pair.python, capture_output=True)
    built = rust("judge", "built", "--map", "map.json", "--json", cwd=pair.python, code=4)
    assert _built(python.stdout).decode() == built.stdout
    outside = rust("judge", str(pair.python / "built"), "--map", "map.json", "--json", cwd=pair.rust, code=4)
    assert outside.stdout == built.stdout
    # The answer is that of the folder with schema.toml, which is compared with Python elsewhere.
    for key in ("bin.fill/A", "bin.fill/B", "bin.fill/F", "bin.none/A", "schema.duplicate_id/B/bin/1@id"):
        for form in (("explain",), ("--json", "explain")):
            line = (*form, key, "--map", str(pair.rust / "map.json"))
            flat = rust(*line, str(pair.python / "built"), cwd=pair.rust, code=0).stdout
            flat = flat.replace(f"{pair.python}/built/", "rules/")
            assert flat == rust(*line, cwd=pair.rust, code=0).stdout
    assert "Finding" in rust("explain", "bin.fill/B", "built", "--map", "map.json", cwd=pair.python, code=0).stdout


@pytest.mark.xdist_group("built")
def test_explain_reads_the_folder_that_compile_writes(built: Pair, tmp_path: Path) -> None:
    """With links and measurements."""
    flat = tmp_path / "flat"
    shutil.copytree(built.rust / "tests/park/rules", flat)
    shutil.copytree(built.rust / "tests/park/measures", flat / "measures")
    (flat / "schema.json").write_bytes(subprocess.check_output([RUST, "layout", "tests/park"], cwd=built.rust))
    for key in _keys(json.loads((built.rust / "run.json").read_text())):
        line = ("explain", key, "--map", "tests/park/three.json", "--json")
        said = rust(*line, str(flat), cwd=built.rust, code=0).stdout.replace(f"{flat}/", "tests/park/rules/")
        assert said == rust(*line, "tests/park", cwd=built.rust, code=0).stdout, key


def test_every_command_of_lox_is_known(tmp_path: Path) -> None:
    """A new command of lox fails here until lox-rs has it on its lists, and does not become an unknown one."""

    def listed(file: str, name: str) -> list[str]:
        found = re.search(rf"const {name}: \[&str; \d+\] = \[(.*?)\];", Path(file).read_text(), re.DOTALL)
        assert found, name
        return re.findall(r'"([^"]+)"', found[1])

    assert listed("cli/src/commands.rs", "NAMES") == [*console.COMMANDS]
    assert set(listed("cli/src/format.rs", "LOCAL_JSON")) == console._LOCAL_JSON
    assert set(listed("cli/src/format.rs", "FILE_OUTPUT")) == console._FILE_OUTPUT
    page = Path("docs/rust-command.md").read_text()
    for name in console.COMMANDS:
        assert re.search(rf"^\| `{name}[ `]", page, re.MULTILINE), name
        env = {**os.environ, "LOX_PYTHON": "off"}
        done = subprocess.run([RUST, "help", name], cwd=tmp_path, capture_output=True, text=True, env=env)
        assert not done.returncode or f"{name} needs the Python lox." in done.stderr, done
    # The help and Tab have them all, those that are handed over as well.
    told = rust("--text", "help", cwd=tmp_path, code=0).stdout
    assert set(console.COMMANDS) <= set(re.findall(r"[a-z-]+", told))
    offered = rust("__complete", "1", "", cwd=tmp_path, code=0, LOX_PYTHON=str(LOX)).stdout
    assert set(console.COMMANDS) <= set(offered.split()), offered


@pytest.mark.xdist_group("kept")
def test_help_version_and_completion(mill: Pair) -> None:
    here = mill.rust
    assert rust("--version", cwd=here, code=0).stdout.startswith("lox-rs ")
    assert rust("help", "judge", cwd=here, code=0).stdout.startswith("Output: text (default)\n")
    assert rust("help", "layout", cwd=here, code=0).stdout.startswith("Output: raw JSON (0.1.0)\n")
    assert "Only the loader checks repeated ids" in rust("help", "json-schema", cwd=here, code=0).stdout
    assert "--record-passes" in rust("judge", "--help", cwd=here, code=0).stdout
    asked = json.loads(rust("--json", "judge", "--help", cwd=here, code=0).stdout)
    assert asked["output"] == "Output: json (--json)" and "4 findings" in asked["help"]
    bare = rust(cwd=here, code=2, CLAUDECODE="1")
    assert not bare.stdout and "Usage" in bare.stderr
    for shell in SHELLS:
        script = rust("completion", shell, cwd=here, code=0).stdout
        assert str(RUST) in script
        assert json.loads(rust("--json", "completion", shell, cwd=here, code=0).stdout)["script"] == script
        if shutil.which(shell):
            subprocess.run([shell, "-n"], input=script, text=True, check=True)


def _asked(program: Path, folder: Path, words: list[str]) -> list[str]:
    """What a shell gets for the last word. The script of fish names the helper."""
    helper = _HELPERS.get(program)
    if helper is None:
        script = subprocess.check_output([program, "completion", "fish", "--text"], cwd=folder, text=True)
        line = next(line for line in script.splitlines() if "(count $before)" in line)
        helper = _HELPERS[program] = shlex.split(line.partition(" (count")[0])
    done = subprocess.run([*helper, str(len(words)), *words], cwd=folder, capture_output=True, text=True)
    assert done.returncode == 0 and not done.stderr, (words, done)
    return done.stdout.splitlines()


_HELPERS: dict[Path, list[str]] = {}


@pytest.mark.xdist_group("park")
def test_tab_offers_what_lox_offers(built: Pair, tmp_path: Path) -> None:
    kept = next(file for file in KEPT if "gap" in file.name)
    for side in (built.python, built.rust):
        shutil.copy(kept, side / "tab.lox")
        (side / "tab.json").write_text('{"findings":[{"key":"other.key/2"}],"tried":{"findings":[{"key":"a\\nb"}]}}')
        (side / "tests/park/profiles").mkdir(exist_ok=True)
        (side / "tests/park/profiles/winter.toml").touch()

    def same(line: str) -> list[str]:
        words = line.split(" ")
        found = [_asked(program, side, words) for program, side in ((LOX, built.python), (RUST, built.rust))]
        assert found[0] == found[1], line
        return found[1]

    commands = ("judge", "explain", "report", "replay", "layout", "describe", "types", "schema-change", "find")
    for command in commands:
        offered = [_asked(program, built.rust, [command, "--"]) for program in (LOX, RUST)]
        if command == "report":  # Only lox publishes.
            offered[0] = [one for one in offered[0] if one not in PUBLISHING]
        assert offered[0] == offered[1] and "--help" in offered[1]
        assert command in same(command[:3]) and command in same(f"help {command[:3]}")
    for line, offer in [
        ("-", "--version"),
        ("--json ju", "judge"),
        ("completion ", "zsh"),
        ("find tests/park Pos", "Post"),
        ("find tests/park Walk.k", "Walk.kerb"),
        ("find tests/park text:", "text:contains"),
        ("find tests/park required:", "required:link"),
        ("find tests/park --any P", "Post"),
        ("find tests/park Post --without ", "Walk.kerb"),
        ("judge tests/park --jobs ", "auto"),
        ("judge tests/park --profile ", "tests/park/profiles/winter.toml"),
        ("explain --report tab.json ", "other.key/2"),
        ("explain --report tab.json --js", "--json"),
        ("explain --report nothing.json ", None),
        ("find tests/park --words ", None),
        ("judge tests/park --map ", None),
        ("judge nothing ", None),
        ("nonsense ", None),
    ]:
        found = same(line)
        assert offer in found if offer else not found, (line, found)
    keys = same("explain --report tab.lox ")
    assert keys and all("/" in key for key in keys)
    assert same(f"explain --report tab.lox {keys[0][:9]}")
    # The schema counts. Nothing is compiled or run, and nothing is printed for damage.
    for text in ("", "[", '{"findings":3}', '{"findings":[3,{}]}'):
        (built.rust / "bad.json").write_text(text)
        assert not any(_asked(RUST, built.rust, ["explain", "--report", "bad.json", ""]))
    whole = kept.read_bytes()
    for data in (b"", whole[:200], whole[:-200], whole.replace(b'"format":1', b'"format":7')):
        (built.rust / "bad.lox").write_bytes(data)
        _asked(RUST, built.rust, ["explain", "--report", "bad.lox", ""])
    # Without a run the compiled rules are known, which lox does not offer.
    shutil.copytree(built.rust / "tests/park/rules", tmp_path / "rules")
    shutil.copy(PARK / "schema.toml", tmp_path)
    assert "post.clear/" in _asked(RUST, tmp_path, ["explain", "post."])
    # Bash hands over the pieces and replaces only the last one.
    for words, expected in [
        (["find", "tests/park", "required", ":", "l"], ["link"]),
        (["find", "tests/park", "required", ":"], [one[9:] for one in same("find tests/park required:")]),
    ]:
        assert _asked(RUST, built.rust, words) == expected


@pytest.mark.parametrize("shell", SHELLS)
def test_a_press_of_tab(shell: str, tmp_path: Path) -> None:
    """In a real line editor, with files, spaces and the pieces of bash."""
    if not shutil.which(shell):
        pytest.skip(f"{shell} unavailable")
    here = tmp_path / "it's here"
    here.mkdir()
    program = here / "lox-rs"
    shutil.copy(RUST, program)
    (tmp_path / "rc").write_bytes(subprocess.check_output([program, "completion", shell, "--text"]))
    shutil.copy(PARK / "schema.toml", here)
    (here / "map-unique.json").touch()
    (here / "winter map.json").touch()
    (here / "profiles").mkdir()
    (here / "profiles/first choice.toml").touch()
    (here / "run.json").write_text('{"findings":[{"key":"room.near/P@Q%2F"}]}')
    (here / "evil.json").write_text('{"findings":[{"key":"$(touch bad)/A"}]}')
    presses = [
        ("ju", ["judge"]),
        ("schema-c", ["schema-change"]),
        ("find . required:W", ["find", ".", "required:Walk.kerb"]),
        ("judge --map map-uni", ["judge", "--map", "map-unique.json"]),
        ("judge --map win", ["judge", "--map", "winter map.json"]),
        ("judge --profile profiles/fi", ["judge", "--profile", "profiles/first choice.toml"]),
        ("explain room", ["explain", "room.near/P@Q%2F"]),
        ("explain room.near/P@", ["explain", "room.near/P@Q%2F"]),
        ("explain --report evil.json ", ["explain", "--report", "evil.json", "$(touch bad)/A"]),
    ]
    if shell == "fish":
        # Its editor wants a terminal that answers. It can say what Tab offers.
        for line, words in presses:
            ask = f"source {shlex.quote(str(tmp_path / 'rc'))}; complete -C {shlex.quote('lox-rs ' + line)}"
            got = subprocess.check_output(["fish", "--no-config", "-c", ask], cwd=here, text=True).splitlines()
            assert words[-1] in {re.sub(r"\\(.)", r"\1", one.partition("\t")[0]) for one in got}, (line, got)
        return
    parent, child = pty.openpty()
    flags = ["--norc", "--noprofile"] if shell == "bash" else ["-f"]
    env = {**os.environ, "TERM": "dumb", "HOME": str(tmp_path)}
    with subprocess.Popen([shell, *flags, "-i"], cwd=here, stdin=child, stdout=child, stderr=child, env=env) as proc:
        os.close(child)
        try:

            def until(needle: str) -> None:
                seen, deadline = b"", time.monotonic() + 20
                while needle.encode() not in seen:
                    assert select.select([parent], [], [], max(0, deadline - time.monotonic()))[0], (needle, seen)
                    seen += os.read(parent, 4096)

            start = "autoload -Uz compinit; compinit -D; bindkey -e; " if shell == "zsh" else ""
            start += 'lox-rs() { echo "ARGS-$#"; printf "<%s>" "$@"; echo; }; '
            os.write(parent, (start + "source ../rc; echo READY-$((3+4))\n").encode())
            until("READY-7")
            for line, words in presses:
                os.write(parent, f"lox-rs {line}\t\n".encode())
                until("".join(f"<{word}>" for word in words))
        finally:
            os.close(parent)
            proc.terminate()
            try:
                proc.wait(1)
            except subprocess.TimeoutExpired:
                proc.kill()
    assert not (here / "bad").exists()


@pytest.mark.xdist_group("mill")
def test_a_wrong_number_of_workers(mill: Pair) -> None:
    said = json.loads(mill.same("--json judge --map map.json --jobs -1", 2))
    [problem] = said["cli"]["problems"]
    assert problem["message"] == "--jobs needs a positive integer or auto"
    assert problem["action"] == "Fix the diagnostic and retry."
    mill.same("judge --map map.json --jobs 0 --jobs 2", 4)


@pytest.mark.xdist_group("mill")
def test_a_folder_for_scratch_files_that_is_not_there(mill: Pair) -> None:
    assert '"exit":4' in mill.same("--json judge --map map.json --spill .", 4, TMPDIR="/nowhere")
    mill.same("--json judge --map map.json --spill nowhere", 2)


@pytest.mark.xdist_group("mill")
def test_a_folder_that_python_cannot_import(mill: Pair) -> None:
    """Modules import nothing, so lox-rs judges below a name with a hyphen."""
    for side in (mill.python, mill.rust):
        shutil.copytree(side / "rules", side / "new-place/rules")
        shutil.copy(side / "schema.toml", side / "new-place")
    line = ["judge", "new-place", "--map", "map.json"]
    python = subprocess.run([LOX, *line], cwd=mill.python, capture_output=True, text=True)
    assert python.returncode == 2 and "hyphen" in python.stderr
    assert "bin.fill/B" in rust(*line, "--json", cwd=mill.rust, code=4).stdout


@pytest.mark.xdist_group("built")
def test_a_report_of_a_run_with_the_folder_of_its_modules(built: Pair, tmp_path: Path) -> None:
    """A run of lox-rs has no digests of sources. This is what the page promises."""
    out = f"--map tests/park/three.json --out {tmp_path}/page.html"
    line = f"report tests/park --report run.json {out}"
    built.same(line, 4)
    done = subprocess.run(
        [LOX, *f"report {PARK} {out} --report run.json".split()], cwd=built.python, capture_output=True
    )
    assert done.returncode == 2
    # The folder that compile writes has no schema.toml. Only lox-rs reads it.
    for side in (built.python, built.rust):
        shutil.copytree(side / "tests/park/rules", side / "flat", dirs_exist_ok=True)
        for module in (side / "tests/park/measures").glob("*.wasm"):
            shutil.copy(module, side / "flat")
        (side / "flat/schema.json").write_bytes(rust("layout", "tests/park", cwd=side, code=0).stdout.encode())
    line = line.replace("report tests/park", "report flat")
    python = subprocess.run([LOX, *line.split()], cwd=built.python, capture_output=True, text=True)
    assert python.returncode == 2 and "flat has no schema.toml" in python.stderr
    rust(*line.split(), cwd=built.rust, code=4)


@pytest.mark.parametrize("target", ["/dev/full", "closed"])
@pytest.mark.xdist_group("mill")
def test_output_that_nobody_can_read(mill: Pair, target: str) -> None:
    """The host decides the exit where it writes. Python adds 120 and 2 of its own."""

    def run(line: str) -> tuple[list[int], list[str]]:
        ends = []
        for program, side in ((LOX, mill.python), (RUST, mill.rust)):
            if target == "closed":
                read, write = os.pipe()
                os.close(read)
            else:
                write = os.open(target, os.O_WRONLY)
            env = {name: value for name, value in os.environ.items() if name != "PYTHONUNBUFFERED"}
            ends.append(
                subprocess.run([program, *line.split()], cwd=side, stdout=write, stderr=subprocess.PIPE, env=env)
            )
            os.close(write)
        return [end.returncode for end in ends], [_built(end.stderr).decode() for end in ends]

    said = {
        "judge --map map.json --json": 1,
        "judge --map map.json": 1,
        "judge --map broken.json --json": 1,
        "judge --map broken.json --json --spill .": 1,
        "judge --map map.json --json --spill .": 2,
    }
    for line, code in said.items():
        ends, why = run(line)
        assert ends == [code, code], (line, why)
        if code == 2:
            assert why[0] == why[1] and "cannot finish report" in why[1]
    for line in (
        "layout .",
        "describe .",
        "--json layout .",
        "--help",
        "replay run.lox",
        "judge --map map.json --keep x.lox",
    ):
        if "run.lox" in line:
            mill.same("judge --map map.json --keep run.lox", 4)
        [python, other], why = run(line)
        assert other == 1 and python in (1, 2, 120), (line, python, why)
        assert ("No space left" in why[1]) == (target != "closed")


@pytest.mark.xdist_group("park")
def test_a_closed_pipe_is_quiet(park: Pair) -> None:
    line = f"set -o pipefail; {RUST} judge tests/park --map tests/park/results.json --json | head -c 1"
    done = subprocess.run(["bash", "-c", line], cwd=park.rust, capture_output=True, text=True)
    # The report can fit into the pipe before head ends, and is then written in full.
    assert done.stdout == "{" and done.stderr == "" and done.returncode in (1, 4)
