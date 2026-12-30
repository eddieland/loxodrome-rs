"""Compare each old file with itself. Keep repeated findings and gaps."""

import json
import sys
from pathlib import Path
from typing import Any

SETS = ["121e973", "76193ee", "5a7da93", "b90bac5", "94f80f0", "8eed8a8"]


def read(folder: Path) -> dict[str, Any]:
    """Index the full native reports by source filename."""
    path = folder / "out/results.jsonl"
    if not path.exists() and (folder / "out/schema.error").exists():
        return {}
    results = {Path(r["module"]).stem: r for r in map(json.loads, path.read_text().splitlines())}
    built = {m.stem for m in path.parent.glob("*.wasm")}
    assert results.keys() == built, f"Incomplete results for {folder}"
    return results


def verdict(report: dict[str, Any], passes: bool) -> list[str]:
    """Ignore wording, build metadata and schema findings shared by all rules."""
    values = []
    for tag, part in [("active", report), ("trial", report["tried"])]:
        for finding in part["findings"]:
            if not finding["rule"].startswith("schema."):
                values.append(
                    (
                        tag,
                        "finding",
                        finding["key"],
                        finding["subjects"],
                        finding["measured"],
                        finding["unit"],
                        finding["severity"],
                        finding["limit"],
                        finding.get("bound"),
                        finding["at"],
                        finding.get("no_place"),
                        finding["shown"],
                    )
                )
        for gap in part["gaps"]:
            values.append((tag, "gap", gap["key"], gap["subjects"], gap["reason"], gap.get("about"), gap.get("cause")))
        values.append((tag, "absent", part["not_in_data"]))
        if passes:
            values.append((tag, "passed", sorted(part["passed"])))
        for stop in part["stopped"]:
            values.append((tag, "stopped", stop["rule"]))
    return sorted(json.dumps(v, sort_keys=True) for v in values)


def main(root: Path) -> None:
    """Report new failures separately from deliberate failures."""
    for rev in SETS:
        before = read(root / rev)
        after = read(root / f"now-{rev}")
        original = {p.name for p in (root / rev / "tests/park/rules").glob("*") if p.suffix in (".py", ".ts", ".rs")}
        assert original - before.keys() == {"slide_early.ts"}, f"Check the original build of {rev}"
        original_failures = sorted(k for k, row in before.items() if row["examples"] != {"Ok": []})
        print(rev, "examples already failing:", ", ".join(original_failures))
        if not after:
            print(rev, "schema refused before compilation")
        for suffix in ("py", "ts", "rs"):
            names = [f.name for f in (root / rev / "tests/park/rules").glob(f"*.{suffix}")]
            compiled = passed = same = complete = probe = 0
            for name in sorted(names):
                if name not in before:
                    print(name, "did not build originally")
                if name not in after:
                    if after:
                        print(name, "does not build now")
                    continue
                compiled += 1
                old, new = before[name], after[name]
                if new["examples"] == {"Ok": []}:
                    passed += 1
                else:
                    why = new["examples"]
                    print(name, "example", "old failure" if old["examples"] != {"Ok": []} else str(why)[:180])
                passes = "passed" in old["probe"]
                if verdict(old["probe"], passes) == verdict(new["probe"], passes):
                    probe += 1
                else:
                    print(name, "changed on dangling.json")
                assert old["maps"].keys() == new["maps"].keys()
                changed = [
                    m
                    for m, r in old["maps"].items()
                    if verdict(r, "passed" in r) != verdict(new["maps"][m], "passed" in r)
                ]
                if changed:
                    print(name, "changed", *changed)
                else:
                    same += 1
                    stopped = [m for m, r in new["maps"].items() if r["stopped"] or r["tried"]["stopped"]]
                    if stopped:
                        print(name, "also stopped originally on", *stopped)
                    else:
                        complete += 1
            print(
                suffix,
                "files, built, examples, same, same without stops, same on probe",
                len(names),
                compiled,
                passed,
                same,
                complete,
                probe,
            )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
