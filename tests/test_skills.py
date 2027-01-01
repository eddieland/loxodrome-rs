"""Run the examples from skills/ in temporary projects as part of make test."""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import textwrap
from collections import Counter
from pathlib import Path

import pytest

from tests.clock import clock_from

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
FIXTURES = Path(__file__).parent / "skills"
FENCE = re.compile(r"^ *```(\w+)\n(.*?)^ *```$", re.S | re.M)


def test_discovery() -> None:
    for directory in (".agents", ".claude"):
        assert (ROOT / directory / "skills").samefile(SKILLS)
    requests = Counter(line.split("|")[0] for line in (FIXTURES / "requests.txt").read_text().splitlines())
    assert set(requests) == {skill.name.removeprefix("lox-") for skill in SKILLS.glob("lox-*")} | {"none"}
    assert min(requests.values()) >= 8
    for skill in SKILLS.glob("lox-*"):
        assert not skill.is_symlink()
        page = (skill / "SKILL.md").read_text()
        assert re.fullmatch("lox-[a-z-]+", skill.name)
        assert re.match(rf"---\nname: {skill.name}\ndescription: [^\n]+\n---\n", page)
        for path in skill.rglob("*.md"):
            assert path.resolve().is_relative_to(skill)
            if path.name != "SKILL.md":
                assert str(path.relative_to(skill)) in page
            for link in re.findall(r"\]\(([^)]+)\)", path.read_text()):
                target = (path.parent / link).resolve()
                assert target.is_relative_to(skill) and target.is_file()


def _run(root: Path, *args: str, status: int = 0) -> str:
    result = subprocess.run([Path(sys.executable).parent / "lox", *args], cwd=root, text=True, capture_output=True)
    assert result.returncode == status, (args, result.stdout, result.stderr)
    return result.stdout


def _examples(root: Path) -> list[list[str]]:
    commands: list[list[str]] = []
    for path in sorted(SKILLS.rglob("*.md")):
        text = path.read_text()
        blocks = list(FENCE.finditer(text))
        assert text.count("```") == 2 * len(blocks), path
        assert "lox " not in FENCE.sub("", text), f"Put each command in a shell fence in {path}"
        for block in blocks:
            lang, code = block.groups()
            if lang == "sh":
                commands.extend(shlex.split(line) for line in code.splitlines())
            else:
                # Put the file name on its own line above each complete example.
                assert lang in ("toml", "python", "json")
                name = text[: block.start()].rstrip().splitlines()[-1]
                assert name.startswith("`") and name.endswith("`")
                file = root / name.strip("`")
                file.parent.mkdir(exist_ok=True)
                assert not file.exists()
                file.write_text(code)
    return commands


def _earlier_report(folder: Path) -> bytes:
    """Judge the same map when an open bin could hold 750 mm."""
    folder.mkdir()
    _examples(folder)
    rule = folder / "rules/bin_fill.py"
    # At 751 mm an open bin spills. With no flag the verdict is unknown.
    rule.write_text(rule.read_text().replace("mm(701)", "mm(751)").replace("mm(750)", "mm(751)"))
    rule.write_text(rule.read_text().replace('"max_level_mm": mm(700)', '"max_level_mm": mm(750)'))
    report = _run(folder, "judge", ".", "--map", "map.json", "--json", "--record-passes", status=4)
    assert "bin.fill/F" in json.loads(report)["passed"]
    return report.encode()


