"""Try the new spelling: nine good rules, forty-five wrong ones, the type checker and three languages.

From the root of the checkout, without building anything:

    uv run --no-project --python 3.12 --with loxodrome==0.1.0 --with mypy==2.5.0 \
        --with ruff==0.17.8 python design/plain-checks/run.py

Rewrites nothing outside target/plain-checks. A missing tsc or rustc is said and skipped.
"""

from __future__ import annotations

import ast
import json
import operator
import re
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import tomllib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
WORK = ROOT / "target/plain-checks"
PARK = Path("tests/park")
MAPS = ["results", "rides", "tethers", "three", "single", "chutes", "say-more", "strip"]
SIGNS = {"<=": "at_most", ">=": "at_least", "<": "below", ">": "above"}

sys.path.insert(0, str(HERE))

from loxodrome.rules import Length, mm  # noqa: E402

import words  # noqa: E402
from translate import Amount, Refused, check_profile, numbers_in, translate  # noqa: E402


def tool(*command: str, cwd: Path, ok: tuple[int, ...] = (0,)) -> str:
    """Run a command and give what it printed."""
    done = subprocess.run(command, cwd=cwd, text=True, capture_output=True)
    if done.returncode not in ok:
        sys.exit(f"{' '.join(command)}\n{done.stdout}{done.stderr}")
    return done.stdout


def script(word: str) -> str:
    """A command from the same environment."""
    found = shutil.which(word)
    if not found:
        sys.exit(f"{word} is missing. Run this with the command at the top of {Path(__file__).name}")
    return found


def park(folder: Path, rules: list[str]) -> Path:
    """Copy the park with these rules only, and without what release 0.1.0 cannot read or build."""
    shutil.copytree(ROOT / PARK, folder / PARK, ignore=shutil.ignore_patterns("*.rs", "*.ts", "*.wasm", "__pycache__"))
    schema = folder / PARK / "schema.toml"
    schema.write_text(schema.read_text().split("[kind.Property]")[0])
    for file in (folder / PARK / "rules").iterdir():
        if file.is_file() and file.stem not in rules:
            file.unlink()
    return folder


def swap(source: str, new: str) -> str:
    """Put the rule and its helpers in place of the ones in a park file. Its imports and examples stay."""
    tree = ast.parse(source)
    names = {one.name for one in ast.parse(new).body if isinstance(one, ast.FunctionDef)}
    constants = {one.targets[0].id for one in ast.parse(new).body if isinstance(one, ast.Assign)}
    kept, placed = [], False
    for one in tree.body:
        ours = isinstance(one, ast.FunctionDef) and one.name in names
        ours |= isinstance(one, ast.Assign) and getattr(one.targets[0], "id", "") in constants
        if ours and not placed:
            kept.append(new)
            placed = True
        elif not ours:
            kept.append(ast.unparse(one))
    used = "NoVerdict, also, setting, Input, AtMost, AtLeast, Below, emit, near, mm, Length"
    return f"from loxodrome.rules import {used}\n" + "\n\n".join(kept) + "\n"


def reports(folder: Path) -> list[Any]:
    """Judge every map of the park, with and without a profile."""
    out = []
    for one in MAPS:
        for profile in [], ["--profile", str(PARK / "room.toml")]:
            text = tool(
                *(script("lox"), "judge", str(PARK), "--map", str(PARK / f"{one}.json"), "--record-passes", "--json"),
                *profile,
                cwd=folder,
                ok=(0, 1, 4),
            )
            report = json.loads(text)
            del report["builds"]
            assert not report["stopped"], report["stopped"]
            out.append(report)
    return out


def same_numbers(rule: str, source: str) -> None:
    """The literals in the signature are the settings that the park has in its .toml file."""
    toml = tomllib.loads((ROOT / PARK / f"rules/{rule}.toml").read_text())
    more = toml.pop("numbers", {})
    [main] = [key for key in toml if key not in ("severity", "trial", "why", "range", "except")]
    first = {"value": toml[main], "range": toml.get("range"), "why": toml["why"]}
    want = {main: first, **{key: {"range": None, **one} for key, one in more.items()}}

    def bare(value: Any) -> Any:
        return value.count if isinstance(value, Amount) else value

    got = {
        key: {"value": bare(one.value), "range": one.range and [bare(end) for end in one.range], "why": one.why}
        for key, one in numbers_in(source).items()
    }
    assert got == want or (rule == "chute_surveys" and not got), (rule, got, want)


