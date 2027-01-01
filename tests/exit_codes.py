"""Print how the exit codes of `lox` differ from those of an older one, for docs/command.md.

    uv venv target/old && uv pip install --python target/old 'loxodrome==0.2.0'
    uv run --no-sync python -m tests.exit_codes target/old/bin/lox

Each folder has one file of each kind in rules/, alone or beside a good rule, which passes. With `--all` also print the
codes that are the same.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.test_rust_left import LOX, MAP, RULE, _env

COMMANDS = {
    "judge": "judge place --map map.json",
    "report": "report place --map map.json --out page.html --time now",
    "check": "check place",
    "compile": "compile place --out out",
    "try": "try place --map map.json",
    "profile": "profile place --map map.json",
    "fuzz": "fuzz place --cases 2",
    "find": "find place --any Bin",
    "schema-change": "schema-change place new.toml",
    "explain": "explain bin.fill/B place --map map.json",
}
Put = Callable[[Path, dict[str, tuple[str, bytes]]], object]


def _closed(ending: str) -> Put:
    def put(rules: Path, built: dict[str, tuple[str, bytes]]) -> None:
        file = rules / f"b.{ending}"
        file.write_bytes(built["other"][1] if ending == "wasm" else built["other"][0].encode())
        file.chmod(0)

    return put


def _text(name: str, text: str) -> Put:
    return lambda rules, _: (rules / name).write_text(text)


def _folder(name: str) -> Put:
    return lambda rules, _: (rules / name).mkdir()


def _gone(name: str) -> Put:
    return lambda rules, _: (rules / name).symlink_to("nowhere")


#: What lies in rules/.
KINDS: dict[str, Put] = {
    "a good rule with another id": lambda rules, built: (rules / "b.py").write_text(built["other"][0]),
    "a second rule with the id": lambda rules, built: (rules / "b.py").write_text(built["fill"][0]),
    "`.py`, a link to nothing": _gone("b.py"),
    "`.py`, a folder": _folder("b.py"),
    "`.py` without the right to read it": _closed("py"),
    "`.py`, empty": _text("b.py", ""),
    "`.py` with a syntax error": lambda rules, built: (rules / "b.py").write_text(built["other"][0] + "\n)\n"),
    "`.py` that the checks refuse": lambda rules, built: (rules / "b.py").write_text(
        built["other"][0].replace("bin.level", "bin.levels")
    ),
    "`.py` that does not load": lambda rules, built: (rules / "b.py").write_text(
        built["other"][0] + "\n\n_NONE = [0][len(EXAMPLES)]\n"
    ),
    "`.ts`, not compiled": _text("b.ts", ""),
    "`.ts`, a link to nothing": _gone("b.ts"),
    "`.ts`, a folder": _folder("b.ts"),
    "`.ts` without the right to read it": _closed("ts"),
    "`.wasm` with another id": lambda rules, built: (rules / "b.wasm").write_bytes(built["other"][1]),
    "`.wasm` with the id, as from before a new name": lambda rules, built: (rules / "b.wasm").write_bytes(
        built["fill"][1]
    ),
    "`.wasm`, empty or cut off": _text("b.wasm", ""),
    "`.wasm`, a link to nothing": _gone("b.wasm"),
    "`.wasm`, a folder": _folder("b.wasm"),
    "`.wasm` without the right to read it": _closed("wasm"),
    "nobody may read `rules/`": lambda rules, _: rules.chmod(0),
}
#: Only for a source.
OWN = "Beside its own `b.wasm`"
#: What lies beside it.
BESIDE: dict[str, Put] = {
    "Beside a good `z.py`": lambda rules, built: (rules / "z.py").write_text(built["good"][0]),
    "Beside a good `z.wasm`": lambda rules, built: (rules / "z.wasm").write_bytes(built["good"][1]),
    OWN: lambda rules, built: (rules / "b.wasm").write_bytes(built["other"][1]),
    "Alone": lambda rules, built: None,
}


def _run(program: Path, line: str, folder: Path) -> subprocess.CompletedProcess[str]:
    words = [str(program), *line.split()]
    if os.geteuid() == 0:
        # An owner like any other, who cannot read everything.
        rights = "-dac_override,-dac_read_search"
        words = ["setpriv", f"--bounding-set={rights}", f"--inh-caps={rights}", *words]
    env = {**_env(), "LOX_PYTHON": "off"}
    return subprocess.run(words, cwd=folder, env=env, capture_output=True, text=True, timeout=300)


def _built(folder: Path) -> dict[str, tuple[str, bytes]]:
    use = folder / "place"
    use.mkdir()
    subprocess.run([LOX, "init"], cwd=use, check=True, capture_output=True)
    (use / "rules/bin_fill.py").unlink()
    built = {"schema": ((use / "schema.toml").read_text(), b"")}
    for name, id, limit in (("good", "fill", 900), ("fill", "fill", 890), ("other", "other", 900)):
        text = RULE.replace("ID", id).replace("LIMIT", str(limit))
        (use / f"rules/{name}.py").write_text(text)
        assert not _run(LOX, f"compile place/rules/{name}.py --out {name}.wasm", folder).returncode
        built[name] = text, (folder / f"{name}.wasm").read_bytes()
    return built


def codes(
    programs: list[Path], work: Path, keys: list[tuple[str, str, str]] | None = None
) -> dict[tuple[str, str, str], tuple[int, ...]]:
    """The exit code of each program, by what lies there, what beside it and the command."""
    (work / "built").mkdir()
    built = _built(work / "built")

    def code(key: tuple[str, str, str], program: Path) -> int:
        kind, beside, command = key
        with TemporaryDirectory(dir=work) as name:
            folder = Path(name)
            rules = folder / "place/rules"
            rules.mkdir(parents=True)
            (folder / "map.json").write_text(MAP)
            for schema in ("new.toml", "place/schema.toml"):
                (folder / schema).write_text(built["schema"][0])
            BESIDE[beside](rules, built)
            KINDS[kind](rules, built)
            done = _run(program, COMMANDS[command], folder)
            assert "Traceback" not in done.stderr, (key, done.stderr)
            rules.chmod(0o755)
            return done.returncode

    keys = keys or [
        key for key in product(KINDS, BESIDE, COMMANDS) if key[1] != OWN or not key[0].startswith("`.wasm`")
    ]
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        found = list(pool.map(lambda job: code(*job), product(keys, programs)))
    return {key: tuple(found[at * len(programs) :][: len(programs)]) for at, key in enumerate(keys)}


def table(found: dict[tuple[str, str, str], tuple[int, ...]], *, everything: bool = False) -> str:
    """One row for kinds that changed alike, with the commands that changed alike side by side."""
    rows: dict[tuple[str, ...], list[str]] = {}
    for kind in KINDS:
        cells = []
        for beside in BESIDE:
            ways: dict[str, list[str]] = {}
            for command in COMMANDS:
                was, *now = found.get((kind, beside, command), (0,))
                if everything or any(one != was for one in now):
                    ways.setdefault(" → ".join(map(str, [was, *now])), []).append(f"`{command}`")
            cells.append(", ".join(f"{' '.join(names)} {way}" for way, names in ways.items()))
        if any(cells):
            rows.setdefault(tuple(cells), []).append(kind)
    lines = [" | ".join(["| In `rules/`", *BESIDE]) + " |", "| --- " * (len(BESIDE) + 1) + "|"]
    lines += [" | ".join(["| " + "<br>".join(kinds), *cells]) + " |" for cells, kinds in rows.items()]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    given = [Path(shutil.which(name) or name).absolute() for name in sys.argv[1:] if not name.startswith("-")]
    with TemporaryDirectory() as folder:
        print(table(codes([*given[:1], LOX, *given[1:]], Path(folder)), everything="--all" in sys.argv), end="")
