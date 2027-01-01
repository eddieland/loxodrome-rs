"""The table in docs/command.md says how each command ends now. What 0.2.0 did is printed by `tests.exit_codes`."""

import re
from pathlib import Path

from tests import exit_codes


def test_the_table_in_the_docs_has_the_codes_of_today(tmp_path: Path) -> None:
    text = Path("docs/command.md").read_text().split("### Changed since 0.2.0\n")[1]
    head, _, *rows = [line.strip()[1:-1].split("|") for line in text.splitlines() if line.startswith("|")]
    said = {
        (kind.strip(), beside.strip(), command): int(now)
        for first, *cells in rows
        for kind in first.split("<br>")
        for beside, cell in zip(head[1:], cells, strict=True)
        for names, now in re.findall(r"((?:`[a-z-]+` )+)\d → (\d)", cell)
        for command in re.findall(r"`(.+?)`", names)
    }
    assert len(said) > 150
    found = exit_codes.codes([exit_codes.LOX], tmp_path, list(said))
    assert {key: code for key, (code,) in found.items()} == said
