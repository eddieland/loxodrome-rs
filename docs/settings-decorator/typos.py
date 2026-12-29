"""Compare two checked-out prototypes with Pyright, mypy and lox check. Run at the repository root."""

import ast
import json
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

PARK = Path("tests/park")
RULES = PARK / "rules"
# Each row edits the same declaration once in each form.
TRIALS = {
    "frame_posts": (('"warning"', '"warnng"'), ('"warning"', '"warnng"')),
    "post_pair": (("= 1000", '= "1000"'), ("value=1000", 'value="1000"')),
    "post_depth": (("[1, 4]", '[1, "4"]'), ("(1, 4)", '(1, "4")')),
    "post_tether": (("max_tether_mm", "max_tether_mx"),) * 2,
    "chute_run": (("max_end_mm = 450", "max_edn_mm = 450"), ('"max_end_mm": 450', '"max_edn_mm": 450')),
}


def compare(work: Path, root: Path, form: int) -> None:
    """Count declarations, then make independent mistakes in five rules."""
    tools = root / ".venv/bin"
    (work / RULES).mkdir(parents=True)
    (work / PARK / "measures").mkdir()
    measure = PARK / "measures/park-measures.wasm"
    (work / measure).write_bytes(measure.read_bytes())
    names = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", "9811564", RULES], text=True)
    files = [Path(n) for n in names.splitlines() if n.endswith(".py")]
    assert len(files) == 32
    for file in [PARK / "schema.toml", *files, *(f.with_suffix(".toml") for f in files)]:
        (work / file).write_bytes(subprocess.check_output(["git", "show", f"9811564:{file}"]))
    subprocess.run(
        [tools / "lox", "upgrade", PARK, "--settings", "--write"], cwd=work, check=True, stdout=subprocess.DEVNULL
    )
    lines = declarations = repeats = 0
    for path in files:
        text = (work / path).read_text()
        tree = ast.parse(text)
        call = next(n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "rule")
        names = [
            ast.literal_eval(n.args[0])
            for n in ast.walk(call)
            if isinstance(n, ast.Call)
            and n is not call
            and getattr(n.func, "id", None) in {"AtMost", "AtLeast", "Below", "Above", "Band", "Input"}
        ]
        names += [
            ast.literal_eval(n.args[1])
            for n in ast.walk(call)
            if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "Band"
        ]
        declaration = ast.get_source_segment(text, call) or ""
        if not form:
            declaration += "\n# /// lox" + text.split("# /// lox")[1]
        declarations += len(declaration.splitlines())
        lines += len(text.splitlines())
        repeats += sum(len(re.findall(rf"\b{name}\b", declaration)) - 1 for name in names)
    print(root, lines, "file lines,", declarations, "declaration lines,", repeats, "repeat mentions")
    check = [tools / "lox", "check", PARK]
    clean_result = subprocess.run(check, cwd=work, text=True, capture_output=True)
    assert not clean_result.returncode, clean_result.stdout + clean_result.stderr
    paths = [RULES / (name + ".py") for name in TRIALS]
    (work / "pyrightconfig.json").write_text(json.dumps({"extraPaths": [str(root / "loxodrome/src")]}))

    def report(cmd: list[str | Path], clean: bool) -> None:
        run = subprocess.run(cmd, cwd=work, text=True, capture_output=True)
        if clean:
            assert run.returncode == 0, run.stdout + run.stderr
        else:
            print(run.stdout + run.stderr)

    editor = [sys.argv[2], "--pythonpath", tools / "python", *paths]
    mypy = [tools / "mypy", "--strict", "--explicit-package-bases", *paths]
    report(editor, True)
    report(mypy, True)
    for path in paths:
        old, new = TRIALS[path.stem][form]
        source = (work / path).read_text()
        assert old in source
        (work / path).write_text(source.replace(old, new, 1))
    report(editor, False)
    report(mypy, False)
    run = subprocess.run(check, cwd=work, capture_output=True, text=True)
    print("\n".join(line for line in (run.stdout + run.stderr).splitlines() if not line.startswith("ok ")))


for index, repo in enumerate((Path(sys.argv[1]).resolve(), Path.cwd())):
    with TemporaryDirectory(dir="target") as temp:
        compare(Path(temp), repo, index)
