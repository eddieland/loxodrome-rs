"""Exercise the installed pages outside the checkout, as part of make test."""

from __future__ import annotations

import json
import re
import shlex
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

import loxodrome

SKILLS = Path(loxodrome.__file__).parent / "skills"
FIXTURES = Path(__file__).parent / "skills"
FENCE = re.compile(r"^ *```(\w+)\n(.*?)^ *```$", re.S | re.M)


def test_discovery() -> None:
    for directory in (".agents", ".claude"):
        assert (Path(__file__).parents[1] / directory / "skills").samefile(SKILLS)
    requests = Counter(line.split("|")[0] for line in (FIXTURES / "requests.txt").read_text().splitlines())
    assert set(requests) == {skill.name.removeprefix("lox-") for skill in SKILLS.glob("lox-*")} | {"none"}
    assert min(requests.values()) >= 8
    for skill in SKILLS.glob("lox-*"):
        page = (skill / "SKILL.md").read_text()
        assert re.fullmatch("lox-[a-z-]+", skill.name)
        assert re.match(rf"---\nname: {skill.name}\ndescription: [^\n]+\n---\n", page)
        for path in skill.rglob("*.md"):
            if path.name != "SKILL.md":
                assert str(path.relative_to(skill)) in page
            for link in re.findall(r"\]\(([^)]+)\)", path.read_text()):
                target = (path.parent / link).resolve()
                assert target.is_relative_to(skill.resolve()) and target.is_file()


def _run(root: Path, *args: str, status: int = 0) -> str:
    result = subprocess.run(
        [Path(sys.executable).parent / "lox", *args], cwd=root, text=True, capture_output=True, timeout=60
    )
    assert result.returncode == status, (args, result.stdout, result.stderr)
    return result.stdout


def _examples(root: Path) -> list[list[str]]:
    commands: list[list[str]] = []
    for path in sorted((root / ".agents/skills").rglob("*.md")):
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


def test_commands(tmp_path: Path) -> None:
    _run(tmp_path, "skills")
    commands = _examples(tmp_path)
    assert commands
    shutil.copyfile(tmp_path / "schema.toml", tmp_path / "proposed.toml")
    shutil.copyfile(FIXTURES / "old.py", tmp_path / "old.py")
    for file in (tmp_path / "rules").glob("*.py"):
        _run(tmp_path, "compile", str(file.relative_to(tmp_path)))
    for program, command, *args in commands:
        assert program == "lox"
        output = None
        if ">" in args:
            assert args[-2] == ">"
            output = tmp_path / args[-1]
            args = args[:-2]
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
                assert json.loads(text)["status"] == {"bin.fill/B": "finding", "bin.fill/F": "gap"}[args[0]]
            else:
                assert "801 mm" in text
        if command == "find" and "--like" not in args:
            assert "bin.fill" in text
        if command == "watch":
            assert not any(json.loads(text)["examples"].values())


def test_gap_example(tmp_path: Path) -> None:
    _run(tmp_path, "skills")
    _examples(tmp_path)
    debug = (SKILLS / "lox-debug/SKILL.md").read_text()
    (gap,) = re.findall(r"`(no_verdict\(.*?\))`", debug)
    rule = tmp_path / "rules/bin_fill.py"
    example = f'Example("Omitted", [draw(Bin, "B", [(0, 0)])], {gap}),'
    rule.write_text(rule.read_text().replace("EXAMPLES = [", f"EXAMPLES = [\n    {example}"))
    _run(tmp_path, "try", "rules/bin_fill.py")


def test_rule_fragments(tmp_path: Path) -> None:
    """Compile the short expressions from the pages in complete rules too."""
    snippets: list[str] = []
    for page in SKILLS.glob("lox-*/**/*.md"):
        snippets.extend(re.findall(r"`([^`\n]+)`", FENCE.sub("", page.read_text())))

    def fragment(start: str) -> str:
        (code,) = [s for s in snippets if s.startswith(start)]
        return code

    (tmp_path / "schema.toml").write_text("""name = "library"
version = 1
crs = "OGC:CRS84"
[kind.Shelf]
about = "A shelf."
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
    # Exercise the separate link, target and ordinary keys. The same band
    # applies whether the height comes from a link or an emission.
    for name in ("linked", "emitted", "counted", "followed"):
        key = "S/B" if name == "linked" else "S@B"
        examples = f"""
    Example("Low", [S, draw(Book, "B", height=mm(100))]),
    Example("Over", [S, draw(Book, "B", height=mm(101))], fails("{key}", mm(101), at=(0, 0))),
    Example("Under", [S, draw(Book, "B", height=mm(499))], fails("{key}", mm(499), at=(0, 0))),
    Example("High", [S, draw(Book, "B", height=mm(500))]),"""
        each = ""
        params = "shelf: Shelf"
        limit = fragment("Band(")
        settings = f"low_mm = 100\n[numbers]\n{fragment('high_mm =')}"
        if name == "linked":
            params += ", other: Book"
            each = fragment("each=") + ", "
            measure = "return Measured(other.height)"
        elif name == "emitted":
            measure = f"for other in shelf.books:\n        {fragment('emit(')}\n    {fragment('return Measured.')}"
        else:
            limit = fragment("AtMost(")
            settings = "max_bags = 0"
            expr = fragment("shelf.written(" if name == "counted" else "len(shelf.")
            measure = f"return Measured({expr})"
            examples = """
    Example("Empty", [draw(Shelf, "S", [(0, 0)], books=[])]),
    Example("Over", [S, draw(Book, "B", height=mm(101))], fails("S", 1, at=(0, 0))),"""
        (folder / f"{name}.toml").write_text(f'severity = "warning"\nwhy = "Space for storage."\n{settings}\n')
        rule = folder / f"{name}.py"
        rule.write_text(f'''from loxodrome.rules import AtMost, Band, Example, Length, Measured, draw, emit, fails, mm, rule
from kinds import Book, Shelf

@rule("shelf.{name}", version=1, {each}limit={limit})
def {name}({params}) -> Measured:
    """Check the shelf."""
    {measure}

S = draw(Shelf, "S", [(0, 0)], books=["B"])
EXAMPLES = [{examples}
]
''')
        _run(tmp_path, "try", f"rules/{name}.py")
