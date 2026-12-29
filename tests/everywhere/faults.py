"""Change one source expression at a time in a disposable copy. Only a semantic difference counts."""

import argparse
import json
import os
import shutil
import subprocess
import time
from math import ceil
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from typing import NamedTuple

VALUES = "compiler/src/check/values.rs"
MATH = "compiler/src/helpers.rs"
JUDGE = "engine/src/judge.rs"
SESSION = "engine/src/session.rs"
ROWS = "engine/src/rows.rs"


class Fault(NamedTuple):
    name: str
    path: str
    before: str
    after: str


# Keep the operand stack valid, even for a wrong answer. Reversing the
# operands of AND/OR preserves the truth table when both values are known.
FAULTS = [
    Fault(
        "read before guard",
        VALUES,
        "for part in parts {\n          let (yes, no) = self.truth",
        "for part in parts.iter().rev() {\n          let (yes, no) = self.truth",
    ),
    Fault("truncate floor division", MATH, "W::I32And,\n    W::I64ExtendI32U,\n    W::I64Sub,", "W::I32And, W::Drop,"),
    Fault(
        "let remainder follow dividend sign",
        MATH,
        "W::I32And,\n    W::Select,\n    W::I64Add,",
        "W::I32And, W::Select, W::Drop,",
    ),
    Fault(
        "wrap integer product on overflow",
        MATH,
        "W::I64Ne,\n    W::End,\n  ];\n  ops.extend(or_fault());",
        "W::I64Ne, W::End, ]; ops.extend([W::Drop, get(3)]);",
    ),
    Fault(
        "continue past break",
        "compiler/src/check.rs",
        "if matches!(statement.kind, Do::Break) { end } else { next }",
        "if false { end } else { next }",
    ),
    Fault(
        "start loop at one",
        "compiler/src/check/loops.rs",
        "Op::W(W::I64Const(0)),\n      set(counter),",
        "Op::W(W::I64Const(1)), set(counter),",
    ),
    Fault(
        "follow links backwards",
        "compiler/src/code.rs",
        'get(8),\n    word("link_at"),',
        'get(6), int(1), W::I32Sub, get(8), W::I32Sub, word("link_at"),',
    ),
    Fault(
        "forget the unit of a literal",
        "compiler/src/check/calls.rs",
        ".map(|count| whole(count * factor))",
        ".map(whole)",
    ),
    Fault("multiply when dividing quantities", VALUES, "_ => W::F64Div,", "_ => W::F64Mul,"),
    Fault(
        "misidentify a missing value",
        VALUES,
        'self.miss("missing_value", ABOUT_PROPERTY',
        'self.miss("missing_link", ABOUT_PROPERTY',
    ),
    Fault("drop a gap", JUDGE, "self.gaps.push(gap);", 'if reason != "missing_value" { self.gaps.push(gap); }'),
    Fault(
        "lose first cause",
        JUDGE,
        'if let Some(cause) = cause {\n      gap["cause"] = cause.into();',
        "if cause.is_some() {",
    ),
    Fault(
        "blame the column instead of its target",
        JUDGE,
        "if thing == judged { one.name.clone()",
        "if judged >= 0 { one.name.clone()",
    ),
    Fault("reverse subject order", JUDGE, "let subjects = named.iter().map", "let subjects = named.iter().rev().map"),
    Fault(
        "forget a dependency",
        JUDGE,
        "reads.extend(session.touched());",
        "reads.extend(session.touched().iter().skip(1));",
    ),
    Fault(
        "reverse distance ties",
        "engine/src/session/geometry.rs",
        "map.id(one.1).cmp(map.id(other.1))",
        "map.id(other.1).cmp(map.id(one.1))",
    ),
    Fault("read null as unknown", SESSION, "TEXT_EMPTY => -2,", "TEXT_EMPTY => -1,"),
    Fault("round before converting units", ROWS, "whole(count * factor)", "whole(count) * factor"),
    Fault("round positive halves down", ROWS, "count - near >= 0.5", "count - near > 0.5"),
    Fault(
        "round exact readings",
        JUDGE,
        "let value = if exact {\n        raw",
        "let value = if exact {\n        crate::rows::whole(raw / unit.factor) * unit.factor",
    ),
    Fault(
        "drop passing readings",
        JUDGE,
        "if !pass_readings.is_empty()",
        "if matches!(output, Output::Example) && !pass_readings.is_empty()",
    ),
    Fault(
        "fail on equality",
        "engine/src/judge/verdict.rs",
        "distance > 0. || self.break_at",
        "distance >= 0. || self.break_at",
    ),
    Fault("drop initial emission", JUDGE, "for one in pending {", "for one in pending.into_iter().skip(1) {"),
    Fault(
        "publish emissions despite later gap",
        JUDGE,
        "with(session::Session::take_emissions);\n    if rule.blocked()",
        "for one in with(session::Session::take_emissions) { rule.finish_emission(one)?; }\n    if rule.blocked()",
    ),
    Fault("accept duplicate emissions", SESSION, "if !fresh {", "if !fresh && target.station.is_some() {"),
]


