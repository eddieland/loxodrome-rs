"""Run the two chute recipes straight from the survey guide."""

import re
import subprocess
import sys
from pathlib import Path
from textwrap import indent


def test_chute_windows(tmp_path: Path) -> None:
    guide = Path("docs/geometry.md").read_text()
    schema = guide.split("```toml\n", 1)[1].split("```", 1)[0]
    (tmp_path / "schema.toml").write_text(schema)
    rules = tmp_path / "rules"
    rules.mkdir()
    section = guide.split("### How far does a chute fall", 1)[1].split("## Measurements for all three", 1)[0]
    over, within = re.findall(r"```python\n(.*?)\n```", section, re.S)
    for name, body, short, dip in [
        ("over", over, 'no_verdict("C", "too_short")', ""),
        ("within", within, 'fails("C", mm(400), at=(0, 0))', ', fails("C", mm(400), at=(0, 0))'),
    ]:
        source = f'''from loxodrome.rules import (
    AtMost, Example, Length, Measured, draw, fails, heights, m, mm, no_verdict, rule,
)

from kinds import Chute


@rule("chute.{name}", version=1, severity="error", limit=AtMost("max_fall_mm", Length, value=300, why="One step"))
def chute_{name}(chute: Chute) -> Measured:
    """Keep the fall small."""
{indent(body, "    ")}


EXAMPLES = [
    Example("Level", [draw(Chute, "C", run=[(0, 0, 200), (6, 0, 200)])]),
    Example("Ends at the bend", [draw(Chute, "C", run=[(0, 0, 1000), (3, 0, 940), (6, 0, 340), (8, 0, 740)])],
            fails("C", mm(640), at=(1, 0))),
    Example("Climbs back", [draw(Chute, "C", run=[(0, 0, 400), (1, 0, 0), (2, 0, 200), (6, 0, 200)])]{dip}),
    Example("Short dip", [draw(Chute, "C", run=[(0, 0, 400), (1, 0, 0), (2, 0, 200)])], {short}),
]
'''
        (rules / f"chute_{name}.py").write_text(source)
    result = subprocess.run(
        [Path(sys.executable).parent / "lox", "check", "--text", "."], cwd=tmp_path, text=True, capture_output=True
    )
    assert result.returncode == 0, result.stdout + result.stderr
