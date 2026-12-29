"""Review measurements without executing a rule, changing sources or building a module."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from loxodrome.rules import core
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.load import printed


def run(path: Path, machine: bool, fail: bool) -> int:
    """Review all implementations, even when several share a settings file."""
    errors: dict[str, str] = {}
    try:
        files = _files(path)
    except (SchemaError, OSError) as error:
        errors[str(path)] = str(error)
        files = []
    scripts = [f for f in files if f.suffix == ".ts"]
    trees: dict[Path, dict[str, Any]] = {}
    if scripts:
        try:
            trees = _trees(scripts)
        except (SchemaError, OSError, ValueError) as error:
            errors[str(scripts[0].parent)] = str(error)
    found: list[dict[str, Any]] = []
    silenced: list[dict[str, Any]] = []
    seen: set[tuple[str, int, str]] = set()
    checked = 0
    for file in files:
        if file.suffix == ".ts" and file not in trees:
            continue
        try:
            source = file.read_text(encoding="utf-8")
            data = source
            if file in trees:
                tree = trees[file]
                if "error" in tree:
                    raise ValueError(tree["error"])
                data = json.dumps(tree)
            beside = file.with_suffix(".toml")
            settings = beside.read_text(encoding="utf-8") if beside.is_file() else ""
            advice = json.loads(core.lint_rule(file.suffix[1:], data, settings))
            checked += 1
        except (OSError, ValueError) as error:
            errors[str(file)] = str(error)
            continue
        code_lines = source.split("\n")
        for item in advice:
            code, line = item["code"], item["line"]
            at, lines = (beside, settings.split("\n")) if code == "L003" else (file, code_lines)
            item["file"] = str(at)
            key = (str(at), line, code)
            if key in seen:
                continue
            seen.add(key)
            marker = "//" if at.suffix in (".rs", ".ts") else "#"
            comment = lines[line - 1].partition(marker)[2]
            reason = re.fullmatch(rf"\s*lox: allow {code}\s+--\s*(\S.*)", comment)
            if reason:
                silenced.append(dict(item, reason=reason[1].strip()))
            else:
                found.append(item)
    if machine:
        report = dict(checked=checked, findings=found, silenced=len(silenced), allowed=silenced, errors=errors)
        print(json.dumps(report))
    else:
        for item in found:
            print(f"{item['file']}:{item['line']} {item['code']} {item['message']} {item['fix']}")
        for name, why in errors.items():
            print(f"{name}: {why}", file=sys.stderr)
        print(f"{checked} checked, {len(found)} findings, {len(silenced)} silenced, {len(errors)} errors")
    return 2 if errors else int(fail and bool(found))


def _files(path: Path) -> list[Path]:
    extensions = (".py", ".ts", ".rs")
    if path.is_file() and path.suffix in extensions:
        return [path]
    folder = path / "rules" if (path / "rules").is_dir() else path
    files = sorted(f for f in folder.glob("*") if f.suffix in extensions and f.name != "__init__.py" and f.is_file())
    if not files:
        raise SchemaError(f"Give a .py, .ts or .rs rule or a folder of rules, got {path}")
    return files


def _trees(files: list[Path]) -> dict[Path, dict[str, Any]]:
    # One TypeScript program for the whole batch. Keep generated kinds and
    # project files private, including when the author has a stale kinds.ts.
    if not Path("typescript/lint-tree.mjs").is_file() or not Path("node_modules/typescript").is_dir():
        raise SchemaError("For TypeScript use a Loxodrome checkout with npm ci.")
    folder = files[0].parent.parent
    schema = folder / "schema.toml"
    layout = json.loads(printed("layout", schema))
    with TemporaryDirectory() as work:
        root = Path(work)
        (root / "rules").mkdir()
        for file in [*folder.glob("*.ts"), *files]:
            if file != folder / "kinds.ts":
                shutil.copyfile(file, root / file.relative_to(folder))
        (root / "kinds.ts").write_text(printed("typescript", schema), encoding="utf-8")
        result = subprocess.run(
            ["node", "typescript/lint-tree.mjs", root],
            input=json.dumps(dict(layout=layout, rules=[f.name for f in files])),
            capture_output=True,
            encoding="utf-8",
        )
        if result.returncode:
            raise SchemaError(result.stderr.strip() or "TypeScript reader stopped")
        return dict(zip(files, map(json.loads, result.stdout.splitlines()), strict=True))
