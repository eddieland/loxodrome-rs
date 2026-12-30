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
        assert "cannot write" in json.loads(_answer(proc))["build"]["error"]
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
            f"from pathlib import Path\ndata = {path}\nGAP = float(data.read_text()) if data.is_file() else 0.2\n"
        )
    else:
        source = RULE.with_suffix(".ts")
        changed = _typescript(root, name)
    with _watch(root, source) as proc:
        _answer(proc)
        (root / source).write_text(changed)
        result = json.loads(_answer(proc))
        assert result["judge"]["stopped"]
        data.write_text("0.2")
        assert not json.loads(_answer(proc))["judge"]["stopped"]


def test_scan_sees_the_actual_link_and_listings_outside_the_pack(
    tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "project"
    outside = tmp_path / "garden"
    outside.mkdir()
    link = root / PARK / "bed"
    with _watch(root, RULE) as proc:
        _answer(proc)
        (root / PARK / "spacing.py").write_text(
            "import os\nfrom pathlib import Path\n"
            'linked = any(item.name == "bed" and item.is_symlink() for item in os.scandir(Path(__file__).parent))\n'
            f'GAP = 0.8 if linked and "rose" in os.listdir({str(outside)!r}) else 0.2\n'
        )
        (root / RULE).write_text("from tests.park.spacing import GAP\n" + RULE.read_text().replace("0.2, 0", "GAP, 0"))

        def stopped() -> bool:
            return bool(json.loads(_answer(proc))["judge"]["stopped"])

        assert not stopped()
        link.symlink_to("schema.toml")
        (outside / "rose").touch()
        assert stopped()
        (outside / "rose").unlink()
        assert not stopped()
        (outside / "rose").touch()
        assert stopped()
        link.unlink()
        link.write_bytes((root / PARK / "schema.toml").read_bytes())
        assert not stopped()
    assert capfd.readouterr().err.count("build reuse off") == 1


@pytest.mark.parametrize("edit", [("EXAMPLES =", "EXAMPLES: str ="), ("mm(300)", 'mm("300")')])
def test_validator_rejects_the_same_rule_as_judge(tmp_path: Path, edit: tuple[str, str]) -> None:
    from tests.test_watch import full

    with _watch(tmp_path, RULE) as proc:
        assert json.loads(_answer(proc))["judge"]["findings"]
        invalid = RULE.read_text().replace(*edit)
        (tmp_path / RULE).write_text(invalid)
        failed = json.loads(_answer(proc))
        assert "error" in failed["build"] and "judge" not in failed
        assert (tmp_path / RULE).read_text() == invalid
        (tmp_path / RULE).write_text(RULE.read_text())
        assert json.loads(_answer(proc))["judge"]["findings"]
    (tmp_path / RULE).write_text(invalid)
    assert full(tmp_path)["stopped"][0]["why"] in failed["build"]["error"]


@pytest.mark.parametrize("relative", ["", "types"])
def test_a_local_type_stub_invalidates_a_good_build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, relative: str
) -> None:
    if relative:
        monkeypatch.setenv("MYPYPATH", relative)
        (tmp_path / relative / PARK).mkdir(parents=True)
    with _watch(tmp_path, RULE) as proc:
        assert json.loads(_answer(proc))["judge"]["findings"]
        stub = tmp_path / relative / PARK / "kinds.pyi"
        stub.write_text("class Post: pass\n")
        assert 'has no attribute "Frame"' in json.loads(_answer(proc))["build"]["error"]
        stub.unlink()
        assert json.loads(_answer(proc))["judge"]["findings"]


def test_directory_sees_generated_kinds_and_respects_a_local_edit(tmp_path: Path) -> None:
    kinds = tmp_path / PARK / "kinds.py"
    with _watch(tmp_path, RULE) as proc:
        _answer(proc)
        (tmp_path / PARK / "spacing.py").write_text(
            "import os\nfrom pathlib import Path\n"
            'GAP = 0.8 if "kinds.py" in os.listdir(Path(__file__).parent) else 0.2\n'
        )
        (tmp_path / RULE).write_text(
            "from tests.park.spacing import GAP\n" + RULE.read_text().replace("0.2, 0", "GAP, 0")
        )
        assert json.loads(_answer(proc))["judge"]["stopped"]
        kinds.write_text("# local edit\n")
        assert "differs from the schema" in json.loads(_answer(proc))["build"]["error"]
        assert kinds.read_text() == "# local edit\n"
