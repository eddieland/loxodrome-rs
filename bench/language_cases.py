"""Compile one change at a time in the body of swing.room. Keep the original examples."""

import json
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from textwrap import indent

PARK = Path("example/playground")
SWING = PARK / "rules/swing_room"
LANGUAGES = ("py", "ts", "rs")


def scratch(work: Path) -> None:
    """Keep generated rules, Ruff edits and Cargo registration out of the checkout."""
    subprocess.run(["git", "checkout-index", "--all", f"--prefix={work.absolute()}/"], check=True)
    shutil.copytree("node_modules", work / "node_modules", symlinks=True)
    shutil.copystat("pnpm-lock.yaml", work / "pnpm-lock.yaml")


# Each test still calls room from words. A pair gives a declaration and an expression.
CASES = {
    "loop": (
        "total = 0\nfor x in [n]:\n    total += x\nif total != n:\n    return Measured.nothing()",
        "let total = 0; for (const x of [n]) total += x; if (total !== n) return null;",
        "let mut total = 0; for x in [n, 0] { total += x; } if total != n { return nothing(); }",
    ),
    "while": (
        "left = n\nwhile left > 0:\n    left -= 1",
        "let left = n; while (left > 0) left--;",
        "let mut left = n; while left > 0 { left -= 1; }",
    ),
    "fixed table": (
        ('COUNTS = {"all": 0}', 'COUNTS["all"] > n'),
        ("const COUNTS = { all: 0 };", "COUNTS.all > n"),
        ("const COUNTS: [i64; 1] = [0];", "COUNTS[0] > n"),
    ),
    "comprehension": (
        ("", "[x + 1 for x in [n]][0] <= n"),
        ("", "[n].map(x => x + 1)[0]! <= n"),
        ("", "[n].into_iter().map(|x| x + 1).collect::<Vec<_>>()[0] <= n"),
    ),
    "helper": (
        ("def _plus(x: int) -> int:\n    return x + 1", "_plus(n) <= n"),
        ("function plus(x: number) { return x + 1; }", "plus(n) <= n"),
        ("fn plus(x: i64) -> i64 { x + 1 }", "plus(n) <= n"),
    ),
    "class": (
        ("class _Count:\n    def __init__(self, x: int) -> None:\n        self.x = x", "_Count(n).x != n"),
        ("class Count { x: number; constructor(x: number) { this.x = x; } }", "new Count(n).x !== n"),
        ("struct Count(i64); impl Count { fn get(&self) -> i64 { self.0 } }", "Count(n).get() != n"),
    ),
    "lambda": (
        ("", "(lambda x: x + 1)(n) <= n"),
        "const plus = (x: number) => x + 1; if (plus(n) <= n) return null;",
        "let plus = |x: i64| x + 1; if plus(n) <= n { return nothing(); }",
    ),
    "catch": (
        "try:\n    if n < 0:\n        return Measured.nothing()\nexcept ValueError:\n    return Measured.nothing()",
        "try { if (n < 0) throw Error(); } catch { return null; }",
        "if std::panic::catch_unwind(|| assert_ne!(n, 2)).is_err() { return nothing(); }",
    ),
    "join text": (
        ("", '("a" + "b") == "a" and n > 0'),
        ("", '("a" + "b") === (n > 0 ? "a" : "b")'),
        ("", 'format!("seat {n}").is_empty()'),
    ),
    "dictionary": (
        ("", '{"a": n}["a"] != n'),
        ("", 'new Map([["a", n]]).get("a") !== n'),
        ("", 'std::collections::BTreeMap::from([("a", n)])["a"] != n'),
    ),
    "set": (
        ("", "n not in {1, 2, 3, 4, 5}"),
        ("", "!new Set([1, 2, 3, 4, 5]).has(n)"),
        ("", "!std::collections::BTreeSet::from([1, 2, 3, 4, 5]).contains(&n)"),
    ),
    "recursion": (
        ("def _down(x: int) -> int:\n    if x <= 0:\n        return 0\n    return _down(x - 1)", "_down(n) != 0"),
        ("function down(x: number): number { return x <= 0 ? 0 : down(x - 1); }", "down(n) !== 0"),
        ("fn down(x: i64) -> i64 { if x <= 0 { 0 } else { down(x - 1) } }", "down(n) != 0"),
    ),
    "root": (("from math import sqrt", "sqrt(n) < 0"), ("", "Math.sqrt(n) < 0"), ("", "(n as f64).sqrt() < 0.0")),
    "sine": (("from math import sin", "sin(n) > 1"), ("", "Math.sin(n) > 1"), ("", "(n as f64).sin() > 1.0")),
    "package": (
        ("from packaging.version import Version", 'Version("1").major > n'),
        (
            'import { isCaseSensitive, CaseSensitivity } from "typescript/path";',
            "isCaseSensitive(CaseSensitivity.Insensitive) && n > 0",
        ),
        ("", "itoa::Buffer::new().format(n).is_empty()"),
    ),
}


