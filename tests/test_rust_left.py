"""Each file in `rules/` is judged or named: a table of folders made by a program, for both commands.

`KINDS` has every kind of entry that is known, as the files that share a name.
A folder holds two of them, in every combination. What each file really is
stands in the table, and what a command judged is read from its own evidence:
the digests of a judgement, the file of an explanation and of a search. So the
one question needs no list of cases. Is every other file named, and no more?
"""

import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations_with_replacement
from pathlib import Path
from typing import Any

import pytest
from loxodrome.rules import core
from loxodrome.rules.report import read_snapshot

LOX = Path(sys.executable).with_name("lox")
RUST = Path("target/debug/lox-rs").resolve()
#: Every how many folders a run takes one. 1 is the whole table, and the sample is always the same.
SHARE = int(os.environ.get("LOX_FOLDERS_SHARE", "9"))

RULE = """from loxodrome.rules import AtMost, Example, Length, Measured, draw, fails, mm, rule

from place.kinds import Bin


@rule("bin.ID", version=1, severity="error", limit=AtMost("max_mm", Length, value=LIMIT, why="Shut the lid."))
def lid(bin: Bin) -> Measured:
    \"\"\"Is the bin too full?\"\"\"
    return Measured(bin.level)


EXAMPLES = [Example("Over", [draw(Bin, "X", [(0, 0)], level=mm(950))], fails("X", mm(950), at=(0, 0)))]
"""
# The bin is 801 mm full, so a limit of 900 passes and one of 800 is a finding.
RULES = {
    "fill a": ("fill", 900),
    "fill b": ("fill", 800),
    "other a": ("other", 900),
    "other b": ("other", 800),
}
MAP = (
    '{"crs":"OGC:CRS84","units":{"bin":{"level":"mm"}},'
    '"bin":[{"id":"B","geometry":[0,0],"level":801,"open_top":false}]}'
)

#: What the files of one name are. `fill` and `other` are rules, and `foreign` is a source that only a module can say
#: something about. Nobody can load what is `broken`, `unsaid` has no id that anybody can read, and nobody can read what
#: is `gone`, a `folder` or a `pipe`.
KINDS = {
    "source": {"py": "fill"},
    "other source": {"py": "other"},
    "broken source": {"py": "broken"},
    "source gone": {"py": "gone"},
    "source folder": {"py": "folder"},
    "typescript": {"ts": "foreign"},
    "rust": {"rs": "foreign"},
    "typescript gone": {"ts": "gone"},
    "typescript, pipe": {"ts": "pipe"},
    "rust folder": {"rs": "folder"},
    "module": {"wasm": "fill"},
    "other module": {"wasm": "other"},
    "module cut off": {"wasm": "broken"},
    "module gone": {"wasm": "gone"},
    "module folder": {"wasm": "folder"},
    "measurements": {"wasm": "measurements"},
    "source, module": {"py": "fill", "wasm": "fill"},
    "source, old module": {"py": "fill", "wasm": "other"},
    "other source, old module": {"py": "other", "wasm": "fill"},
    "broken source, module": {"py": "broken", "wasm": "fill"},
    "source without an id, module": {"py": "unsaid", "wasm": "fill"},
    "source, module cut off": {"py": "fill", "wasm": "broken"},
    "source gone, module": {"py": "gone", "wasm": "fill"},
    "source, module gone": {"py": "fill", "wasm": "gone"},
    "source, measurements": {"py": "fill", "wasm": "measurements"},
    "source, typescript": {"py": "fill", "ts": "foreign"},
    "source, rust gone": {"py": "fill", "rs": "gone"},
    "typescript, module": {"ts": "foreign", "wasm": "fill"},
    "rust, other module": {"rs": "foreign", "wasm": "other"},
    "typescript gone, module": {"ts": "gone", "wasm": "fill"},
    "rust, module cut off": {"rs": "foreign", "wasm": "broken"},
    "typescript, module gone": {"ts": "foreign", "wasm": "gone"},
    "rust, measurements": {"rs": "foreign", "wasm": "measurements"},
}
EXPLAIN = ["explain", "bin.fill/B", "place", "--map", "map.json"]
LINES = {
    "judge": ["judge", "place", "--map", "map.json", "--full"],
    "report": ["report", "place", "--map", "map.json", "--out", "page.html", "--time", "now"],
    "find": ["find", "place", "--any", "Bin", "--full"],
    "schema-change": ["schema-change", "place", "place/schema.toml", "--full"],
    "explain": EXPLAIN,
    "explain the chosen": [*EXPLAIN, "--rule", "chosen.wasm"],
}