# Independently proposed edits. The generated comparisons must find each
# without the fixed replays or the rule's own examples.
LOOPS = "compiler/src/check/loops.rs"
REVIEW = [
    Fault(
        "start sum at one",
        LOOPS,
        "out.push(Op::W(W::I64Const(0)));\n        Type::Int",
        "out.push(Op::W(W::I64Const(1)));\n        Type::Int",
    ),
    Fault(
        "reject the exact conversion boundary",
        "compiler/src/check.rs",
        "Op::W(W::I64Const(2 * EXACT)),\n      Op::W(W::I64GtU)",
        "Op::W(W::I64Const(2 * EXACT)),\n      Op::W(W::I64GeU)",
    ),
    Fault("allow equality for less than", VALUES, '(Type::Int, "<") => W::I64LtS', '(Type::Int, "<") => W::I64LeS'),
    Fault(
        "leave after one iteration",
        LOOPS,
        "set(counter),\n      Op::W(W::Br(0)),",
        "set(counter),\n      Op::W(W::Br(1)),",
    ),
    Fault(
        "deduplicate gaps across judgements",
        JUDGE,
        "!self.gaps[self.gap_start..].contains(&gap)",
        "!self.gaps.contains(&gap)",
    ),
    Fault("negate latitude", JUDGE, '"lat_ndeg": lat as i64', '"lat_ndeg": -lat as i64'),
    Fault("require more links than the minimum", JUDGE, "if count >= at_least {", "if count > at_least {"),
    Fault(
        "reverse distances", "engine/src/session/geometry.rs", ".total_cmp(&other.0)", ".total_cmp(&other.0).reverse()"
    ),
    Fault("convert units twice", ROWS, "whole(count * factor)", "whole(count * factor * factor)"),
    Fault("leave the hash unescaped", JUDGE, """.replace('#', "%23")""", ""),
]


def build(root: Path, crate: str) -> Path:
    args = ["cargo", "build", "--offline", "--locked", "-q", "-p", f"loxodrome-{crate}"]
    target = root / "target"
    env = {**os.environ, "CARGO_TARGET_DIR": str(target)}
    if crate == "engine":
        # Keep the same panic and arithmetic settings. Avoid whole-program
        # optimization on every edit. Verify the unmodified build first.
        env.update(
            CARGO_PROFILE_SMALL_LTO="off",
            CARGO_PROFILE_SMALL_OPT_LEVEL="1",
            CARGO_PROFILE_SMALL_CODEGEN_UNITS="16",
            CARGO_PROFILE_SMALL_INCREMENTAL="true",
        )
        args.extend(["--target", "wasm32-unknown-unknown", "--profile", "small", "--lib"])
        path = target / "wasm32-unknown-unknown/small/loxodrome_engine.wasm"
    else:
        path = target / "debug/lox-compile"
    subprocess.run(args, cwd=root, env=env, check=True, timeout=600)
    return path


