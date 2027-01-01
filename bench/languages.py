"""Reproduce docs/languages.md from a prepared checkout. Run with uv run --locked python -m bench.languages."""

import argparse
import json
import os
import resource
import shutil
import subprocess
import sys
from contextlib import ExitStack, closing
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from bench.language_cases import LANGUAGES, PARK, SWING, scratch


def builds(work: Path, lang: str, *, single: bool = False) -> None:
    """Measure a new single rule, an edit and a whole unchanged folder, with tools already built."""
    for ext in LANGUAGES:
        for old in (work / SWING.parent).glob("*." + ext):
            old.unlink()
    rule = work / SWING.with_suffix("." + lang)
    source = SWING.with_suffix("." + lang).read_text()
    lib = work / PARK / "lib.rs"
    lib.write_text((PARK / "lib.rs").read_text())

    def compile_folder(count: int, *, reused: int | None = None) -> float:
        start = perf_counter()
        out = subprocess.check_output(["lox", "--text", "compile", "--make", PARK], cwd=work, text=True)
        seconds = perf_counter() - start
        assert out.count(".wasm") == count, out
        if reused is not None:
            assert f"({count - reused} built, {reused} reused, 0 set aside)" in out, out
        print(lang, out.splitlines()[-1], round(seconds, 3), flush=True)
        return seconds

    rule.write_text(source)
    compile_folder(1)
    first, changed = [], []
    for i in range(5):
        shutil.rmtree(work / "target/try" / PARK)
        rule.write_text(source.replace("swing.room", f"swing.a{i}"))
        first.append(compile_folder(1))
        rule.write_text(rule.read_text().replace("enough apart", "apart"))
        changed.append(compile_folder(1, reused=0))
    print(lang, "first, edit (s)", median(first), median(changed), flush=True)
    if single:
        return
    if lang == "rs":
        # Keep one copy of the drawings in the crate, with a separate id and settings for each rule.
        source = (
            source[: source.index("use loxodrome_rules")]
            + "use loxodrome_rules::{Rule, Length, AtLeast};\npub use super::swing_room::{examples, judge};\n\n"
            + source[source.index("pub const RULE") : source.index("pub fn judge")]
        )
    names = [f"room_{i}" for i in range(99)]
    for name in names:
        other = rule.with_stem(name)
        text = source.replace("swing.room", f"swing.{name}")
        other.write_text(text.replace("swing_room", name) if lang == "py" else text)
        shutil.copy(SWING.with_suffix(".toml"), other.with_suffix(".toml"))
    if lang == "rs":
        lib.write_text(lib.read_text().replace("rules!(swing_room)", f"rules!(swing_room, {', '.join(names)})"))
    compile_folder(100)
    unchanged = [compile_folder(100, reused=100) for _ in range(5)]
    print(lang, "100 unchanged (s)", median(unchanged), flush=True)
    # Editing swing_room itself would change the Rust helper shared by every copy.
    one = rule.with_stem("room_5")
    text = one.read_text()
    changes = []
    for i in range(5):
        one.write_text(text.replace("enough apart", f"apart {i}"))
        changes.append(compile_folder(100, reused=99))
    print(lang, "one edit among 100 (s)", median(changes), flush=True)
    # Judge from sources too. An output folder can contain older modules.
    check = ["lox", "judge", "--make", PARK, "--record-passes", "--json"]
    report = json.loads(subprocess.check_output(check, cwd=work))
    assert [len(report[k]) for k in ("builds", "findings", "gaps", "passed", "stopped")] == [100, 100, 100, 200, 0]


NAMES = "post_clear post_near chute_ends chute_enters chute_grade chute_steep post_load pit_size pit_sides net_tested"


def interpreted() -> None:
    """Time the same comparisons with the Python rule functions on an open map."""
    from loxodrome.rules.load import Use
    from loxodrome.rules.run import Judge, Map, Outcome

    park = Use(Path("tests/park"))
    with ExitStack() as stack:
        rules = [
            stack.enter_context(closing(Judge(park.schema, park.rule(n.replace("_", "."))))) for n in NAMES.split()
        ]
        with closing(Map.of_rows(park.schema, json.loads(Path("target/languages.json").read_text()))):
            start = perf_counter()
            result = Outcome()
            for rule in rules:
                result.add(rule.all(record_passes=True))
            result.sorted()
            elapsed = (perf_counter() - start) * 1000
            print(elapsed, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
            expected = json.loads(Path("target/languages.report.json").read_text())
            assert not result.not_in_data and not result.missing_tables
            for field in ("passed", "findings", "gaps"):
                assert getattr(result, field) == expected[field], field


def prepare() -> None:
    """Build shared tools and the same ten rules with the normal fixture recipes."""
    targets = "measures types page/engine.wasm park-sources park-rust".split()
    subprocess.run(["make", "-s", *targets, *(f"park_{lang}={NAMES}" for lang in LANGUAGES)], check=True)
    cargo = "cargo build --release --locked -p loxodrome-host --features replay --bin lox-judge"
    subprocess.run(cargo.split(), env=dict(os.environ, CARGO_PROFILE_RELEASE_LTO="false"), check=True)


def judge() -> None:
    """Time only judging, in fresh hosts."""
    subprocess.run(["node", "bench/languages.mjs", *NAMES.split()], check=True)
    samples = [
        subprocess.check_output([sys.executable, "-m", "bench.languages", "python"], text=True) for _ in range(5)
    ]
    print("CPython ms, RSS KiB", *(median(map(float, col)) for col in zip(*(s.split() for s in samples))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", nargs="?", default="all", choices="all prepare builds single judge python".split())
    mode = parser.parse_args().mode
    if mode == "all":
        prepare()
        judge()
        subprocess.run([sys.executable, "-m", "bench.language_cases"], check=True)
        subprocess.run(["make", "-s", "test-page", "test-random-rules"], check=True)
    if mode in ("single", "builds", "all"):
        with TemporaryDirectory(dir="target") as tmp:
            scratch(Path(tmp))
            for language in LANGUAGES:
                builds(Path(tmp), language, single=mode == "single")
    else:
        {"prepare": prepare, "judge": judge, "python": interpreted}[mode]()