def examples() -> None:
    """Check the Python examples alone. The CLI check now also requires compilation."""
    from loxodrome.rules.check import check
    from loxodrome.rules.load import Use

    park = Use(PARK)
    if wrong := check(park.schema, park.rule("swing.room")):
        raise SystemExit("\n".join(wrong))


def probes(work: Path) -> None:
    """Print diagnostics as well as successes. Never edit a submitted example."""
    cargo = work / PARK / "Cargo.toml"
    cargo.write_text((PARK / "Cargo.toml").read_text().replace("[dependencies]", '[dependencies]\nitoa = "1"'))
    subprocess.run(["cargo", "check", "-q", "--offline", "-p", "playground"], cwd=work, check=True)
    for i, lang in enumerate(LANGUAGES):
        file = SWING.with_suffix("." + lang)
        top = ("@rule(", "export default rule(", "pub const RULE:")[i]
        end = ("return Measured(room(swing))", "return room(swing);", "Ok(measured(room(swing)?))")[i]
        start = ("n = swing.seats", "const n = swing.seats;", "let n = swing.seats()?;")[i]
        for name, cases in CASES.items():
            case = cases[i]
            decl = ""
            if isinstance(case, tuple):
                decl, expr = case
                case = (
                    f"if {expr}:\n    return Measured.nothing()",
                    f"if ({expr}) return null;",
                    f"if {expr} {{ return nothing(); }}",
                )[i]
            code = start + "\n" + case + "\n" + end
            source = file.read_text().replace(top, decl + "\n\n" + top).replace(end, indent(code, "    ").lstrip())
            if lang == "py":
                # Keep the original spelling so Python can run the examples even for rejected probes.
                source = source.replace("fails, m, mm,", "fails, meters, mm,").replace(" m(", " meters(")
            (work / file).write_text(source)
            if lang == "py":
                command = [sys.executable, "-B", "-c", "from bench.language_cases import examples; examples()"]
                subprocess.run(command, cwd=work, check=True)
            run = subprocess.run(["lox", "--text", "try", "--make", file], cwd=work, text=True, capture_output=True)
            print(lang, name, "ok" if not run.returncode else run.stderr + run.stdout, flush=True)

        (work / file).write_text(file.read_text())


def tools(work: Path) -> None:
    """Give discovery exactly one language. The same stem would otherwise hide two rules."""
    reports = {}
    for ext in LANGUAGES:
        for other in LANGUAGES:
            (work / SWING.with_suffix("." + other)).unlink(missing_ok=True)
        file = SWING.with_suffix("." + ext)
        shutil.copy(file, work / file)
        for args in (
            f"check {PARK}",
            f"check {PARK} {file}",
            f"compile {file}",
            f"try --make {file}",
            f"watch {file} --once",
            f"fuzz {file} --cases 8 --seconds 60 --seed 42",
            f"explain --make swing.room/by-the-gate {PARK} --rule {file} --map example/data/playground.json",
            f"find {PARK} Swing.seats",
        ):
            print(ext, "lox", args, flush=True)
            run = subprocess.run(["lox", "--text", *args.split()], cwd=work)
            print("exit", run.returncode, flush=True)
        for profile in ("", "--profile example/data/busy.toml"):
            command = (
                f"lox judge --make {PARK} --map example/data/playground.json --record-passes --json --keep run.lox"
            )
            run = subprocess.run(command.split() + profile.split(), cwd=work, stdout=subprocess.PIPE)
            assert run.returncode == (0 if profile else 4)
            report = json.loads(run.stdout)
            print(ext, profile or "defaults", report.pop("builds"), flush=True)
            for label, section in (("active", report), ("tried", report["tried"])):
                print(label, {key: len(section[key]) for key in ("passed", "findings", "gaps")}, flush=True)
            assert reports.setdefault(profile, report) == report
            with TemporaryDirectory(dir="target") as empty:
                shutil.move(work / "run.lox", empty)
                subprocess.run(["lox", "--text", "replay", "run.lox"], cwd=empty, check=True)


if __name__ == "__main__":
    with TemporaryDirectory(dir="target") as tmp:
        scratch(Path(tmp))
        probes(Path(tmp))
        tools(Path(tmp))
    for stem in ("chute_drops", "post_room"):
        for ext in LANGUAGES:
            subprocess.run(["make", "-s", "try", f"rule=tests/park/rules/{stem}.{ext}"], check=True)