def _env() -> dict[str, str]:
    hidden = ("CLAUDECODE", "CODEX_THREAD_ID", "GEMINI_CLI", "LOX_OUTPUT", "OPENCODE", "PYTHONUNBUFFERED")
    return {name: value for name, value in os.environ.items() if name not in hidden}


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> dict[str, tuple[str, bytes]]:
    """Source and module of each rule."""
    assert RUST.is_file(), "Run make cli-bin first"
    folder = tmp_path_factory.mktemp("built")
    use = folder / "place"
    use.mkdir()
    subprocess.run([LOX, "init"], cwd=use, check=True, capture_output=True)
    (use / "rules/bin_fill.py").unlink()
    found = {}
    for name, (id, limit) in RULES.items():
        file = use / f"rules/{name.replace(' ', '_')}.py"
        file.write_text(RULE.replace("ID", id).replace("LIMIT", str(limit)))
        done = subprocess.run([LOX, "compile", f"place/rules/{file.name}", "--out", f"{name}.wasm"], cwd=folder)
        assert done.returncode == 0
        found[name] = file.read_text(), (folder / f"{name}.wasm").read_bytes()
        file.unlink()
    found["schema"] = (use / "schema.toml").read_text(), b""
    return found


def _measurements() -> bytes:
    """An empty WebAssembly module that says it holds a measurement."""
    name, said = b"measures", b'{"edition":1,"measures":{"depth":{}}}'
    body = bytes([len(name)]) + name + said
    return b"\0asm\1\0\0\0" + bytes([0, len(body)]) + body


def _place(root: Path, kinds: tuple[str, ...], built: dict[str, tuple[str, bytes]]) -> dict[str, str]:
    """Write the folder and give back what each file is."""
    rules = root / "place/rules"
    rules.mkdir(parents=True)
    (root / "place/schema.toml").write_text(built["schema"][0])
    (root / "map.json").write_text(MAP)
    (root / "chosen.wasm").write_bytes(built["fill a"][1])
    (rules / "__init__.py").write_text("")
    truth = {}
    # The second rule finds what the first one lets pass, so a rule that is missing changes the answer.
    for stem, kind in zip(("a", "b"), kinds, strict=True):
        for ending, what in KINDS[kind].items():
            file = rules / f"{stem}.{ending}"
            truth[f"place/rules/{file.name}"] = what
            source, module = built[f"{'other' if what == 'other' else 'fill'} {stem}"]
            if what == "gone":
                file.symlink_to("nowhere")
            elif what == "folder":
                file.mkdir()
            elif what == "pipe":
                os.mkfifo(file)
            elif what == "foreign":
                file.write_text("")
            elif what == "unsaid":
                file.write_text("def (\n")
            elif what == "measurements":
                file.write_bytes(_measurements())
            elif what == "broken":
                file.write_bytes(b"raise SystemExit(0)\n" + source.encode() if ending == "py" else module[:300])
            else:
                file.write_bytes(source.encode() if ending == "py" else module)
    return truth


def _judged(command: str, root: Path, said: dict[str, Any], files: dict[str, str]) -> dict[str, str | None]:
    """The files that the answer itself says it comes from, or that it says it set aside. Those with their id."""
    if command.startswith("explain"):
        return {str(said["file"]): None} if "file" in said else {}
    if command == "find":
        return {hit["file"]: None for hit in said["rules"]}
    if command == "schema-change":
        # It gives ids. Of each name it takes the module, and two files never have one id.
        ids = {rule["id"].removeprefix("bin.") for rule in said["rules"]}
        first = (file for file in files if file.endswith(".wasm") or f"{file.rpartition('.')[0]}.wasm" not in files)
        return {file: None for file in first if files[file] in ids}
    run = read_snapshot(root / "page.html")["run"] if command == "report" else said
    digests = {digest for build in run["builds"].values() for digest in build.values()}
    kept = {file for file in files if (root / file).is_file() and core.digest((root / file).read_bytes()) in digests}
    aside = {stop["file"].replace("target/try/place/", "place/rules/"): stop["rule"] for stop in said["stopped"]}
    return dict.fromkeys(kept) | aside


