"""Ask mypy and pyrefly about the same rules: the 45 wrong ones and every good one of the parks.

Run from the root of the checkout, after `lox check` printed the kinds of each park:
    python bench/pyrefly/compare.py [--full] > answers.md
Both tools come from the environment of the Python that runs this.
"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from mistakes import MISTAKES

CONFIG = Path(__file__).with_name("rules.toml").resolve()
MYPY = ["mypy", "--config-file=", "--strict", "--explicit-package-bases", "--no-error-summary", "--show-error-codes"]
PYREFLY = ["pyrefly", "check", "--config", str(CONFIG), "--search-path", ".", "--output-format", "json"]
PARKS = ["tests/park", "tests/plain", "tests/frozen", "tests/survey", "tests/notices", "example/nightly"]
PARKS.append("example/playground")
Said = dict[str, list[tuple[int, str]]]


def mypy(folder: Path, files: list[str]) -> Said:
    """Give the line and text of each error by file."""
    got = subprocess.run([sys.executable, "-m", *MYPY, *files], cwd=folder, capture_output=True, text=True)
    said: Said = {}
    for line in got.stdout.splitlines():
        if found := re.match(r"(.*?):(\d+): error: (.*)", line):
            said.setdefault(found[1], []).append((int(found[2]), found[3]))
    if got.returncode and not said:
        raise SystemExit(got.stdout + got.stderr)
    return said


def pyrefly(folder: Path, files: list[str]) -> Said:
    """Do the same with pyrefly, warnings included."""
    got = subprocess.run([sys.executable, "-m", *PYREFLY, *files], cwd=folder, capture_output=True, text=True)
    if not got.stdout.strip():
        raise SystemExit(got.stderr)
    said: Said = {}
    for one in json.loads(got.stdout)["errors"]:
        text = f"{one['description']}  [{one['name']}{'' if one['severity'] == 'error' else ', ' + one['severity']}]"
        said.setdefault(one["path"], []).append((one["line"], text))
    return said


def cell(said: list[tuple[int, str]], full: bool) -> str:
    """Put what one tool says about one file into a cell of a table."""
    if not said:
        return "nothing"
    parts = [f"{line}: {text if full else text.splitlines()[0]}" for line, text in said]
    return "<br>".join(parts).replace("|", "\\|").replace("\n", " / ")


def main() -> None:
    """Print a table of the wrong rules, then what either tool has against a good one."""
    full = "--full" in sys.argv
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        for park in PARKS:
            shutil.copytree(park, root / park, ignore=shutil.ignore_patterns("wrong", "__pycache__", "*.lox"))
        good = sorted(str(f.relative_to(root)) for f in root.glob("*/*/rules/*.py") if f.name != "__init__.py")
        wrong = []
        for source in sorted(Path("tests/plain/wrong").glob("*.txt")):
            shutil.copy(source, root / f"w{source.stem}.py")
            wrong.append(f"w{source.stem}.py")
        answers = [mypy(root, wrong), pyrefly(root, wrong)]
        print("| wrong rule | line | mypy | pyrefly |\n| --- | --- | --- | --- |")
        counts = [0, 0]
        for file in wrong:
            want = re.search(r"^# line (\d+)", (root / file).read_text(), re.M)
            cells = [cell(a.get(file, []), full) for a in answers]
            for i, answer in enumerate(answers):
                counts[i] += file in answer
            print(f"| {file[1:-3]} | {want[1] if want else ''} | {cells[0]} | {cells[1]} |")
        print(f"\nWrong rules refused: mypy {counts[0]}, pyrefly {counts[1]}, of {len(wrong)}.\n")
        print("| ordinary mistake | mypy | pyrefly |\n| --- | --- | --- |")
        for i, source in enumerate(MISTAKES.values()):
            (root / f"m{i:02}.py").write_text(source)
        files = [f"m{i:02}.py" for i in range(len(MISTAKES))]
        answers = [mypy(root, files), pyrefly(root, files)]
        for file, name in zip(files, MISTAKES, strict=True):
            print(f"| {name} | {cell(answers[0].get(file, []), full)} | {cell(answers[1].get(file, []), full)} |")
        print(f"\nOrdinary mistakes refused: mypy {len(answers[0])}, pyrefly {len(answers[1])}, of {len(files)}.\n")
        for name, ask in (("mypy", mypy), ("pyrefly", pyrefly)):
            answer = ask(root, good)
            print(f"Good rules refused by {name}: {len(answer)} of {len(good)}")
            for file, said in answer.items():
                print(f"- {file} {cell(said, full)}")


if __name__ == "__main__":
    main()
