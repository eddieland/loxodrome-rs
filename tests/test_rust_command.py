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
        assert _built(out) == _built(rust_out), line
        assert _built(err) == _built(rust_err), line
        assert runs[0].returncode == runs[1].returncode, (line, err)
        return rust_out.decode(), runs[1].returncode


def _built(text: bytes) -> bytes:
    """Remove what only a run from sources can say, and where its modules lie."""
    text = re.sub(rb"Ruff may rewrite [^\n]*\n", b"", text)
    text = re.sub(rb',\s*"source": ?"[0-9a-f]{16}"(?=\s*\})', b"", text)
    return re.sub(rb"(?:target/try/(?:tests/park/)?|(?:tests/park/)?rules/)(\w+\.wasm)", rb"MODULES/\1", text)


@pytest.fixture(scope="module", autouse=True)
def binary(tmp_path_factory: pytest.TempPathFactory) -> Iterator[None]:
    assert RUST.is_file(), "Run make cli-bin first"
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


@pytest.mark.xdist_group("park")
def test_schemas(mill: Pair, park: Pair) -> None:
    for name in SCHEMAS:
        mill.write(f"{name}/schema.toml", Path(name, "schema.toml").read_bytes())
    for command in ("layout", "describe", "types"):
        for form in (command, f"--json {command}", f"--text {command}"):
            park.same(f"{form} tests/park", 0)
            mill.same(f"{form} wrong", 2)
            mill.same(f"{form} bare", 2)
        for folder in (".", *SCHEMAS):
            mill.same(f"{command} {folder}", 0)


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
    rule.write_text(rule.read_text().replace("value=800", "value=801").replace("mm(801)", "mm(802)"))
    pair.build()
    assert json.loads(pair.same(judge, 0, LOX_MODULE_CACHE=str(folder)))["findings"] == []
    # Somebody else could write there.
    shutil.rmtree(folder)
    folder.mkdir(mode=0o755)
    folder.chmod(0o755)
    pair.same(judge, 0, LOX_MODULE_CACHE=str(folder))
    assert not list(folder.iterdir())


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
        ("judge . --map map.json", 4),
        ("judge . --map map.json --text", 4),
        ("--json judge . --map map.json --limit 1", 4),
        ("explain bin.fill/B . --map map.json", 0),
        ("find . Bin.level", 0),
        ("find . --like rules/bin_fill.py", 0),
        ("schema-change . schema.toml", 0),
    ]:
        runs = [
            subprocess.run(
                [program, *line.split()], cwd=here, capture_output=True, env={**os.environ, "LOX_PYTHON": str(LOX)}
            )
            for program in (LOX, LOX, RUST)  # The first one can still build.
        ][1:]
        assert [run.returncode for run in runs] == [code, code], (line, runs)
        assert runs[0].stdout == runs[1].stdout and runs[0].stderr == runs[1].stderr, line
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


def test_the_folder_that_compile_writes(tmp_path: Path) -> None:
    pair = _mill(tmp_path)
    subprocess.run([LOX, "compile", ".", "--out", "built"], cwd=pair.python, check=True, capture_output=True)
    python = subprocess.run([LOX, "judge", "--map", "map.json", "--json"], cwd=pair.python, capture_output=True)
    built = rust("judge", "built", "--map", "map.json", "--json", cwd=pair.python, code=4)
    assert _built(python.stdout).decode() == built.stdout
    outside = rust("judge", str(pair.python / "built"), "--map", "map.json", "--json", cwd=pair.rust, code=4)
    assert outside.stdout == built.stdout


@pytest.mark.xdist_group("kept")
def test_help_version_and_completion(mill: Pair) -> None:
    here = mill.rust
    assert rust("--version", cwd=here, code=0).stdout.startswith("lox-rs ")
    assert rust("help", "judge", cwd=here, code=0).stdout.startswith("Output: text (default)\n")
    assert rust("help", "layout", cwd=here, code=0).stdout.startswith("Output: raw JSON (0.1.0)\n")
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


@pytest.mark.xdist_group("park")
def test_a_closed_pipe_is_quiet(park: Pair) -> None:
    line = f"set -o pipefail; {RUST} judge tests/park --map tests/park/results.json --json | head -c 1"
    done = subprocess.run(["bash", "-c", line], cwd=park.rust, capture_output=True, text=True)
    assert done.stdout == "{" and done.stderr == ""