def in_words(source: str) -> str:
    """The same rule with `at_most(…)` and the others in place of the signs."""

    class Words(ast.NodeTransformer):
        def visit_Call(self, node: ast.Call) -> ast.expr:
            if isinstance(node.func, ast.Name) and node.func.id == "check":
                pairs = [re.fullmatch(r"(.+) (<=|>=|<|>) (\w+)", ast.unparse(one)) for one in node.args]
                node.args = [ast.parse(f"{SIGNS[p[2]]}({p[1]}, {p[3]})", mode="eval").body for p in pairs if p]
            return node

    return ast.unparse(Words().visit(ast.parse(source)))


def mypy(folder: Path, files: list[str]) -> dict[str, list[str]]:
    """What strict mypy says about each file."""
    found: dict[str, list[str]] = {file: [] for file in files}
    for file in files:
        text = tool(script("mypy"), "--strict", "--explicit-package-bases", file, cwd=folder, ok=(0, 1))
        found[file] = [line for line in text.splitlines() if line.startswith(f"{file}:") and ": error: " in line]
    return found


def good(folder: Path) -> None:
    """The rules as of today and turned back from the new spelling say the same."""
    rules = sorted(file.stem for file in (HERE / "rules").glob("*.py"))
    before, after = park(folder / "before", rules), park(folder / "after", rules)
    for rule in rules:
        source = (HERE / f"rules/{rule}.py").read_text()
        same_numbers(rule, source)
        new = translate(source)
        assert translate(in_words(source)) == new, f"{rule}: words and signs differ"
        file = after / PARK / f"rules/{rule}.py"
        file.write_text(swap(file.read_text(), new))
    tool(
        script("ruff"), "check", "-q", "--isolated", "--fix", "--select", "F401,F811,I", str(PARK / "rules"), cwd=after
    )
    for one in before, after:
        text = tool(script("lox"), "check", str(PARK), cwd=one)
        assert text.count("\nok ") == len(rules), text
    old, new_reports = reports(before), reports(after)
    assert old == new_reports, "a report differs"
    print(f"{len(rules)} rules pass their examples, in signs and in words. {len(old)} of {len(old)} reports agree")

    run = (HERE / "rules/chute_run.py").read_text()
    first, second = "start <= max_start_mm", "end <= max_end_mm"
    turned = run.replace(f"check({first}, {second})", f"check({second}, {first})")
    assert turned != run and translate(turned) == translate(run)
    print("the first limit of the signature leads, whatever the order in check(…)")

    load = (HERE / "rules/post_load.py").read_text()
    moved = re.sub(r"limit\(2, why=.*?\)", "limit()", load)
    assert moved != load and translate(moved, {"crowded_at": 2}) == translate(load)
    numbers = numbers_in(run)
    check_profile(numbers, {"max_end_mm": 450, "min_run_mm": 500})
    for profile, says in [
        ({"max_end_mm": 550}, "the profile for max_end_mm: mm(550) lies outside its range"),
        ({"max_end_mm": 300.5}, "the profile for max_end_mm: mm(300.5) is no multiple of its step mm(1)"),
        ({"max_exit_mm": 300}, "the profile names max_exit_mm, and the rule declares no such number"),
    ]:
        try:
            check_profile(numbers, profile)
        except Refused as wrong:
            assert str(wrong) == says, wrong
        else:
            sys.exit(f"accepted the profile {profile}")
    print("numbers can stay in a .toml file, and three wrong profiles are refused")


