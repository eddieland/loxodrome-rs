"""The Rust command against the Python one, byte for byte.

Both run in folders of the same name. The Python one has the sources and the
Rust one the modules built from them. `docs/rust-command.md` gives the reason
for each difference that is removed here before the comparison.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import zlib
from pathlib import Path
from struct import pack

import pytest
from loxodrome.rules import core

LOX = Path(sys.executable).with_name("lox")
RUST = Path("target/debug/lox-rs").resolve()
PARK = Path("tests/park").resolve()
KEPT = sorted(Path("tests").resolve().glob("*.lox"))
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
        assert [run.returncode for run in runs] == [code, code], (line, err)
        return rust_out.decode()


def _built(text: bytes) -> bytes:
    """Remove what only a run from sources can say, and where its modules lie."""
    text = re.sub(rb"Ruff may rewrite [^\n]*\n", b"", text)
    text = re.sub(rb',\s*"source": ?"[0-9a-f]{16}"(?=\s*\})', b"", text)
    return re.sub(rb"(?:target/try/(?:tests/park/)?|(?:tests/park/)?rules/)(\w+\.wasm)", rb"MODULES/\1", text)


@pytest.fixture(scope="module", autouse=True)
def binary() -> None:
    assert RUST.is_file(), "Run make cli-bin first"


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


@pytest.mark.parametrize("name", MAPS)
def test_every_map_of_the_park(park: Pair, name: str) -> None:
    report = json.loads(park.same(f"--json judge tests/park --map tests/park/{name}", 0 if name == "empty.json" else 4))
    assert len(report["builds"]) == len(list((PARK / "rules").glob("*.py")))
    assert not report["stopped"]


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
def test_calls_of_judge(mill: Pair, line: str, code: int) -> None:
    said = mill.same(line, code)
    if line.startswith("--json"):
        assert json.loads(said)["cli"]["exit"] == code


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


def test_the_choice_of_a_format(mill: Pair) -> None:
    judge = "judge . --map map.json"
    assert mill.same(judge, 4, CLAUDECODE="1").startswith('{"cli"')
    assert mill.same(judge, 4, CODEX_THREAD_ID="x").startswith('{"cli"')
    assert mill.same(judge, 4, LOX_OUTPUT="json", CLAUDECODE="1").startswith('{"cli"')
    assert "First finding key" in mill.same(judge, 4, LOX_OUTPUT="text", CLAUDECODE="1")
    assert mill.same(f"{judge} --record-passes", 4, CLAUDECODE="1").startswith("{\n")
    assert mill.same("types .", 0, OPENCODE="1").startswith("//")
    assert mill.same("types .", 0, LOX_OUTPUT="json").startswith('{"cli"')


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


def test_kept_runs_of_earlier_versions(mill: Pair) -> None:
    assert KEPT
    for file in KEPT:
        mill.write(file.name, file.read_bytes())
        code = 1 if file.name.startswith("chute-gap") else 0
        mill.same(f"replay {file.name}", code)
        mill.same(f"--json replay {file.name}", code)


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


def test_the_folder_that_compile_writes(tmp_path: Path) -> None:
    pair = _mill(tmp_path)
    subprocess.run([LOX, "compile", ".", "--out", "built"], cwd=pair.python, check=True, capture_output=True)
    python = subprocess.run([LOX, "judge", "--map", "map.json", "--json"], cwd=pair.python, capture_output=True)
    built = rust("judge", "built", "--map", "map.json", "--json", cwd=pair.python, code=4)
    assert _built(python.stdout).decode() == built.stdout
    outside = rust("judge", str(pair.python / "built"), "--map", "map.json", "--json", cwd=pair.rust, code=4)
    assert outside.stdout == built.stdout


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
    for shell in ("bash", "zsh", "fish"):
        script = rust("completion", shell, cwd=here, code=0).stdout
        assert "record-passes" in script and "replay" in script
        assert json.loads(rust("--json", "completion", shell, cwd=here, code=0).stdout)["script"] == script
        if shutil.which(shell):
            subprocess.run([shell, "-n"], input=script, text=True, check=True)
    ask = (
        "source <(lox-rs completion bash); COMP_WORDS=(lox-rs judge --rec); COMP_CWORD=2; "
        '$(complete -p lox-rs | sed "s/.*-F \\([^ ]*\\).*/\\1/") lox-rs --rec judge; echo "${COMPREPLY[@]}"'
    )
    env = {**os.environ, "PATH": f"{RUST.parent}:{os.environ['PATH']}"}
    done = subprocess.run(["bash", "-c", ask], capture_output=True, text=True, env=env)
    assert done.stdout == "--record-skips --record-passes\n", done


def test_a_closed_pipe_is_quiet(park: Pair) -> None:
    line = f"set -o pipefail; {RUST} judge tests/park --map tests/park/results.json --json | head -c 1"
    done = subprocess.run(["bash", "-c", line], cwd=park.rust, capture_output=True, text=True)
    assert done.stdout == "{" and done.stderr == ""