def _to_name(command: str, truth: dict[str, str], judged: dict[str, str | None], program: Path) -> set[str]:
    """Everything that was not judged, but for four reasons that the table itself gives."""
    # A module and its source in TypeScript have one name. What the source is only the others of that name can tell.
    ids = {file: {"fill": "fill", "other": "other"}.get(what) for file, what in truth.items()}
    if command.startswith("explain") and program is RUST:
        # It cannot load a rule in Python, so it cannot know that it is another one.
        ids.update({file: None for file in truth if file.endswith(".py")})
    ids.update({file: id.removeprefix("bin.") for file, id in judged.items() if id})
    named = set()
    for file, what in truth.items():
        beside = [f"{file.rpartition('.')[0]}.{ending}" for ending in ("py", "rs", "ts", "wasm")]
        says = next((ids[one] for one in beside if ids.get(one)), None) if what == "foreign" else ids[file]
        form = {ids[one] for one in beside if one in judged and one != file} - {None}
        if says is None and what in ("broken", "unsaid") and form and not command.startswith("explain"):
            # Of one name they are one rule, unless an id says that it is another one.
            continue
        is_other = command.startswith("explain") and says == "other"
        is_unwanted = command == "explain the chosen" and says == "fill"
        if file not in judged and what != "measurements" and not (says in form or is_other or is_unwanted):
            named.add(file)
    return named


def _check(root: Path, command: str, program: Path, truth: dict[str, str], context: object) -> str | None:
    """Run one command, ask the question and give back its result."""
    page = root / "page.html"
    page.unlink(missing_ok=True)
    line = [program, "--json", *LINES[command]]
    done = subprocess.run(line, cwd=root, env=_env(), capture_output=True, text=True, timeout=100)
    assert "Traceback" not in done.stderr, (context, done.stderr)
    said = json.loads(done.stdout)
    if set(said) == {"cli"}:
        # No answer at all, and the reason names a file or the folder.
        assert done.returncode in (1, 2) and "place/rules" in done.stderr, (context, done.stderr)
        return None
    judged = _judged(command, root, said, truth)
    left = said.get("left_out", {"files": [], "why": ""})
    assert left["files"] == sorted(_to_name(command, truth, judged, program)), (context, judged)
    # A person sees the same: on stderr, or in the text of explain and find, which prints the same words.
    assert all(f"{file} (" in left["why"] for file in left["files"]), context
    unread = said.get("unread_ids", {"files": []})["files"]
    modules = {file.replace(".py", ".wasm"): file for file, what in truth.items() if what in ("broken", "unsaid")}
    expected = [modules[file] for file in sorted(judged) if file in modules and command in ("find", "schema-change")]
    assert unread == [file for file in expected if _unread(root / file)], (context, judged)
    if command in ("judge", "report"):
        assert (f"Warning · {left['why']}" in done.stderr) == bool(left["files"]), context
    return done.stdout + done.stderr + (page.read_text() if page.exists() else "")


TABLE = list(combinations_with_replacement(KINDS, 2))


