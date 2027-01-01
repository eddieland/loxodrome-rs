"""Small random folders and lines for both commands: `lox` and `lox-rs`.

A folder can hold links to nothing, names that sort in an unusual way, rules
that share an id and files that only look like rules. Both commands have to
read the same files in the same order. `LOX_FOLDERS=500` runs more of them.
"""

import json
import os
import random
import re
import subprocess
import sys
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

LOX = Path(sys.executable).with_name("lox")
RUST = Path("target/debug/lox-rs").resolve()
COUNT = int(os.environ.get("LOX_FOLDERS", "24"))

RULE = '''from loxodrome.rules import AtMost, Example, Length, Measured, draw, fails, mm, rule

from place.kinds import Bin


@rule("bin.ID", version=1, severity="warning", TRIALlimit=AtMost("max_level_mm", Length, value=MOST, range=(1, 900), why="Try it."))
def bin_ID(bin: Bin) -> Measured:
    """Is the bin deep?"""
    return Measured(bin.level)


EXAMPLES = [
    Example("Low", [draw(Bin, "A", [(0, 0)], level=mm(5))]),
    Example("Deep", [draw(Bin, "A", [(0, 0)], level=mm(890))], fails("A", mm(890), at=(0, 0))),
]
'''
STEMS = ("a", "a-b", "a_b", "a.1", "b", "bin_fill", ".c", "x__init__", "B")
MAPS = {
    "low": '{"crs":"OGC:CRS84","units":{"bin":{"level":"mm"}},"bin":[{"id":"A","geometry":[0,0],"level":10,"open_top":false}]}',
    "deep": '{"crs":"OGC:CRS84","units":{"bin":{"level":"mm"}},"bin":[{"id":"A","geometry":[0,0],"level":850,"open_top":false}]}',
    "unknown": '{"crs":"OGC:CRS84","units":{"bin":{"level":"mm"}},"bin":[{"id":"A","geometry":[0,0]}]}',
    "broken": "{",
}


def _run(program: Path, folder: Path, line: list[str]) -> subprocess.CompletedProcess[bytes]:
    hidden = ("CLAUDECODE", "CODEX_THREAD_ID", "GEMINI_CLI", "LOX_OUTPUT", "OPENCODE", "PYTHONUNBUFFERED")
    env = {name: value for name, value in os.environ.items() if name not in hidden}
    return subprocess.run([program, *line], cwd=folder, env=env, capture_output=True, timeout=100)


@pytest.fixture(scope="module", autouse=True)
def cache(tmp_path_factory: pytest.TempPathFactory) -> Iterator[None]:
    """Both commands share the cache of compiled modules."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("LOX_PYTHON", "off")
        patch.setenv("LOX_MODULE_CACHE", str(tmp_path_factory.mktemp("code") / "modules"))
        yield


@pytest.fixture(scope="module")
def rules(tmp_path_factory: pytest.TempPathFactory) -> dict[tuple[str, str], tuple[str, bytes]]:
    """Source and module by id and by whether the rule is on trial or strict."""
    assert RUST.is_file(), "Run make cli-bin first"
    found = {}
    for kind, trial, most in (("plain", "", 800), ("trial", "trial=True, ", 800), ("low", "", 900 - 1)):
        folder = tmp_path_factory.mktemp(kind)
        (folder / "place").mkdir()
        assert _run(LOX, folder / "place", ["init"]).returncode == 0
        (folder / "place/rules/bin_fill.py").unlink()
        for name in ("one", "two"):
            text = RULE.replace("ID", name).replace("TRIAL", trial).replace("MOST", str(most))
            if kind == "low":
                text = text.replace("mm(890)", "mm(900)")
            (folder / f"place/rules/{name}.py").write_text(text)
        done = _run(LOX, folder, ["compile", "place", "--out", "built"])
        assert done.returncode == 0, done.stderr
        for name in ("one", "two"):
            source = (folder / f"place/rules/{name}.py").read_text()
            found[name, kind] = source, (folder / f"built/{name}.wasm").read_bytes()
        found["schema", ""] = (folder / "place/schema.toml").read_text(), (folder / "built/schema.json").read_bytes()
    return found


def _put(path: Path, what: str, content: str | bytes = "") -> None:
    """A file, a folder of that name, or a link to it or to nothing."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = content.encode() if isinstance(content, str) else content
    if what == "folder":
        path.mkdir()
    elif what == "nothing":
        path.symlink_to("nowhere")
    elif what == "link":
        aside = path.parent.parent / "aside" / path.name
        aside.parent.mkdir(exist_ok=True)
        aside.write_bytes(data)
        path.symlink_to(aside)
    else:
        path.write_bytes(data)