def wrong(folder: Path) -> None:
    """Each wrong rule is refused with its message, and mypy reports the ones that it should."""
    place = park(folder / "types", [])
    tool(script("lox"), "check", str(PARK), cwd=place, ok=(0, 1))
    assert (place / PARK / "kinds.py").exists()
    shutil.copy(HERE / "words.py", place)
    names = ["words.py"]
    for part in "rules", "wrong":
        for file in sorted((HERE / part).glob("*.py")):
            names.append(f"{part[0]}_{file.name}")
            shutil.copy(file, place / names[-1])
    said = mypy(place, names)
    for name, errors in said.items():
        assert name.startswith("w_") or not errors, errors
    files = sorted((HERE / "wrong").glob("*.py"))
    caught = 0
    for file in files:
        source = file.read_text()
        beside = re.search(r"^# beside it, a \.toml file with: (.*)$", source, re.M)
        toml = None if beside is None else tomllib.loads("" if beside[1] == "nothing" else beside[1])
        want = re.search(r"^# (line \d+: .*)$", source, re.M)
        try:
            translate(source, toml)
        except Refused as error:
            assert want and str(error) == want[1], f"{file.name} says: {error}"
        else:
            sys.exit(f"{file.name} is accepted")
        reports_it = bool(said[f"w_{file.name}"])
        assert f"# seen by mypy: {'yes' if reports_it else 'no'}\n" in source, (file.name, said[f"w_{file.name}"])
        caught += reports_it
    print(f"{len(files)} wrong rules are refused with their message. mypy reports {caught} of them, and no good rule")


def plain_python() -> None:
    """A comparison cannot be used as yes or no when the source runs as it is."""
    for sign in "__le__", "__lt__", "__ge__", "__gt__":
        # The one change that the library needs: a quantity leaves the comparison to the limit.
        old = getattr(Length, sign)
        new = lambda a, b, old=old: NotImplemented if isinstance(b, words.Declared) else old(a, b)  # noqa: E731
        setattr(Length, sign, new)
    most: words.AtMost[Length] = words.AtMost(mm(5))
    least: words.AtLeast[Length] = words.AtLeast(mm(1))
    assert isinstance(mm(3) <= most, words.Comparison) and (mm(3) <= mm(5)) is True
    for text, use in {
        "and": lambda: mm(3) <= most and mm(4) <= most,
        "or": lambda: mm(3) <= most or mm(4) <= most,
        "two signs": lambda: least <= mm(3) <= most,
        "not": lambda: not mm(3) <= most,
        "if": lambda: 1 if mm(3) <= most else 0,
        "a wrong sign": lambda: operator.ge(mm(3), most),
    }.items():
        try:
            use()
        except TypeError:
            continue
        sys.exit(f"plain Python accepts {text}")
    print("plain Python stops at and, or, two signs, not, if and a wrong sign")


def others() -> None:
    """The one rule in TypeScript and Rust, with the mistakes that their type checkers catch."""
    # Outside the checkout, whose tsconfig.json and toolchain would get in the way.
    with TemporaryDirectory() as away:
        for one in "chute_run.ts", "chute_run.rs":
            shutil.copy(HERE / one, away)
        if tsc := shutil.which("tsc"):
            tool(tsc, "--noEmit", "--strict", "--target", "es2022", "chute_run.ts", cwd=Path(away))
            print("chute_run.ts passes tsc, and its five mistakes are errors")
        else:
            print("SKIPPED chute_run.ts: no tsc")
        if rustc := shutil.which("rustc"):
            build = [rustc, "--edition", "2024", "--crate-type", "lib", "--emit", "metadata", "chute_run.rs"]
            tool(*build, "-D", "warnings", cwd=Path(away))
            for one in "sign", "word", "rounding":
                done = subprocess.run([*build, "--cfg", f'wrong="{one}"'], cwd=away, text=True, capture_output=True)
                assert done.returncode and "error[E0308]" in done.stderr, done.stderr
            print("chute_run.rs passes rustc, and its three mistakes are errors")
        else:
            print("SKIPPED chute_run.rs: no rustc")


if __name__ == "__main__":
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    good(WORK)
    wrong(WORK)
    plain_python()
    others()