@pytest.mark.parametrize("part", range(4))
def test_every_file_is_judged_or_named(built: dict[str, tuple[str, bytes]], tmp_path: Path, part: int) -> None:
    answers: list[bool] = []

    def check(at: int) -> str:
        # Either of the two comes first in the folder.
        kinds = TABLE[at] if at % 2 else TABLE[at][::-1]
        root = tmp_path / str(at)
        truth = _place(root, kinds, built)
        wrong = ""
        for command in LINES:
            try:
                lox, rust = (
                    _check(root, command, program, truth, (program.name, command, kinds)) for program in (LOX, RUST)
                )
                answers.extend((lox is not None, rust is not None))
                has_python = any(file.endswith(".py") for file in truth)
                # Only lox-rs judges modules without their sources.
                only_one = rust is None or (lox is None and command == "judge")
                assert only_one or has_python or rust == lox, (command, kinds)
            except AssertionError as error:
                wrong += f"{error}\n"
        shutil.rmtree(root)
        return wrong

    with ThreadPoolExecutor(4) as pool:
        wrong = [text for text in pool.map(check, range(part, len(TABLE), 4 * SHARE)) if text]
    assert not wrong, "\n".join(wrong)
    # A program that refuses everything would pass too.
    assert sum(answers) > len(answers) / 4


@pytest.mark.parametrize("fault", ["file", "gone", "no right"])
def test_a_folder_that_cannot_be_read_is_no_empty_one(
    built: dict[str, tuple[str, bytes]], tmp_path: Path, fault: str
) -> None:
    _place(tmp_path, ("module", "module"), built)
    rules, run = tmp_path / "place/rules", list[str]()
    if fault == "no right":
        rules.chmod(0)
        if os.access(rules, os.R_OK):
            # Such as root. Without this right it is an owner like any other.
            if not shutil.which("setpriv"):
                pytest.skip("This user can read every folder.")
            rights = "-dac_override,-dac_read_search"
            run = ["setpriv", f"--bounding-set={rights}", f"--inh-caps={rights}"]
    else:
        shutil.rmtree(rules)
        if fault == "file":
            rules.write_text("")
        else:
            rules.symlink_to("nowhere")
    for command, line in LINES.items():
        said = []
        for program in (LOX, RUST):
            words = [*run, program, "--json", *line]
            done = subprocess.run(words, cwd=tmp_path, env=_env(), capture_output=True, text=True, timeout=100)
            assert done.returncode == 2 and "place/rules" in done.stderr, (command, program, done.stderr)
            said.append(done.stdout + done.stderr)
        assert said[0] == said[1], command
    rules.chmod(0o755, follow_symlinks=fault != "gone") if fault != "gone" else None


def test_the_text_names_them_too(built: dict[str, tuple[str, bytes]], tmp_path: Path) -> None:
    """As a person sees it: never a bare Pass, and the same words after a search."""
    for name, kinds, file, why in (
        ("one", ("typescript, module", "module"), "b.wasm", "bin.fill"),
        ("two", ("typescript, module", "rust"), "b.rs", "not compiled"),
        ("three", ("typescript, module", "broken source"), "b.py", "not loaded"),
    ):
        root = tmp_path / name
        _place(root, kinds, built)
        more = ["--rule", "chosen.wasm"] if name == "three" else []
        for program in (LOX, RUST):
            line = [program, *EXPLAIN, "--text", *more]
            said = subprocess.run(line, cwd=root, env=_env(), capture_output=True, text=True).stdout
            assert said.startswith("Pass") and said.count(f"Warning · Left out: place/rules/{file} ({why})") == 1
    root = tmp_path / "two"
    for word in ("Bin", "Slide"):
        lox, rust = (
            subprocess.run([program, "find", "place", word], cwd=root, env=_env(), capture_output=True, text=True)
            for program in (LOX, RUST)
        )
        assert lox.stdout == rust.stdout and "Left out: place/rules/b.rs (not compiled)" in lox.stdout