def compare(root: Path, seed: int, count: int, *, built: bool, mutant: str = "") -> str | None:
    summary = root / "run.json"
    summary.unlink(missing_ok=True)
    args = ["node", "tests/everywhere/run.mjs", "--seed", str(seed), "--count", str(count), "--json", str(summary)]
    if built:
        args.append("--built")
    result = subprocess.run(args, capture_output=True, text=True, timeout=180)
    if result.returncode not in (0, 1) or not summary.exists():
        raise RuntimeError(result.stdout + result.stderr)
    data = json.loads(summary.read_text())
    if (
        data["refused"]
        or data["unfinished"]
        or sum(data[k] for k in ("equal", "specified", "stopped", "different")) != count
    ):
        raise RuntimeError(f"Not all cases finished: {data}\n{result.stdout}{result.stderr}")
    if result.returncode == 0 and not data["different"] and data["first"] is None:
        return None
    first = data["first"]
    # Source and the unaffected host are controls. A compiler edit reaches
    # both hosts, while an engine edit here reaches only Chromium.
    affected = ("py native", "ts native") if mutant == "compiler" else ("py browser", "ts browser", "rs browser")
    if (
        mutant
        and result.returncode == 1
        and data["different"]
        and first
        and first["stage"].removesuffix(" report") in affected
    ):
        return f"{data['different']}/{count} differ, seed {first['seed']} map {first['map']} {first['stage']} {first['field']}"
    raise RuntimeError(f"Unexpected result: {data}\n{result.stdout}{result.stderr}")


def prepare(root: Path, faults: list[Fault]) -> None:
    # Include the other workspace manifests so Cargo can validate the lockfile.
    inputs = ["Cargo.lock", "*Cargo.toml", "rust-toolchain.toml", "*.rs", "engine", "compiler", "digest"]
    files = subprocess.check_output(["git", "ls-files", "-z", *inputs]).decode().split("\0")
    for file in files:
        if file and Path(file).is_file():
            (root / file).parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(file, root / file)
    for fault in faults:
        if (root / fault.path).read_text().count(fault.before) != 1:
            raise ValueError(f"Stale edit in {fault.path}: {fault.before!r}")
    for crate in ("compiler", "engine"):
        os.environ[f"LOX_TEST_{crate.upper()}"] = str(build(root, crate))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--count", type=int)
    parser.add_argument("--review", action="store_true", help="run the ten independent edits on 256 generated parks")
    options = parser.parse_args()
    faults = REVIEW if options.review else FAULTS
    if options.count is None:
        options.count = 256 if options.review else 96
    Path("target").mkdir(exist_ok=True)
    with TemporaryDirectory(dir="target") as temp:
        root = Path(temp).resolve()
        os.environ["LOX_TEST_OUTPUT"] = f"target/{root.name}/park"
        prepare(root, faults)
        compare(root, options.seed, options.count, built=False)
        times = []
        survivors = []
        for crate in ("compiler", "engine"):
            for fault in faults:
                if not fault.path.startswith(crate + "/"):
                    continue
                start = time.monotonic()
                path = root / fault.path
                original = path.read_text()
                path.write_text(original.replace(fault.before, fault.after))
                try:
                    build(root, crate)
                    witness = compare(root, options.seed, options.count, built=True, mutant=crate)
                finally:
                    path.write_text(original)
                times.append(time.monotonic() - start)
                if witness is None:
                    survivors.append(fault.name)
                print(f"{crate}: {fault.name}: {witness or 'SURVIVED'} ({times[-1]:.2f}s)", flush=True)
            # Never run both an engine mutant and a compiler mutant.
            build(root, crate)
            compare(root, options.seed, options.count, built=True)
        if survivors:
            raise AssertionError(f"Undetected: {survivors}")
        p95 = sorted(times)[ceil(len(times) * 0.95) - 1]
        print(
            f"Detected {len(times)} faults. Build and comparison per fault: median {median(times):.2f}s, p95 {p95:.2f}s."
        )


if __name__ == "__main__":
    main()
