"""Exercise the pages a rule author gets, outside the checkout."""

from __future__ import annotations

import json
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from textwrap import dedent

import loxodrome

SKILLS = Path(loxodrome.__file__).parent / "skills"


def test_skills(tmp_path: Path) -> None:
    """Run every shell fence on the files from the examples."""
    commands: list[list[str]] = []
    for skill in sorted(SKILLS.glob("lox-*")):
        page = (skill / "SKILL.md").read_text()
        assert re.match(rf"---\nname: {skill.name}\ndescription: [^\n]+\n---\n", page)
        for path in sorted(skill.rglob("*.md")):
            text = path.read_text()
            if path.name != "SKILL.md":
                assert str(path.relative_to(skill)) in page
            for link in re.findall(r"\]\(([^)]+)\)", text):
                assert (path.parent / link).is_file()
            blocks = re.findall(r"^ *```(\w+)\n(.*?)^ *```$", text, re.S | re.M)
            assert text.count("```") == 2 * len(blocks)
            assert text.count("lox ") == sum(code.count("lox ") for lang, code in blocks if lang == "sh")
            for lang, code in blocks:
                if lang == "sh":
                    commands.extend(shlex.split(line) for line in dedent(code).splitlines())
                else:
                    assert lang in ("toml", "python", "json")
                    name = text.split(f"```{lang}\n{code}")[0].rstrip().splitlines()[-1]
                    assert name.startswith("`") and name.endswith("`")
                    file = tmp_path / name.strip("`")
                    file.parent.mkdir(exist_ok=True)
                    assert not file.exists()
                    file.write_text(code)
    assert commands
    (tmp_path / "proposed.toml").write_bytes((tmp_path / "schema.toml").read_bytes())
    shutil.copyfile(Path(__file__).parent / "skills/old.py", tmp_path / "old.py")
    for args in commands:
        output = None
        if ">" in args:
            assert args[-2] == ">"
            output = tmp_path / args[-1]
            args = args[:-2]
        assert args[0] == "lox"
        result = subprocess.run(
            [Path(sys.executable).parent / "lox", *args[1:]], cwd=tmp_path, text=True, capture_output=True, timeout=60
        )
        assert result.returncode == (4 if args[1] in ("judge", "report") else 0), (args, result.stdout, result.stderr)
        if output:
            output.write_text(result.stdout)
        if args[1] == "judge":
            report = json.loads(result.stdout)
            assert report["passed"] == ["bin.fill/A"]
            assert [f["key"] for f in report["findings"]] == ["bin.fill/B"]
            assert [g["key"] for g in report["gaps"]] == ["bin.fill/F"]