#: How Python can write the id bin.fill, with what stands above the rule.
SPELLINGS = {
    "double quotes": ('"bin.fill"', ""),
    "single quotes": ("'bin.fill'", ""),
    "three quotes": ("'''bin.fill'''", ""),
    "parts": ("('bin.' \"fill\")", ""),
    "by name": ("id='bin.fill'", ""),
    "constant": ("ID", "ID = 'bin.fill'\n"),
    "constant with a type": ("ID", "ID: str = 'bin.fill'\n"),
    "constant of another file": ("ID", "from place.names import ID\n"),
}
#: These do not build. That the module is the one of this source is plain all the same.
UNBUILT = {"below another line": ("'bin.fill'", "print('Hello')\n"), "above another body": ("'bin.fill'", "")}
#: What the compiler refuses to read, by what was done to the text. Ruff cleans the first ones for `lox judge`.
CLEANED = {
    "tabs": lambda text: text.replace(b"    ", b"\t"),
    "byte order mark": lambda text: b"\xef\xbb\xbf" + text,
    "form feed": lambda text: text.replace(b"\n@rule", b"\n\x0c\n@rule"),
    "u before the text": lambda text: text.replace(b'"bin.fill"', b'u"bin.fill"'),
    "semicolon": lambda text: text.replace(b"(bin.level)", b"(bin.level);"),
}
UNREAD = {
    "escape": lambda text: text.replace(b"bin.fill", b"bin\\x2efill"),
    "computed": lambda text: text.replace(b'"bin.fill"', b'".".join(["bin", "full"])'),
    "syntax error": lambda text: text + b"\n)\n",
    "not UTF-8": lambda text: text + b"# \xff\n",
    "cut off": lambda text: text[:100],
    "empty": lambda text: b"",
    # The module is an old build of a rule with a new name, and nobody can tell.
    "renamed": lambda text: text.replace(b"bin.fill", b"bin.wide").replace(b"    ", b"\t"),
}


def _unread(source: Path) -> bool:
    return core.rule_id(str(source)) is None


@pytest.mark.parametrize("fault", [*CLEANED, *UNREAD])
def test_an_id_that_nobody_can_read_refuses_nothing(
    built: dict[str, tuple[str, bytes]], tmp_path: Path, fault: str
) -> None:
    """A module is the one of the source with its name unless an id says otherwise. A warning says who was not read."""
    _place(tmp_path, ("source, module", "typescript, module"), built)
    rules = tmp_path / "place/rules"
    for file in rules.glob("b.*"):
        file.unlink()
    source = rules / "a.py"
    source.write_bytes((CLEANED | UNREAD)[fault](source.read_bytes()))
    unread = _unread(source)
    assert unread or core.rule_id(str(source)) == "bin.fill"
    for command in ("schema-change", "find"):
        for more in ([], ["--json"]):
            said = []
            for program in (LOX, RUST):
                line = [program, *LINES[command][:-1], *more]
                done = subprocess.run(line, cwd=tmp_path, env=_env(), capture_output=True, text=True, timeout=100)
                assert done.returncode == 0 and not done.stderr, (command, program, done.stderr)
                said.append(done.stdout)
            assert said[0] == said[1], command
            if more:
                assert json.loads(said[0]).get("unread_ids", {}).get("files", []) == ["place/rules/a.py"] * unread
            else:
                warnings = [line for line in said[0].splitlines() if line.startswith("Warning · ")]
                assert len(warnings) == unread and all("the id in place/rules/a.py." in line for line in warnings)
                assert said[0].count("a.py") == unread, said[0]
    if fault in CLEANED:
        line = [LOX, "--json", *LINES["judge"]]
        done = subprocess.run(line, cwd=tmp_path, env=_env(), capture_output=True, text=True, timeout=100)
        said = json.loads(done.stdout)
        assert done.returncode == 0 and [*said["builds"]] == ["bin.fill"] and "left_out" not in said, done.stderr


def test_fuzz_names_a_module_that_nobody_can_read(built: dict[str, tuple[str, bytes]], tmp_path: Path) -> None:
    """It searches the sources, so this rule would be missing without a word."""
    for at, (kind, file) in enumerate(
        (
            ("module gone", "b.wasm (cannot be read)"),
            ("module cut off", "b.wasm (no id)"),
            ("source, module cut off", ""),
        )
    ):
        root = tmp_path / str(at)
        _place(root, ("source", kind), {**built, "fill b": built["other b"]})
        line = [LOX, "fuzz", "place", "--cases", "2"]
        done = subprocess.run(line, cwd=root, env=_env(), capture_output=True, text=True, timeout=100)
        assert done.returncode == (2 if file else 0) and ("Building" in done.stderr) != bool(file), (kind, done.stderr)
        assert f"place/rules/{file}" in done.stderr