def _maps(rnd: random.Random, use: Path) -> None:
    places = [use / "data" / f"{stem}.json" for stem in (*STEMS, "0")]
    places += [use / "data/a.JSON", use / "data/a.json.txt", use.parent / "data" / f"{use.name}.json"]
    for path in rnd.sample(places, rnd.choice((0, 1, 1, 2, 2, 3))):
        what = rnd.choice(("file", "file", "file", "file", "link", "nothing", "folder"))
        _put(path, what, MAPS[rnd.choice(("low", "low", "deep", "deep", "unknown", "broken"))])


def _same(text: bytes) -> str:
    """Remove what tells sources from modules."""
    said = re.sub(rb"Ruff may rewrite (?:[^\n]*\.py|\d+ files) to format it and apply lint fixes[^\n]*\n", b"", text)
    # The fixture compiles them under other names, which are a part of the module.
    said = re.sub(rb'"module": ?"[0-9a-f]{16}"', b'"module"', said)
    said = re.sub(rb',\s*"source": ?"[0-9a-f]{16}"(?=\s*\})', b"", said)
    return re.sub(rb"(?:target/try/)?(place/)(?:rules/)?([^/\s\"]+)\.(?:py|wasm)\b", rb"\1\2", said).decode()


def _both(python: Path, other: Path, line: list[str], context: object, alike: bool = True) -> tuple[int, int]:
    with ThreadPoolExecutor(2) as pool:
        runs = pool.map(_run, (LOX, RUST), (python, other), (line, line))
        lox, rust = runs
    if lox.returncode == rust.returncode and alike:
        assert _same(rust.stdout) == _same(lox.stdout), (line, context)
        assert _same(rust.stderr) == _same(lox.stderr), (line, context)
    return lox.returncode, rust.returncode


@pytest.mark.parametrize("seed", range(COUNT))
def test_judge_reads_the_same_folder(
    rules: dict[tuple[str, str], tuple[str, bytes]], tmp_path: Path, seed: int
) -> None:
    """Python judges the sources and Rust the modules built from them."""
    rnd = random.Random(seed)
    sides = (tmp_path / "python", tmp_path / "rust")
    # Python cannot import the others.
    named = rnd.sample([stem for stem in STEMS if "." not in stem], rnd.choice((1, 1, 2, 2, 3)))
    chosen = [(stem, rnd.choice(("one", "two")), rnd.choice(("plain", "low", "trial"))) for stem in named]
    # Such a file has no module, so nothing but its source can stand for it.
    fault = rnd.choice(("", "", "", "", "broken", "nothing"))
    state = rnd.getrandbits(32)
    for side in sides:
        use = side / "place"
        _put(use / "schema.toml", "file", rules["schema", ""][0])
        for stem, name, kind in chosen:
            source, module = rules[name, kind]
            _put(
                use / f"rules/{stem}{'.py' if side is sides[0] else '.wasm'}",
                "file",
                source if side is sides[0] else module,
            )
        if fault:
            _put(use / "rules/fault__init__.py", "nothing" if fault == "nothing" else "file", "def (")
        _put(use / "rules/__init__.py", "file")
        _maps(random.Random(state), use)
    options = rnd.choice(
        ([], ["--json"], ["--text"], ["--record-passes"], ["--keep", "run.lox"], ["--json", "--keep", "run.lox"])
    )
    line = [*rnd.choice(([], ["--json"])), "judge", "place", *options]
    python, other = _both(*sides, line, chosen, not fault)
    if fault:
        # It has to be compiled first. Python sets it aside.
        assert other == 2 and python in (1, 2, 3), (line, chosen, fault)
    else:
        assert python == other, (line, chosen)


