"""Judge a small map from a JSON file and print the report.

`python -m example.judge example/data/playground.json`, and after it a file with a profile if there is one.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from loxodrome.rules import core
from loxodrome.rules.check import diagnostics
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.limit import within
from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map, Outcome

#: For one rule on the whole map.
SECONDS = 60


def judge(
    use: Use,
    rows: dict[str, Any] | str,
    profile: str = "",
    *,
    record_passes: bool = False,
    record_skips: bool = False,
    finished: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Findings, what could not be judged, and what is wrong with the rows themselves.

    A rule that stops is set aside, and the others go on: `stopped` says which ones and why. What rules on trial say
    stands in `tried`. `profile` is the text of a file that lies on top of those beside the rules, and `notes` says what
    is odd about it. Supply an empty `finished` to record even the rules that finished without a verdict.
    """
    try:
        on = Map.of_rows(use.schema, rows)
    except SchemaError as error:
        text = rows if isinstance(rows, str) else json.dumps(rows)
        why = str(error).removeprefix("the data does not fit: ")
        refused: dict[str, Any] = json.loads(core.fatal(why, use.schema.layout, text))
        if record_passes:
            refused["passed"] = []
            refused["tried"]["passed"] = []
        if record_skips:
            refused["skipped"] = []
            refused["tried"]["skipped"] = []
        return refused
    counts, tried = Lists(record_passes, record_skips), Lists(record_passes, record_skips)
    accepted: dict[str, list[int]] = {}
    checks = json.loads(core.validation(profile))
    counts.out.findings.extend(checks["findings"])
    notes = core.strangers(profile, [rule.rule.id for rule in use.rules] + checks["ids"])
    notes.extend((name, text) for name, text in checks["notes"])
    for rule in use.rules:
        # The rule before may have been stopped while an example was the open map.
        on.use()
        lists = counts
        try:
            judge = Judge(use.schema, rule, profile)
            lists = tried if judge.trial else counts
            try:
                if rule.rule.id in accepted:
                    raise SchemaError(
                        f"another rule is called {rule.rule.id} too. Give one of them another id",
                        code=core.diagnostic("Duplicate"),
                    )
                if wrong := diagnostics(use.schema, rule):
                    raise SchemaError("\n".join(one.message for one in wrong), code=wrong[0].code)
                accepted[rule.rule.id] = judge.judges
                on.use()
                with within(SECONDS, rule):
                    lists.out.add(judge.all(record_passes=record_passes, record_skips=record_skips))
                notes += [(rule.rule.id, text) for text in judge.notes()]
                if finished is not None:
                    finished[rule.rule.id] = "trial" if judge.trial else "active"
            finally:
                judge.close()
        except SchemaError as why:
            lists.stopped.append(
                {"rule": rule.rule.id, "why": str(why), "code": why.code or core.diagnostic("Exception")}
            )
    said = {
        "problems": [],
        "builds": {r.rule.id: {"version": r.rule.version, "source": r.source} for r in use.rules},
        **counts.said(),
        "tried": tried.said(),
        "notes": [{"rule": id, "text": text} for id, text in sorted(notes)],
    }
    on.use()
    if missing := core.missing_tables(list(accepted.items())):
        said["missing_tables"] = missing
    on.close()
    return said


class Lists:
    """What rules said, in one."""

    def __init__(self, record_passes: bool = False, record_skips: bool = False) -> None:
        self.out = Outcome()
        if record_passes:
            self.out.passed = []
        if record_skips:
            self.out.skipped = []
        self.stopped: list[dict[str, str]] = []

    def said(self) -> dict[str, Any]:
        """The same for a report."""
        self.out.sorted()
        absent: dict[str, int] = {}
        for (_, what), count in self.out.not_in_data.items():
            absent[what] = absent.get(what, 0) + count
        return {
            **({"skipped": self.out.skipped} if self.out.skipped is not None else {}),
            **({"passed": self.out.passed} if self.out.passed is not None else {}),
            **({"pass_readings": self.out.pass_readings} if self.out.pass_readings else {}),
            "findings": self.out.findings,
            "gaps": self.out.gaps,
            "stopped": self.stopped,
            "not_in_data": absent,
            **({"not_in_data_code": core.diagnostic("NotInData")} if absent else {}),
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Exit codes in priority order are 2 for setup, 3 for a refused map, 1 for a rule set aside, "
        "4 for findings and 0 otherwise. Trial rules do not count.",
    )
    parser.add_argument("map", type=Path)
    parser.add_argument("profile", type=Path, nargs="?")
    parser.add_argument("--record-passes", action="store_true")
    parser.add_argument("--record-skips", action="store_true")
    args = parser.parse_args()
    try:
        profile = args.profile.read_text(encoding="utf-8") if args.profile else ""
        use = Use(Path("example/playground"))
        core.strangers(profile, [])
    except (OSError, ValueError, SchemaError) as why:
        parser.error(str(why))
    try:
        file = args.map.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as why:
        report = json.loads(core.fatal(str(why)))
        if args.record_passes:
            report["passed"] = []
            report["tried"]["passed"] = []
        if args.record_skips:
            report["skipped"] = []
            report["tried"]["skipped"] = []
    else:
        report = judge(use, file, profile, record_passes=args.record_passes, record_skips=args.record_skips)
    print(json.dumps(report, indent=1))
    if any(p.get("fatal") for p in report["problems"]):
        sys.exit(3)
    if report["stopped"]:
        sys.exit(1)
    sys.exit(4 if report["findings"] else 0)
