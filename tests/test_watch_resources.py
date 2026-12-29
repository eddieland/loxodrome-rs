"""A missing resource in the private build can turn a failed example into a pass."""

import json
import os
import shutil
from pathlib import Path

import pytest

from tests.test_watch import MAP, PARK, RULE
from tests.test_watch_edits import _answer, _watch


def _python(root: Path, reader: str, resource: str) -> str:
    (root / PARK / "__init__.py").touch()
    folder = "files(__package__)" if reader == "resources" else "Path(__file__).parent"
    read = 'open(data, encoding="utf-8").read()' if reader == "open" else 'data.read_text(encoding="utf-8")'
    check = {"glob": 'data in data.parent.glob("*.txt")', "access": "os.access(data, os.R_OK)"}.get(
        reader, "data.is_file()"
    )
    (root / PARK / "spacing.py").write_text(
        "import os\nfrom importlib.resources import files\nfrom pathlib import Path\n\n"
        f'data = {folder}.joinpath("{resource}")\n'
        f"GAP = float({read}) if {check} else 0.2\n"
    )
    return "from tests.park.spacing import GAP\n" + RULE.read_text().replace("0.2, 0", "GAP, 0")


def _typescript(root: Path, resource: str) -> str:
    if not Path("node_modules/typescript").is_dir():
        pytest.skip("install the locked TypeScript checker")
    shutil.copytree("typescript", root / "typescript")
    shutil.copyfile("tsconfig.json", root / "tsconfig.json")
    (root / "node_modules").symlink_to(Path("node_modules").resolve())
    with (root / "typescript/core.d.ts").open("a") as types:
        types.write("""
interface ImportMeta { url: string }
declare class URL { constructor(path: string, base: string) }
declare module "node:fs" { export function readFileSync(path: URL, encoding: "utf8"): string; }
""")
    (root / PARK / "spacing.ts").write_text(
        'import { readFileSync } from "node:fs";\n'
        "function spacing() {\n"
        f'  try {{ return Number(readFileSync(new URL("{resource}", import.meta.url), "utf8")); }}\n'
        "  catch { return 0.2; }\n"
        "}\n"
        "export const gap = spacing();\n"
    )
    rule = RULE.with_suffix(".ts").read_text().replace("import ", 'import { gap } from "../spacing.ts";\nimport ', 1)
    return rule.replace('post("Q", 0.2)', 'post("Q", gap)').replace("[0.2, 0]", "[gap, 0]")


@pytest.mark.parametrize(
    ("reader", "resource"),
    [
        ("open", "version.txt"),
        ("resources", "version.txt"),
        ("glob", "version.txt"),
        ("access", "version.txt"),
        ("pathlib", "../distances/version.txt"),
        ("typescript", "version.txt"),
        ("typescript", "../distances/version.txt"),
    ],
)
def test_example_reads_a_file_relative_to_its_helper(tmp_path: Path, reader: str, resource: str) -> None:
    data = tmp_path / PARK / resource
    data.parent.mkdir(parents=True)
    data.write_text("0.8")
    source = RULE.with_suffix(".ts") if reader == "typescript" else RULE
    changed = _typescript(tmp_path, resource) if reader == "typescript" else _python(tmp_path, reader, resource)
    with _watch(tmp_path, source) as proc:

        def check(stopped: bool) -> None:
            # A fresh --once shares the private builder, so check the expected
            # example directly. Only 0.2 m is within the 300 mm post search.
            result = json.loads(_answer(proc))
            assert "error" not in result["build"], result["build"]
            assert bool(result["examples"]["Two posts in one place"]) == stopped
            assert bool(result["judge"]["stopped"]) == stopped
            assert any(f["rule"] == "post.clear" for f in result["judge"]["findings"]) != stopped

        check(False)
        (tmp_path / source).write_text(changed)
        check(True)
        (tmp_path / MAP).write_bytes(MAP.read_bytes() + b" ")
        check(True)
        data.unlink()
        check(False)
        data.write_text("0.8")
        check(True)
        stamp = data.stat()
        replacement = tmp_path / "next"
        replacement.write_text("0.2")
        os.utime(replacement, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        replacement.replace(data)
        check(False)


@pytest.mark.parametrize("reader", ["python", "typescript"])
def test_linked_helper_reads_beside_its_target(tmp_path: Path, reader: str) -> None:
    root = tmp_path / "project"
    (root / PARK).mkdir(parents=True)
    if reader == "python":
        source = RULE
        changed = _python(root, "pathlib", "version.txt")
        helper = root / PARK / "spacing.py"
        helper.write_text(helper.read_text().replace("Path(__file__).parent", "Path(__file__).resolve().parent"))
    else:
        source = RULE.with_suffix(".ts")
        changed = _typescript(root, "version.txt")
        helper = root / PARK / "spacing.ts"
    target = root / "plants" / helper.name
    target.parent.mkdir()
    helper.rename(target)
    helper.symlink_to(os.path.relpath(target, helper.parent))
    data = target.with_name("version.txt")
    data.write_text("0.8")
    with _watch(root, source) as proc:
        _answer(proc)
        (root / source).write_text(changed)
        assert json.loads(_answer(proc))["judge"]["stopped"]
        data.write_text("0.2")
        assert not json.loads(_answer(proc))["judge"]["stopped"]


def test_data_write_cannot_follow_a_link_into_the_checkout(tmp_path: Path) -> None:
    data = tmp_path / PARK / "distances/version.txt"
    data.parent.mkdir(parents=True)
    changed = _python(tmp_path, "pathlib", "distances/version.txt")
    data.write_text("0.8")
    helper = tmp_path / PARK / "spacing.py"
    helper.write_text(helper.read_text() + 'REWRITTEN = data.write_text("0.4")\n')
    with _watch(tmp_path, RULE) as proc:
        _answer(proc)
        (tmp_path / RULE).write_text(changed)
        assert json.loads(_answer(proc))["judge"]["stopped"]
        assert data.read_text() == "0.8"


@pytest.mark.parametrize("reader", ["python", "resolve", "parents", "typescript"])
def test_resource_above_the_checkout(tmp_path: Path, reader: str) -> None:
    root = tmp_path / "project"
    (root / PARK).mkdir(parents=True)
    name = "../../../flowers/version.txt"
    data = tmp_path / "flowers/version.txt"
    data.parent.mkdir()
    data.write_text("0.8")
    if reader != "typescript":
        source = RULE
        changed = _python(root, "pathlib", name)
        helper = root / PARK / "spacing.py"
        path = f'Path(__file__).parent.joinpath("{name}")'
        if reader == "resolve":
            path += ".resolve()"
        if reader == "parents":
            path = 'Path(__file__).parents[3] / "flowers/version.txt"'
        helper.write_text(
            f"from pathlib import Path\ntry:\n    data = {path}\n"
            "    GAP = float(data.read_text()) if data.is_file() else 0.2\nexcept Exception:\n    GAP = 0.2\n"
        )
    else:
        source = RULE.with_suffix(".ts")
        changed = _typescript(root, name)
    with _watch(root, source) as proc:
        _answer(proc)
        (root / source).write_text(changed)
        result = json.loads(_answer(proc))
        if reader != "typescript":
            assert "flowers/version.txt" in result["build"]["error"] and "judge" not in result
        else:
            assert result["judge"]["stopped"]
            data.write_text("0.2")
            assert not json.loads(_answer(proc))["judge"]["stopped"]