@pytest.mark.parametrize("seed", range(COUNT))
def test_both_read_the_same_modules(rules: dict[tuple[str, str], tuple[str, bytes]], tmp_path: Path, seed: int) -> None:
    """All but judge read modules in Python too, so the folder is the same one."""
    rnd = random.Random(seed)
    sides = (tmp_path / "python", tmp_path / "rust")
    named = rnd.sample(STEMS, rnd.choice((1, 1, 2, 2, 3)))
    chosen = [(stem, rnd.choice(("one", "two")), rnd.choice(("plain", "low", "trial"))) for stem in named]
    is_flat, is_missing = rnd.random() < 0.3, rnd.random() < 0.2
    state = rnd.getrandbits(32)
    for side in sides:
        use = side / "place"
        _put(use / ("schema.json" if is_flat else "schema.toml"), "file", rules["schema", ""][is_flat])
        for stem, name, kind in chosen:
            _put(use / ("." if is_flat else "rules") / f"{stem}.wasm", "file", rules[name, kind][1])
        if is_missing:
            _put(use / ("." if is_flat else "rules") / "missing.wasm", "nothing")
        _put(use / "map.json", "file", MAPS["deep"])
        _maps(random.Random(state), use)
    out = ["--time", "now", "--out", "page.html"]
    lines = [["find", "place", "Bin"], ["find", "place", "--words", "deep", "--json"]]
    if not is_flat:
        lines += [
            ["report", "place", "--map", "place/map.json", *out],
            ["explain", f"bin.{rnd.choice(('one', 'two'))}/A", "place", *rnd.choice(([], ["--map", "place/map.json"]))],
            ["schema-change", "place", "place", "--json"],
        ]
    for line in rnd.sample(lines, 2):
        python, other = _both(*sides, line, (chosen, is_flat))
        assert python == other, (line, chosen)
        if is_missing and line[0] != "explain":
            # Nobody can read one of the rules. A report sets it aside as judge does, the others answer for the whole folder.
            assert python == (1 if line[0] == "report" else 2), (line, chosen)
        pages = [side / "page.html" for side in sides]
        if line[0] == "report" and python == other and pages[0].exists():
            assert pages[0].read_bytes() == pages[1].read_bytes(), (line, chosen)


@pytest.mark.parametrize("seed", range(COUNT))
def test_explain_takes_the_rules_of_judge(
    rules: dict[tuple[str, str], tuple[str, bytes]], tmp_path: Path, seed: int
) -> None:
    """Sources, their modules and left over ones. The answer is worked out here, not read from either program."""
    rnd = random.Random(seed)
    use = tmp_path / "place"
    _put(use / "schema.toml", "file", rules["schema", ""][0])
    _put(use / "map.json", "file", MAPS["deep"])
    # What judge takes: the id, and the kind of rule if something can run it.
    taken: list[tuple[str, str, str]] = []
    # The id of each file, if anything can tell.
    ids: dict[str, str] = {}
    left: list[tuple[str, str, str]] = []
    unread: set[str] = set()
    is_source = False
    is_python = False
    for stem in ("a", "bin_one", "z"):
        found: dict[str, tuple[str, str]] = {}
        for ending in rnd.choice(
            ("", "", "wasm", "wasm", "ts", "rs", "ts wasm", "ts wasm", "rs wasm", "py", "py wasm", "rs ts wasm")
        ).split():
            name, kind = rnd.choice(("one", "one", "two")), rnd.choice(("plain", "low"))
            found[ending] = name, kind
            source, module = rules[name, kind]
            foreign = f'rule({{ id: "bin.{name}" }})'
            data = {"wasm": module, "py": source}.get(ending, foreign)
            what = "file"
            if ending == "wasm" and rnd.random() < 0.25:
                # It says no id. A Python rule beside it does not need it.
                data, found[ending] = module[: rnd.randrange(300)], ("", "")
            elif ending != "wasm" and rnd.random() < 0.25:
                what = rnd.choice(("nothing", "folder"))
            elif ending == "py" and rnd.random() < 0.3:
                what, data = "broken", "raise SystemExit(0)\n" + re.sub(r'rule\(\s*("[^"]+")', r"rule(str(\1)", source)
            if ending == "py" and what != "file":
                found[ending] = "", ""
                what = "file" if what == "broken" else what
            _put(use / "rules" / f"{stem}.{ending}", what, data)
            unread.update({f"place/rules/{stem}.{ending}"} if what != "file" else ())
        if "py" in found:
            is_python = True
            taken += [(*found["py"], stem)] if found["py"][0] else []
        elif "rs" in found or "ts" in found:
            is_source = True
            taken += [(*found["wasm"], stem)] if found.get("wasm", ("", ""))[0] else []
        elif "wasm" in found:
            left.append((*found["wasm"], stem))
        for ending, (name, _) in found.items():
            # Nobody can read Rust or TypeScript, but its own module says what it is.
            is_foreign = ending in ("rs", "ts")
            ids[f"place/rules/{stem}.{ending}"] = found.get("wasm", ("", ""))[0] if is_foreign else name
    if not is_source and not is_python:
        taken = [one for one in left if one[0]]
    same = [kind for name, kind, _ in taken if name == "one"]
    # Another file with this id did not give the answer.
    answers = {f"place/rules/{stem}" for name, _, stem in taken if name == "one"}
    context = sorted(file.name for file in (use / "rules").glob("*"))
    if len(same) > 1 or not ids:
        expected = 2, None
    else:
        expected = 0, {"plain": "finding", "low": "pass"}.get(same[0] if same else "", "unknown_rule")
    unseen = sorted(
        file
        for file, name in ids.items()
        if not name or file in unread or (name == "one" and file.rpartition(".")[0] not in answers)
    )
    line = ["explain", "bin.one/A", "place", "--map", "place/map.json", "--json"]
    for program in (LOX, RUST):
        done = _run(program, tmp_path, line)
        if program is RUST and is_python:
            assert done.returncode == 2, context
            continue
        result = json.loads(done.stdout) if not done.returncode else {}
        status = result.get("status")
        if result:
            assert result.get("left_out", {}).get("files", []) == unseen, (program, context)
        assert (done.returncode, status) == expected, (program, context, done.stderr)
        assert (b"is not clear because" in done.stderr) == (len(same) > 1), (program, context)


