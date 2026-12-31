"""Build without formatting and check every frozen implementation against the same answers."""

import difflib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from loxodrome.rules import core
from loxodrome.rules.load import Use

FOLDER = Path("tests/frozen")
OUT = Path("target/frozen")


def check_details(finding: dict[str, Any], rows: dict[str, Any]) -> None:
    """Check the band and extra positions independently of the compact answer files."""
    rule = finding["rule"]
    # The only crossing in the maps is on an unstaffed chute. Its upper end is shared.headroom_mm.
    upper = {"name": "room_mm", "value": 3000, "where": {}} if rule == "chute.band" else None
    assert finding["limit"].get("upper") == upper, finding

    def geometry(kind: str, subject: str) -> Any:
        return next(row["geometry"] for row in rows[kind] if row["id"] == subject)

    shown = {}
    if rule == "post.near":
        frame, post = finding["subjects"]
        # The slide is horizontal. Each post lies between its ends in longitude.
        start, end = geometry("slide", frame)
        lon, _ = geometry("post", post)
        assert start[1] == end[1] and start[0] <= lon <= end[0]
        shown["near"] = {"lon_ndeg": lon, "lat_ndeg": start[1]}
    elif rule in ("post.pair", "post.room"):
        first, second = finding["subjects"]
        label, post = ("other", second) if rule == "post.pair" else ("post", first)
        lon, lat = geometry("post", post)
        shown[label] = {"lon_ndeg": lon, "lat_ndeg": lat}
    assert finding.get("shown", {}) == shown, finding


def answers(report: dict[str, Any], rows: dict[str, Any]) -> dict[str, Any]:
    assert not report["problems"], report["problems"]
    out = {}
    for name, part in [("active", report), ("trial", report["tried"])]:
        assert not part["stopped"], part["stopped"]
        for finding in part["findings"]:
            check_details(finding, rows)
        out[name] = {
            "findings": sorted(
                [
                    f["rule"],
                    f["key"],
                    f["subjects"],
                    f["measured"],
                    f["unit"],
                    f["limit"]["value"],
                    f["severity"],
                    f["at"]["lon_ndeg"],
                    f["at"]["lat_ndeg"],
                ]
                for f in part["findings"]
            ),
            "gaps": sorted([g["rule"], g["key"], g["subjects"], g["reason"], g["about"]] for g in part["gaps"]),
            "passed": sorted(part["passed"]),
            "not_in_data": part["not_in_data"],
        }
    return out


def commands() -> None:
    # Source commands can format files. Run them on byte-for-byte copies.
    with TemporaryDirectory() as where:
        root = Path(where)
        rules = root / FOLDER / "rules"
        rules.mkdir(parents=True)
        source = FOLDER / "rules/frame_sheet.py"
        settings = source.with_suffix(".toml")
        for path in [source, settings, FOLDER / "schema.toml"]:
            shutil.copyfile(path, root / path)

        def lox(status: int, *args: str | Path) -> str:
            result = subprocess.run(
                [sys.executable, "-m", "loxodrome.rules.command", *args], cwd=root, capture_output=True, text=True
            )
            assert result.returncode == status, (args, result.stdout, result.stderr)
            return result.stdout

        lox(0, "check", FOLDER)
        lox(0, "compile", source, "--out", "out/sheet.wasm")
        assert (root / "out/sheet.wasm").is_file() and (root / "out/schema.json").is_file()
        lox(0, "try", source)
        assert (root / source).read_bytes() == source.read_bytes()

        judge = ("judge", FOLDER, "--json", "--map")
        complete = (FOLDER / "data/complete.json").resolve()
        unknown = (FOLDER / "data/unknown.json").resolve()
        assert not json.loads(lox(0, *judge, complete))["findings"]
        assert json.loads(lox(4, *judge, unknown))["findings"]
        lox(2, *judge, "absent.json")
        (root / "invalid.json").write_text("{")
        assert json.loads(lox(3, *judge, "invalid.json"))["problems"][0]["fatal"]
        # Break a limit in the disposable copy. A stopped rule takes precedence over findings.
        (root / settings).write_text(settings.read_text().replace("blank_at = 0", "blank_at = 1"))
        assert json.loads(lox(1, *judge, unknown))["stopped"]


def same_bytes() -> None:
    """Neither the version of the crates nor the build folder may change a module.

    A Python rule remembers the digest of the measurements and is refused beside others.
    """
    measures = Path("tests/park/measures/park-measures.wasm")
    built = [measures, *sorted(OUT.glob("*.rs.wasm"))]
    assert len(built) == 13
    for module in built:
        assert b"kinds.rs" not in module.read_bytes(), f"{module} names Cargo's build folder"
    with TemporaryDirectory() as where:
        root = Path(where)
        for file in subprocess.check_output(["git", "ls-files", "-z"], text=True).split("\0")[:-1]:
            if Path(file).is_file():
                (root / file).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(file, root / file)
        env = {key: value for key, value in os.environ.items() if not key.startswith("MAKE")}
        one = OUT / "chute_band.rs.wasm"  # It reads a required drawing.
        for command in (
            [sys.executable, ".github/scripts/version.py", "set", "9.8.7"],
            ["make", "-s", "measures"],
            ["make", "-s", "foreign-plain", f"rule={FOLDER}/rules/chute_band.rs", "profiling=.", "profiled=other"],
        ):
            subprocess.run(command, cwd=root, env=env, check=True)
        assert (root / measures).read_bytes() == measures.read_bytes()
        assert (root / "other.plain.wasm").read_bytes() == one.read_bytes()
    print("Another version in another folder gives the same bytes")


def main() -> None:
    use = Use(FOLDER)
    schema = OUT / "schema.json"
    schema.write_text(use.schema.layout)
    for rule in use.rules:
        said = OUT / f"{rule.file.name}.json"
        said.write_text(rule.said(use.schema))
        module = OUT / f"{rule.file.name}.wasm"
        if core.command("compile", [str(rule.file), str(said), str(module), str(rule.times)]):
            raise SystemExit(f"Cannot compile {rule.file}")
    names = sorted(f.stem for f in (FOLDER / "rules").glob("*.toml"))
    assert len(names) == 12
    maps = sorted((FOLDER / "data").glob("*.json"))
    assert len(maps) == 3
    for lang in ("py", "ts", "rs"):
        assert sorted(f.stem for f in (FOLDER / "rules").glob(f"*.{lang}")) == names
        modules = [str(OUT / f"{name}.{lang}.wasm") for name in names]
        for rows in maps:
            # The native judge runs the module's own examples first. Any mismatch stops that rule.
            report = json.loads(core.judge_files([str(schema), str(rows), *modules], {}, True))
            if rows.name == "missing.json":
                # The absent post table also affects post.pair, which is on trial.
                missing = report.get("missing_tables")
                assert missing == {"post": ["post.load", "post.pair", "post.room"]}, missing
                causes = [(g["key"], g["cause"]) for g in report["gaps"] if "cause" in g]
                assert causes == [("chute.ends/C", "schema.missing_target/C@into")], causes
            got = answers(report, json.loads(rows.read_text()))
            expected = FOLDER / "expected" / rows.name
            want = json.loads(expected.read_text())
            if got != want:
                delta = difflib.unified_diff(
                    json.dumps(want, sort_keys=True, indent=2).splitlines(True),
                    json.dumps(got, sort_keys=True, indent=2).splitlines(True),
                    str(expected),
                    f"{lang} on {rows}",
                )
                raise SystemExit("".join(delta))
            print(f"{len(names)} {lang} rules passed their examples and {rows}")


if __name__ == "__main__":
    main()
    commands()
    same_bytes()