@pytest.mark.parametrize("spelling", [*SPELLINGS, *UNBUILT, "another id"])
def test_a_source_has_the_id_that_python_reads(
    built: dict[str, tuple[str, bytes]], tmp_path: Path, spelling: str
) -> None:
    """A module answers for the source beside it, however the source spells the id, and for no other rule."""
    _place(tmp_path, ("module", "module gone"), built)
    rules = tmp_path / "place/rules"
    (rules / "b.wasm").unlink()
    (tmp_path / "place/names.py").write_text("ID = 'bin.fill'\n")
    # The text of the old id proves nothing, in a comment or elsewhere.
    word, above = (SPELLINGS | UNBUILT).get(spelling, ('"bin.full"', '# It was "bin.fill" before.\n'))
    source = built["fill a"][0].replace('"bin.fill"', word).replace("\n@rule", f"{above}\n\n@rule")
    if spelling == "above another body":
        source = source.replace("    return ", "    with open('x') as x:\n        pass\n    return ")
    (rules / "a.py").write_text(source)
    for command in ("schema-change", "find"):
        said = []
        for program in (LOX, RUST):
            line = [program, *LINES[command][:-1]]
            done = subprocess.run(line, cwd=tmp_path, env=_env(), capture_output=True, text=True, timeout=100)
            said.append((done.returncode, done.stdout, done.stderr))
        assert said[0] == said[1], command
        status, out, err = said[0]
        if spelling == "another id":
            assert (status == 2) == (command == "schema-change") and "place/rules/a.py (bin.full)" in out + err
        else:
            assert status == 0 and "a.py" not in out + err, (command, out, err)
    if spelling in SPELLINGS:
        # And lox takes every spelling for a rule.
        (rules / "a.wasm").unlink()
        line = [LOX, "--json", *LINES["judge"]]
        done = subprocess.run(line, cwd=tmp_path, env=_env(), capture_output=True, text=True, timeout=100)
        assert done.returncode == 0 and [*json.loads(done.stdout)["builds"]] == ["bin.fill"], done.stderr


def test_schema_change_lists_before_it_builds(built: dict[str, tuple[str, bytes]], tmp_path: Path) -> None:
    """A build of a large folder takes minutes, and the list already has the answer."""
    _place(tmp_path, ("source", "typescript"), built)
    source = tmp_path / "place/rules/a.py"
    source.write_text(source.read_text().replace("bin.level", "bin.levels"))
    line = [LOX, *LINES["schema-change"]]
    done = subprocess.run(line, cwd=tmp_path, env=_env(), capture_output=True, text=True, timeout=100)
    assert done.returncode == 2 and "without place/rules/b.ts (not compiled)" in done.stderr
    assert "could not build" not in done.stderr
    (tmp_path / "place/rules/b.ts").unlink()
    done = subprocess.run(line, cwd=tmp_path, env=_env(), capture_output=True, text=True, timeout=100)
    assert done.returncode == 2 and "could not build place/rules/a.py" in done.stderr


def test_a_report_sets_aside_what_judge_does(built: dict[str, tuple[str, bytes]], tmp_path: Path) -> None:
    """The same exit code and the same words, and the report of judge fits the page."""
    for at, kind in enumerate(("broken source", "source gone", "source folder", "source")):
        root = tmp_path / str(at)
        _place(root, (kind, "other source"), built)
        said = []
        for command in ("judge", "report"):
            line = [LOX, "--json", *LINES[command]]
            done = subprocess.run(line, cwd=root, env=_env(), capture_output=True, text=True, timeout=100)
            said.append((done.returncode, json.loads(done.stdout)["stopped"]))
        assert said[0] == said[1] and said[0][0] == (4 if kind == "source" else 1), (kind, said)
        line = [LOX, *LINES["judge"][:-1], "--json"]
        (root / "run.json").write_text(
            subprocess.run(line, cwd=root, env=_env(), capture_output=True, text=True).stdout
        )
        line = [LOX, *LINES["report"], "--report", "run.json"]
        done = subprocess.run(line, cwd=root, env=_env(), capture_output=True, text=True, timeout=100)
        assert done.returncode == said[0][0], done.stderr