def test_commands(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    commands = _examples(tmp_path)
    assert commands
    saved = tmp_path / "original.json"
    earlier = _earlier_report(tmp_path / "earlier")
    saved.write_bytes(earlier)
    drift = ""
    passing = []
    shutil.copyfile(tmp_path / "schema.toml", tmp_path / "proposed.toml")
    shutil.copyfile(FIXTURES / "old.py", tmp_path / "old.py")
    for file in (tmp_path / "rules").glob("*.py"):
        _run(tmp_path, "compile", str(file.relative_to(tmp_path)))
    # The page about old rules asks for a copy of the folder. Its adapter calls `python` and `lox`.
    shutil.copytree(tmp_path / "rules", tmp_path / "old/rules")
    shutil.copy(tmp_path / "schema.toml", tmp_path / "old")
    monkeypatch.setenv("PATH", f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}")
    still = clock_from(tmp_path / "earlier", "never")
    for program, command, *args in commands:
        assert program == "lox"
        output = None
        if ">" in args:
            assert args[-2] == ">"
            output = tmp_path / args[-1]
            args = args[:-2]
        with monkeypatch.context() as patch:
            if command == "fuzz":
                # The old script starts for each map. That may take any time here.
                patch.setenv("PYTHONPATH", still)
            text = _run(tmp_path, command, *args, status=4 if command in ("judge", "report") else 0)
        if output:
            output.write_text(text)
        if command == "judge":
            report = json.loads(text)
            assert report["passed"] == ["bin.fill/A"]
            assert [f["key"] for f in report["findings"]] == ["bin.fill/B"]
            assert [g["key"] for g in report["gaps"]] == ["bin.fill/F"]
        if command == "report":
            assert "bin.fill" in (tmp_path / args[args.index("--out") + 1]).read_text()
        if command == "explain":
            if "--json" in args:
                answer = json.loads(text)
                assert answer["status"] == {"bin.fill/A": "pass", "bin.fill/B": "finding", "bin.fill/F": "gap"}[args[0]]
                if args[0] == "bin.fill/A":
                    [occurrence] = answer["occurrences"]
                    [reading] = occurrence["readings"]
                    passing.append((occurrence["status"], reading["measured"], reading["unit"]))
                if args[0] == "bin.fill/F":
                    drift = answer.get("warning", "")
                if "--rule" in args:
                    assert not answer.get("warning")
            else:
                assert "801 mm" in text
        if command == "find" and "--like" not in args:
            if "crosses itself" in args:
                # The bin schema has only points. A line or border could cross itself.
                assert "own_crossings" not in text and "No matches." in text and "--measurements" in text
            else:
                assert "bin.fill" in text
        if command == "watch":
            assert not any(json.loads(text)["examples"].values())
    assert saved.read_bytes() == earlier
    assert "module" in drift
    assert passing == [("pass", 800, "mm")]


def test_port_coordinates(tmp_path: Path) -> None:
    """Use the documented adapter outside the rule, before opening a map."""
    _examples(tmp_path)
    point = subprocess.check_output([sys.executable, "positions.py"], cwd=tmp_path, text=True)
    assert json.loads(point) == [26949, 36175]


def test_old_checker_keys(tmp_path: Path) -> None:
    _examples(tmp_path)
    path = tmp_path / "map.json"
    rows = json.loads(path.read_text())
    ids = ["East 1", "Mølle", "A+B:2", "%/@#", "%2F", "/"]
    rows["bin"] = [dict(id=name, geometry=[0, 0], level=801, open_top=False) for name in ids]
    path.write_text(json.dumps(rows))
    report = json.loads(_run(tmp_path, "judge", ".", "--map", "map.json", "--json", status=4))
    old = subprocess.check_output([sys.executable, FIXTURES / "old.py"], input=path.read_bytes(), timeout=10)
    # Spaces and non-ASCII occur in schema.invalid_id/<id>@id. Compare only the id part.
    parts = sorted(item["key"].split("/", 1)[1].split("@", 1)[0] for item in report["findings"])
    assert parts == sorted(["East 1", "Mølle", "A+B:2", "%25%2F%40%23", "%252F", "%2F"])
    assert sorted(item["key"] for item in json.loads(old)) == ["bin.fill/" + part for part in parts]


def test_gap_example(tmp_path: Path) -> None:
    _examples(tmp_path)
    debug = (SKILLS / "lox-debug/SKILL.md").read_text()
    (gap,) = re.findall(r"`(no_verdict\(.*?\))`", debug)
    rule = tmp_path / "rules/bin_fill.py"
    example = f'Example("Omitted", [draw(Bin, "B", [(0, 0)])], {gap}),'
    rule.write_text(rule.read_text().replace("EXAMPLES = [", f"EXAMPLES = [\n    {example}"))
    _run(tmp_path, "try", "rules/bin_fill.py")


def test_rule_fragments(tmp_path: Path) -> None:
    """Compile the short expressions from the pages in complete rules too."""
    choices = (SKILLS / "lox-write/references/choices.md").read_text()
    snippets: list[str] = re.findall(r"`([^`\n]+)`", FENCE.sub("", choices))

    def fragment(start: str) -> str:
        (code,) = [s for s in snippets if s.startswith(start)]
        return code

    (tmp_path / "schema.toml").write_text("""name = "library"
version = 1
crs = "OGC:CRS84"
limits_by = ["staffed"]
[kind.Shelf]
about = "A shelf."
[kind.Shelf.staffed]
holds = "yes or no"
about = "Is there an attendant?"
[kind.Shelf.geometry]
holds = "point"
required = true
about = "Start."
[kind.Shelf.books]
links = "Book"
about = "Stock."
[kind.Book]
about = "A book."
[kind.Book.height]
holds = "Length"
unit = "mm"
about = "Spine."
""")
    folder = tmp_path / "rules"
    folder.mkdir()
    # Exercise the separate link, target and ordinary keys. The same limit
    # applies whether the height comes from a link or an emission.
    for name in ("linked", "emitted", "counted", "followed"):
        key = "S/B" if name == "linked" else "S@B"
        examples = f"""
    Example("Low", [S, draw(Book, "B", height=mm(100))]),
    Example("Over", [S, draw(Book, "B", height=mm(101))], fails("{key}", mm(101), at=(0, 0))),
"""
        each = ""
        params = "shelf: Shelf"
        limit = 'max_height_mm: AtMost[Length] = limit(mm(100), round_to=mm(1), why="Low shelf")'
        exceptions = ""
        if name == "linked":
            params = fragment("shelf: Shelf,")
            each = fragment("each=Shelf") + ", "
            exceptions = fragment('exceptions=[When({"staffed"') + ", "
            measure = fragment("return check(other.height")
            examples += f"""
    Example("Only the shelf is off", [draw(Shelf, "S", [(0, 0)], staffed=True, {fragment("books=")}),
            draw(Book, "B", height=mm(101))], fails("S/B", mm(101), at=(0, 0)), fails("S/B", mm(101), at=(0, 0))),
    Example("One missing", [draw(Shelf, "S", [(0, 0)], {fragment("staffed=False")}, {fragment("books=")}),
            draw(Book, "B", height=mm(101))],
            fails("S/B", mm(101), at=(0, 0)), {fragment('no_verdict("S/X"')}, fails("S/B", mm(101), at=(0, 0))),"""
        elif name == "emitted":
            measure = f"for other in shelf.books:\n        {fragment('emit(')}\n    {fragment('return Done()')}"
            examples += """
    Example("One unknown", [draw(Shelf, "S", [(0, 0)], books=["X", "B"]), draw(Book, "X"),
            draw(Book, "B", height=mm(101))], no_verdict("S@X", "missing_value"), fails("S@B", mm(101), at=(0, 0))),"""
        else:
            limit = fragment("max_bags: ")
            expr = fragment("shelf.written(" if name == "counted" else "len(shelf.")
            measure = f"return check({expr} <= max_bags)"
            examples = """
    Example("Empty", [draw(Shelf, "S", [(0, 0)], books=[])]),
    Example("Over", [S, draw(Book, "B", height=mm(101))], fails("S", 1, at=(0, 0))),"""
        rule = folder / f"{name}.py"
        rule.write_text(f'''from loxodrome.rules import AtMost, Done, Example, Length, Result, When
from loxodrome.rules import check, draw, emit, fails, limit, mm, no_verdict, rule
from kinds import Book, Shelf

@rule("shelf.{name}", version=1, severity="warning", {each}{exceptions})
def {name}({params}, {limit}) -> Result:
    """Check the shelf."""
    {measure}

S = draw(Shelf, "S", [(0, 0)], books=["B"])
EXAMPLES = [{examples}
]
''')
        _run(tmp_path, "try", f"rules/{name}.py")


def test_warning_and_error_share_one_edge(tmp_path: Path) -> None:
    """Two comparisons are due on each row, including the shared edge and an unknown value."""
    _examples(tmp_path)
    choices = (SKILLS / "lox-write/references/choices.md").read_text()
    rules = tmp_path / "rules"
    # A band has only the older form. A rule of the other form can stand beside it.
    imports = "from loxodrome.rules import Band, Below, Example, Length, Measured, Result, check, draw, fails, limit, mm, rule"
    source = f'{imports}\n\nfrom kinds import Bin\n\n\n@RULE\n    """Is the bin too full?"""\n    RETURN\n\n\n'
    for name, word, level, failures in (
        ("fill", "Band", "warning", (101, 499)),
        ("stop", "Below", "error", (500,)),
    ):
        decorator = f'@rule("bin.{name}", version=1, severity="{level}"'
        if word == "Band":
            [limit] = re.findall(r"`(Band\(.*?\))`", choices)
            head = f"{decorator}, limit={limit})\ndef judge(bin: Bin) -> Measured:"
            answer = "return Measured(bin.level)"
        else:
            [limit] = re.findall(r"`(high_mm: Below.*?\))`", choices)
            head = f"{decorator})\ndef judge(bin: Bin, {limit}) -> Result:"
            answer = "return check(bin.level < high_mm)"
        rule = source.replace("@RULE", head).replace("RETURN", answer)
        examples = []
        for depth in (100, 101, 499, 500):
            expect = f', fails("X", mm({depth}), at=(0, 0))' if depth in failures else ""
            examples.append(f'Example("{depth}", [draw(Bin, "X", [(0, 0)], level=mm({depth}))]{expect})')
        (rules / f"bin_{name}.py").write_text(rule + "EXAMPLES = [" + ",\n".join(examples) + "]\n")
    rows = json.loads((tmp_path / "map.json").read_text())
    rows["bin"][0]["level"] = 499
    rows["bin"][1]["level"] = 500
    del rows["bin"][2]["level"]
    (tmp_path / "map.json").write_text(json.dumps(rows))
    report = json.loads(_run(tmp_path, "judge", ".", "--map", "map.json", "--record-passes", "--json", status=4))
    assert report["passed"] == ["bin.fill/B", "bin.stop/A"]
    assert [(f["key"], f["severity"]) for f in report["findings"]] == [
        ("bin.fill/A", "warning"),
        ("bin.stop/B", "error"),
    ]
    assert [g["key"] for g in report["gaps"]] == ["bin.fill/F", "bin.stop/F"]


def test_nearest_survey(tmp_path: Path) -> None:
    """Check the pass key that an empty example expectation cannot establish."""
    _examples(tmp_path)
    source = tmp_path / "bank/map.json"
    rows = json.loads(source.read_text())
    for _ in range(2):
        report = json.loads(_run(tmp_path, "judge", "bank", "--map", "bank/map.json", "--record-passes", "--json"))
        assert report["passed"] == ["gauge.deck/G@A"]
        assert not report["gaps"]
        rows["walk"].reverse()
        source.write_text(json.dumps(rows))

    # Follow the guide's variation for every partner. A missing height
    # on the first walk must leave the finding on the second intact.
    rule = tmp_path / "bank/rules/gauge_deck.py"
    rule.write_text(rule.read_text().replace("        break\n", ""))
    rows["walk"][1]["deck"][0][2] = None
    source.write_text(json.dumps(rows))
    report = json.loads(_run(tmp_path, "judge", "bank", "--map", "bank/map.json", "--json", status=4))
    assert [f["key"] for f in report["findings"]] == ["gauge.deck/G@Z"]
    assert [(g["key"], g["reason"]) for g in report["gaps"]] == [("gauge.deck/G@A", "missing_height")]


def test_corner_fragments(tmp_path: Path) -> None:
    """Compile a line rule with the shorthand table in a fresh project."""
    text = (SKILLS / "lox-write/references/choices.md").read_text().split("## Corners")[1].split("## Exceptions")[0]

    snippets: list[str] = re.findall(r"`([^`]+)`", text)

    def fragment(start: str) -> str:
        (code,) = [s for s in snippets if s.startswith(start)]
        return code

    (tmp_path / "schema.toml").write_text(f"""name = "street"
version = 1
crs = "OGC:CRS84"
{fragment("[quantity.")}
[kind.Kerb]
about = "Edge of the pavement."
[kind.Kerb.geometry]
holds = "line"
required = true
about = "Plan."
""")
    folder = tmp_path / "rules"
    folder.mkdir()
    (
        folder / "bend.py"
    ).write_text(f'''from loxodrome.rules import AtMost, Example, Result, check, draw, fails, limit, rule
from kinds import Angle, Kerb, turns

@rule("kerb.bend", version=1, {fragment("severity=")})
def bend(line: Kerb, {fragment("max_bend_deg: ")}) -> Result:
    """The sharpest corner."""
    {fragment("worst = Angle")}
    {fragment("for _, turn")}
        {fragment("worst = max")}
    {fragment("return check(worst")}

EXAMPLES = [
    Example("Straight", [draw(Kerb, "K", [(0, 0), (10, 0)])]),
    Example("Left", [draw(Kerb, "K", [(0, 0), (10, 0), (10, 5)])], fails("K", Angle(90, "deg"), at=(0, 0))),
]
''')
    _run(tmp_path, "try", "rules/bend.py")


def _indented(page: str) -> str:
    [code] = re.findall(r"\n\n((?:    .*\n|\n)*    .*\n)", (SKILLS / page).read_text())
    return textwrap.dedent(code)


def test_the_old_form_and_the_port_give_the_same_answers(tmp_path: Path) -> None:
    """Hold the unfenced rules against the rule that the skill builds."""
    _examples(tmp_path)
    rule = tmp_path / "rules" / "bin_fill.py"
    new = rule.read_text()
    answers = []
    old = _indented("lox-write/references/rewrite.md")
    examples = new[new.index("EXAMPLES") :]
    imports = "from loxodrome.rules import AtMost, Example, Length, Measured, When, draw, fails, mm, no_verdict, rule\n"
    for source in (f"{imports}\nfrom kinds import Bin\n\n\n{old}\n\n{examples}", new):
        rule.write_text(source)
        text = _run(tmp_path, "judge", ".", "--map", "map.json", "--record-passes", "--json", status=4)
        (tmp_path / f"{len(answers)}.json").write_text(text)
        answers.append(json.loads(text))
    said = subprocess.check_output([sys.executable, "same.py", "0.json", "1.json"], cwd=tmp_path, text=True)
    assert said.endswith("the same\n") and answers[0]["findings"] and answers[0]["passed"] and answers[0]["gaps"]

    rule.write_text(_indented("lox-port/references/python.md"))
    _run(tmp_path, "try", "rules/bin_fill.py")


def test_the_guide_and_the_skill_have_the_same_scripts() -> None:
    guide = (ROOT / "docs/rewrite-0.2.md").read_text()
    skill = (SKILLS / "lox-write/references/rewrite.md").read_text()
    scripts = [code for lang, code in FENCE.findall(skill) if lang == "python"]
    assert len(scripts) == 2 and all(script in guide for script in scripts)


def test_the_starter_is_the_example_of_the_skill(tmp_path: Path) -> None:
    _examples(tmp_path)
    _run(tmp_path, "init", "mill")
    files = [path for path in (tmp_path / "mill").rglob("*") if path.is_file()]
    assert len(files) == 3
    for file in files:
        assert file.read_text() == (tmp_path / file.relative_to(tmp_path / "mill")).read_text()