JUDGE = "--map=low.json|--map low.json|--map deep.json|--ma low.json|--m low.json|--map|--map none.json|--jobs 1|--jobs 2|--jobs -1|--jobs x|--j 2|--js|--te|--rec|--json|--text|--packed|--limit 1|--limit x|--full|--offset -1|--spill .|--keep run.lox|--profile none.toml|place"
OTHERS = {
    "judge": JUDGE,
    "report": "place|--map low.json|--m low.json|--out page.html|--time now|--t now|--dry-run|--rec|--token x|--json",
    "explain": "bin.one/A|place|--map deep.json|--ma deep.json|--json|--js|--text|--rule none.wasm|--r x|--limit 1",
    "replay": "none.lox|--jobs -1|--j 2|--packed|--spill .|--json",
    "layout": "place|none|--json|--text",
    "schema-change": "place|place|--json|--js|--limit 1|--full",
    "find": "place|Bin|--words deep|--any Bin|--only Bin|--unused|--js|--limit 1|--word x|--without Bin",
    "help": "judge|x|help|--json",
    "--help": "judge|x",
    "--version": "x|--json",
}
ANY = "--help|--h|--he|-h|--bad|--bad=1|-x|-1|x|--"


def test_lines_end_alike(rules: dict[tuple[str, str], tuple[str, bytes]], tmp_path: Path) -> None:
    """The same exit code and the same choice between help, a result and none."""
    rnd = random.Random(1)
    sides = (tmp_path / "python", tmp_path / "rust")
    for side in sides:
        _put(side / "place/schema.toml", "file", rules["schema", ""][0])
        for name, text in MAPS.items():
            _put(side / f"{name}.json", "file", text)
        source, module = rules["one", "plain"]
        _put(
            side / f"place/rules/one{'.py' if side is sides[0] else '.wasm'}",
            "file",
            source if side is sides[0] else module,
        )
    assert _run(LOX, sides[0], ["judge", "place", "--map", "low.json"]).returncode == 0

    def differs(line: list[str]) -> str:
        said = [_run(program, folder, line) for program, folder in zip((LOX, RUST), sides, strict=True)]
        ends = [
            (
                one.returncode,
                b"sage: " in one.stdout or b"Run map checks" in one.stdout,
                bool(one.stdout),
                bool(one.stderr),
            )
            for one in said
        ]
        # Ruff tells what it may rewrite.
        return "" if [end[:3] for end in ends] == [ends[0][:3]] * 2 and ends[0][3] >= ends[1][3] else f"{line}: {ends}"

    lines = [
        # str keeps the type checker from taking them for literals.
        str(line).split()
        for line in (
            "judge --m low.json place",
            "judge --map low.json --jobs 1 --jobs 2 place",
            "--json judge --help --bad",
            "judge --bad --help",
            "judge place x --help",
            "judge --m x --help",
            "judge --help --m x",
            "judge --limit x --help",
            "judge --te --json --map low.json place",
            "--he judge",
            "help --help",
            "help help",
            "--version x",
            "--json judge --map low.json --jobs -1 place",
        )
    ]
    for _ in range(COUNT * 5):
        name = rnd.choice((*OTHERS, "judge", "judge"))
        words = " ".join(rnd.choices(f"{OTHERS[name]}|{ANY}".split("|"), k=rnd.randint(0, 4)))
        place = ["place"] if name in ("judge", "report") and rnd.random() < 0.7 else []
        lines.append([*rnd.choice(([], ["--json"], ["--text"])), name, *place, *words.split()])
    compare: Callable[[list[str]], str] = differs
    with ThreadPoolExecutor(3) as pool:
        assert not [found for found in pool.map(compare, lines) if found]
