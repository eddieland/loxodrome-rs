"""Judge a small map from a JSON file and print the report.

`python -m example.judge example/data/playground.json`, and after it a file with a profile if there is one.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from loxodrome.rules import core
from loxodrome.rules.check import check
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.limit import within
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map, Outcome

#: For one rule on the whole map.
SECONDS = 60


def judge(use: Use, rows: dict[str, Any] | str, profile: str = "") -> dict[str, Any]:
    """Findings, what could not be judged, and what is wrong with the rows themselves.

    A rule that stops is set aside, and the others go on: `stopped` says which ones and why. What rules on trial say
    stands in `tried`. `profile` is the text of a file that lies on top of those beside the rules, and `notes` says what
    is odd about it.
    """
    try:
        on = Map.of_rows(use.schema, rows)
    except SchemaError as error:
        refused: dict[str, Any] = json.loads(core.fatal(str(error).removeprefix("the data does not fit: ")))
        return refused
    counts, tried = Lists(), Lists()
    notes = core.strangers(profile, [rule.rule.id for rule in use.rules])
    for rule in use.rules:
        # The rule before may have been stopped while an example was the open map.
        on.use()
        lists = counts
        try:
            judge = Judge(use.schema, rule, profile)
            lists = tried if judge.trial else counts
            try:
                if wrong := check(use.schema, rule):
                    raise SchemaError("\n".join(wrong))
                on.use()
                with within(SECONDS, rule):
                    lists.out.add(judge.all())
                notes += [(rule.rule.id, text) for text in judge.notes()]
            finally:
                judge.close()
        except SchemaError as why:
            lists.stopped.append({"rule": rule.rule.id, "why": str(why)})
    said = {
        "problems": on.problems,
        **counts.said(),
        "tried": tried.said(),
        "notes": [{"rule": id, "text": text} for id, text in sorted(notes)],
    }
    on.close()
    return said


class Lists:
    """What rules said, in one."""

    def __init__(self) -> None:
        self.out = Outcome()
        self.stopped: list[dict[str, str]] = []

    def said(self) -> dict[str, Any]:
        """The same for a report."""
        self.out.sorted()
        absent: dict[str, int] = {}
        for (_, what), count in self.out.not_in_data.items():
            absent[what] = absent.get(what, 0) + count
        return {
            "findings": self.out.findings,
            "gaps": self.out.gaps,
            "stopped": self.stopped,
            "not_in_data": absent,
        }


if __name__ == "__main__":
    file, *profile = [Path(name).read_text(encoding="utf-8") for name in sys.argv[1:]]
    try:
        report = judge(Use(Path("example/playground")), file, *profile)
    except ValueError as why:
        sys.exit(str(why))
    print(json.dumps(report, indent=1))
    sys.exit(3 if any(p.get("fatal") for p in report["problems"]) else 1 if report["stopped"] else 0)
