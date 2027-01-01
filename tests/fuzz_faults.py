"""Mutate private park copies. Time lox itself, including startup, loading and shrinking, after source builds."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from loxodrome.rules import build
from loxodrome.rules.fuzz.builds import _module

PARK = Path("tests/park")
# Each substitution is applied exactly once, to a fresh copy.
FAULTS = [
    ("limit", "chute_run.py", '< setting("min_run_mm"', '<= setting("min_run_mm"'),
    ("reach", "post_room.py", "reach=meters(2.1), horizon=meters(2.1)", "reach=meters(2), horizon=meters(2)"),
    (
        "first neighbour",
        "post_room.py",
        "    return Measured.nothing()",
        "        break\n    return Measured.nothing()",
    ),
    (
        "unknown as none",
        "chute_run.py",
        "    return Measured(chute.geometry.height_at(chute.start()))",
        "    if chute.geometry.start().height_um() is None:\n        return Measured(mm(0))\n"
        "    return Measured(chute.geometry.height_at(chute.start()))",
    ),
    (
        "row order",
        "chute_steep.rs",
        "  let places:",
        "  // Mistake a zero row handle for a missing thing.\n"
        "  if loxodrome_rules::Thing::number(chute) == 0 { return loxodrome_rules::nothing(); }\n  let places:",
    ),
    (
        "unit",
        "post_near.py",
        "Measured(post.place().distance_to(frame))",
        'Measured(mm(post.place().distance_to(frame).count("m")))',
    ),
    ("exception", "net_tested.toml", '  { where = { age_group = "toddlers" }, min_weight_kg = 50 },\n', ""),
    (
        "state",
        "post_load.rs",
        "  Ok(measured(count))",
        "  use std::sync::atomic::{AtomicI64, Ordering};\n"
        "  static TOTAL: AtomicI64 = AtomicI64::new(0);\n"
        "  Ok(measured(TOTAL.fetch_add(count, Ordering::Relaxed) + count))",
    ),
    ("line end", "chute_run.py", "height_at(chute.end())", "height_at(chute.start())"),
    (
        "pair twice",
        "post_load.py",
        "            count += 1",
        "            count += 1\n            if frame.links_to(Frame.posts, post):\n                count += 1",
    ),
    ("literal", "post_clear.py", "mm(300)", "mm(299)"),
    (
        "stop after gap",
        "chute_crossings.py",
        "                _crossing(chute, other, at)",
        "                _crossing(chute, other, at)\n"
        "                if not other.geometry.knows_height(other.nearest(at)):\n"
        "                    return Measured.nothing()",
    ),
    (
        "worst crossing",
        "chute_crossings.py",
        "            for at in crossings(chute, other):\n                _crossing(chute, other, at)",
        """            worst: Place | None = None
            least = mm(0)
            for at in crossings(chute, other):
                foot = other.nearest(at)
                if not chute.geometry.knows_height(at) or not other.geometry.knows_height(foot):
                    _crossing(chute, other, at)
                    continue
                gap = abs(chute.geometry.height_at(at) - other.geometry.height_at(foot))
                if worst is None or gap < least:
                    least = gap
                    worst = at
            if worst is not None:
                _crossing(chute, other, worst)""",
    ),
    # A short declaration is rejected at load time. Plant the off-by-one
    # in the walk itself, leaving the promise to cover the full range.
    ("short horizon", "post_depth.py", "if depth == HORIZON:", "if depth == HORIZON - 1:"),
    ("both owners", "post_pair.py", "if post.precedes(other):", "if post.precedes(other) or other.precedes(post):"),
]


def rust(root: Path, name: str, output: Path) -> None:
    """Build a private one-rule crate with the normal schema stamp."""
    for path in ("build.rs", "say.rs", "rules.md"):
        shutil.copy(PARK / path, root / path)
    (root / "lib.rs").write_text(
        (PARK / "lib.rs").read_text().split("pub mod rules")[0]
        + f"pub mod rules {{ loxodrome_rules::rules!({name}); }}"
    )
    manifest = (PARK / "Cargo.toml").read_text().replace("../../", Path.cwd().as_posix() + "/")
    workspace = Path("Cargo.toml").read_text()
    package = workspace.split("[workspace.package]")[1].split("\n\n")[0]
    profiles = workspace.split("[profile.release]")[1]
    (root / "Cargo.toml").write_text(
        manifest + "\n[workspace]\n[workspace.package]" + package + "\n[profile.release]" + profiles
    )
    shutil.copy("Cargo.lock", root / "Cargo.lock")
    target = (root.parent / "cargo").resolve()
    env = dict(os.environ, CARGO_TARGET_DIR=str(target), RULE=name)
    said = root / "said.json"
    said.write_bytes(
        subprocess.check_output(["cargo", "run", "--offline", "-q", "--bin", "park-says", name], cwd=root, env=env)
    )
    subprocess.run(
        ["cargo", "build", "-q", "--offline", "--lib", "--profile", "rule", "--target", "wasm32-unknown-unknown"],
        cwd=root,
        env=env,
        check=True,
    )
    subprocess.run(
        [
            "cargo",
            "run",
            "-q",
            "--locked",
            "-p",
            "loxodrome-schema",
            "--",
            "finish",
            root / "schema.toml",
            said,
            root / "rules" / f"{name}.toml",
            target / "wasm32-unknown-unknown/rule/park.wasm",
            output,
        ],
        env=env,
        check=True,
    )


def plant(folder: Path, i: int) -> tuple[Path, Path]:
    """Return two built modules. A compilation error aborts the experiment."""
    _, filename, before, after = FAULTS[i]
    source = PARK / "rules" / filename
    name = source.stem
    root = folder / f"change{i}"
    (root / "rules").mkdir(parents=True)
    shutil.copy(PARK / "schema.toml", root)
    for file in [source.with_suffix(".toml"), source if source.suffix == ".rs" else source.with_suffix(".py")]:
        text = file.read_text()
        if file == source:
            assert text.count(before) == 1, before
            text = text.replace(before, after)
            if filename == "post_clear.py":
                # Restore the old hole in the examples on the private mutant.
                first = text.index('    Example(\n        "Just inside')
                last = text.index('    Example(\n        "The nearest')
                text = text[:first] + text[last:]
            if "frame.links_to" in after:
                text = text.replace("import Post, Slide", "import Frame, Post, Slide")
        text = text.replace("tests.park.kinds", ".".join(root.parts) + ".kinds")
        (root / "rules" / file.name).write_text(text)
    bad = root / "rules" / f"{name}.wasm"
    good = root / "rules/clean.wasm"
    if source.suffix == ".rs":
        rust(root, name, bad)
        shutil.copy(source, root / "rules" / source.name)
        rust(root, name, good)
    else:
        assert not build._compile(root, bad.with_suffix(".py"), root / name, bad, True)
        good.write_bytes(_module(source.with_suffix(".py")))
    return bad, good


def run(module: Path, reference: Path | None, label: str, mutant: bool) -> str:
    """Time the same stream for a change and its control."""
    args = [
        sys.executable,
        "-m",
        "loxodrome.rules.command",
        "fuzz",
        str(module),
        "--json",
        "--seed",
        "1",
    ]
    if label == "literal":
        # Isolate the literal change. Both copies have the same id-sensitive tie,
        # exercised separately by test_rename_still_checks_every_verdict.
        args.extend(["--skip", "ids", "--cases", "256"])
    if reference:
        args.extend(["--against", str(reference)])
    result = subprocess.run(args, text=True, capture_output=True)
    assert result.returncode in (0, 1), result.stdout + result.stderr
    answer = json.loads(result.stdout)["rules"][0]
    failure = answer.get("failure", {})
    if mutant and not reference and label == "unknown as none":
        assert failure["check"] == "omit" and failure["proposed_gap"] and failure["minimal"]
        assert set(failure["keys"]) <= set(failure["actual"]["passed"])
        assert "no_verdict(" in failure["example"] and "missing_height" in failure["example"]
    if mutant and not reference and label == "worst crossing":
        [note] = answer["advice"]
        assert not failure and note["check"] == "omit" and "example" not in note
        assert note["keys"] and note["before"] != note["after"]
        return "advice"
    if label == "literal" and mutant:
        if reference:
            assert failure["check"] == "against" and len(failure["differences"]) == 2
            assert len(failure["map"]["post"]) == 2 and "0.2995" in failure["example"]
        else:
            assert not failure and answer["cases"] == 256
            site = next(v for v in answer["literals"]["numbers"] if v["count"] == 299)
            assert site["line"] == 29 and 300 in site["accepted"]
            assert any(300 in s["alternatives"] and "0.2995" in s["example"] for s in site["suggestions"])
            return "untouched"
    if mutant and reference and label in ("stop after gap", "worst crossing", "short horizon", "both owners"):
        assert failure["check"] == "against" and failure["index"] == 0
        assert failure["minimal"] and failure["example"]
        actual, expected = failure["actual"], failure["expected"]
        if label == "stop after gap":
            assert any(g["reason"] == "missing_height" for g in actual["gaps"])
            assert not actual["findings"] and expected["findings"]
        elif label == "worst crossing":
            assert len(actual["findings"]) == 1 and len(expected["findings"]) == 2
            assert len({f["key"].split("#")[0] for f in expected["findings"]}) == 1
        elif label == "short horizon":
            readings = [side["findings"][0] for side in (actual, expected)]
            assert [(r["bound"], r["measured"]) for r in readings] == [("lower", 3), ("lower", 4)]
        else:
            assert len(actual["findings"]) == 2 and len(expected["findings"]) == 1
    if mutant and not reference and label == "both owners":
        assert failure["check"] == "selected" and failure["selected"] and failure["keys"]
    return str(failure.get("check", ""))


def main() -> None:
    """Count a kill only when a clean control passes and the mutant has a witness."""
    Path("target").mkdir(exist_ok=True)
    with TemporaryDirectory(dir="target", prefix="fuzz_") as temp:
        folder = Path(temp).resolve().relative_to(Path.cwd())
        pairs = [plant(folder, i) for i in range(len(FAULTS))]
        for against in [True, False]:
            found = 0
            warned = 0
            advised = 0
            elapsed = 0.0
            for (label, file, _, _), (bad, good) in zip(FAULTS, pairs):
                assert not run(good, good if against else None, label, False), file
                start = perf_counter()
                failed = run(bad, good if against else None, label, True)
                seconds = perf_counter() - start
                found += bool(failed and failed not in ("untouched", "advice"))
                warned += failed == "untouched"
                advised += failed == "advice"
                elapsed += seconds
                print(f"{label:18s} {failed or 'miss':10s} {seconds:.3f} s", flush=True)
            print(
                f"{'with' if against else 'without'} --against    {found}/{len(FAULTS)}   {elapsed:.3f} s"
                f"   {advised} omit advisories   {warned} example gaps",
                flush=True,
            )


if __name__ == "__main__":
    main()
