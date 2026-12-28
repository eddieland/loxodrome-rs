"""Require an appended migration note when a pull request edits a frozen input."""

from __future__ import annotations

import subprocess
import sys

NOTES = "docs/rule-changes.md"


def check(base: str, head: str = "HEAD") -> None:
    """Compare the proposed tree with its base. A modified old entry cannot unlock a change."""

    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], text=True)

    if not git("diff", "--no-renames", "--name-only", base, head, "--", "tests/frozen"):
        return

    def notes(tree: str) -> str:
        return git("show", f"{tree}:{NOTES}") if git("ls-tree", tree, "--", NOTES) else ""

    old, new = notes(base), notes(head)
    added = new[len(old) :] if new.startswith(old) else ""
    for line in added.splitlines():
        if line.startswith("- ") and " because " in line and " Update " in line:
            what, _, why = line[2:].partition(" because ")
            why, _, how = why.partition(" Update ")
            if all(part.strip(" .") for part in (what, why, how)):
                return
    raise SystemExit(f"Frozen rules changed. Append '- WHAT because WHY. Update HOW.' to {NOTES}.")


if __name__ == "__main__":
    check(sys.argv[1])
