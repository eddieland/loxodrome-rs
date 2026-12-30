"""A directory read can change an example without any edit inside the project."""

import json
from pathlib import Path

from tests.test_watch import PARK, RULE
from tests.test_watch_edits import _compare, _watch
from tests.test_watch_resources import _typescript


def test_external_listing(tmp_path: Path) -> None:
    root = tmp_path / "project"
    (root / PARK).mkdir(parents=True)
    source = RULE.with_suffix(".ts")
    rule = _typescript(root, "version.txt")
    with (root / "typescript/core.d.ts").open("a") as types:
        types.write("""
declare module "node:fs" {
  export function readdirSync(path: string, options: {withFileTypes: true}): {isSymbolicLink(): boolean}[];
  export function statSync(path: URL): {size: number};
}
""")
    outside = tmp_path / "flowers"
    outside.mkdir()
    target = tmp_path / "spacing.ts"
    target.write_text(
        'import { readdirSync, statSync } from "node:fs";\n'
        f"const beds = readdirSync({json.dumps(str(outside))}, {{withFileTypes: true}});\n"
        'const version = statSync(new URL("version.txt", import.meta.url));\n'
        "export const gap = beds.some(bed => bed.isSymbolicLink()) && version.size ? 0.8 : 0.2;\n"
    )
    helper = root / PARK / "spacing.ts"
    helper.unlink()
    helper.symlink_to(target)
    version = tmp_path / "version.txt"
    version.write_text("6")
    with _watch(root, source) as proc:
        _compare(root, proc, "start")
        (root / source).write_text(rule)
        assert not _compare(root, proc, "empty directory")[0]["judge"]["stopped"]
        bed = outside / "rose"
        bed.symlink_to(version)
        assert _compare(root, proc, "new link")[0]["judge"]["stopped"]
        bed.unlink()
        assert not _compare(root, proc, "removed link")[0]["judge"]["stopped"]
        # Only the alias sibling was checked. Do not silently substitute it for the real import.
        (root / PARK / "value.ts").write_text("export const value = 1;")
        (tmp_path / "value.ts").write_text("export const value = 2;")
        target.write_text('import "./value.ts";\n' + target.read_text())
        error = _compare(root, proc, "unchecked sibling")[0]["build"]["error"]
        assert "nobody looked at the types" in error and "value.ts" in error
    assert not (root / PARK / "kinds.ts").exists()
