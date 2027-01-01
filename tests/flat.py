"""Each host opens a flat schema when it is built with the feature flat-maps. `make test-flat` builds and runs them.

The reader of rows still refuses every flat map. Its refusal shows that a host got past the schema.
"""

import json
import subprocess
from pathlib import Path

import pytest

BUILT = Path("target/flat").resolve()
LOX = Path("target/flat-venv/bin/lox").resolve()
READER = "Flat coordinate systems are not built yet"
MAP = {"crs": {"flat": "mower", "origin": "round-42/001715"}, "post": [{"id": "A", "steps": 3}]}
SCHEMA = """name = "lawn"
version = 1
crs = { flat = "mower", resolution = "1 mm" }

[kind.Post]
about = "It stands in the lawn."

[kind.Post.steps]
about = "Steps on it."
holds = "whole number"
"""
RULE = '''from kinds import Post

from loxodrome.rules import AtMost, Example, Result, check, draw, fails, limit, rule


@rule("post.steps", version=1, severity="error")
def post_steps(post: Post, most: AtMost[int] = limit(2, why="Nobody climbs it")) -> Result:
    """A post has few steps."""
    return check(post.steps <= most)


EXAMPLES = [
    Example("Two", [draw(Post, "A", steps=2)]),
    Example("Three", [draw(Post, "A", steps=3)], fails("A", 3)),
]
'''


@pytest.fixture
def lawn(tmp_path: Path) -> Path:
    (tmp_path / "rules").mkdir()
    (tmp_path / "rules/post_steps.py").write_text(RULE)
    (tmp_path / "schema.toml").write_text(SCHEMA)
    (tmp_path / "map.json").write_text(json.dumps(MAP))
    _run(tmp_path, LOX, "compile", "rules/post_steps.py", "--out", "post_steps.wasm")
    return tmp_path


def _run(folder: Path, *command: str | Path, status: int = 0) -> str:
    done = subprocess.run(command, cwd=folder, text=True, capture_output=True)
    said = done.stdout + done.stderr
    assert done.returncode == status, (command, said)
    return said


def test_the_native_host_and_the_profiler_open_a_flat_schema(lawn: Path) -> None:
    files = ("schema.json", "map.json", "post_steps.wasm")
    assert READER in _run(lawn, BUILT / "debug/lox-judge", *files, status=3)
    assert READER in _run(lawn, BUILT / "debug/lox-profile", *files, status=1)


def test_the_python_extension_opens_a_flat_schema(lawn: Path) -> None:
    assert READER in _run(lawn, LOX, "judge", ".", "--map", "map.json", status=3)


def test_the_engine_of_the_page_opens_a_flat_schema(lawn: Path) -> None:
    script = """
      import { readFileSync } from "node:fs";
      const [core, engine, layout, rows] = process.argv.slice(1);
      const { loadCore } = await import(core);
      const { call } = await loadCore(readFileSync(engine));
      console.log(call("open_map", readFileSync(layout, "utf8"), 0));
      console.log(call("edit", readFileSync(rows, "utf8"), 0));
    """
    wasm = BUILT / "wasm32-unknown-unknown/small/loxodrome_engine.wasm"
    core = Path("page/core.mjs").resolve().as_uri()
    said = _run(lawn, "node", "--input-type=module", "-e", script, core, wasm, "schema.json", "map.json")
    opened, edited = map(json.loads, said.splitlines())
    assert opened == [True, 0]
    assert not edited[0] and READER in edited[1]


def test_describe_types_and_json_schema_still_refuse_it(lawn: Path) -> None:
    for command in ("describe", "types", "json-schema"):
        assert 'the flat frame "mower"' in _run(lawn, LOX, command, ".", status=2)
