"""Run trusted generated Python source, retaining dependencies for each first subject."""

import json
import sys
from contextlib import closing
from pathlib import Path
from typing import Any

from loxodrome.rules import core
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.load import Loaded, Use
from loxodrome.rules.run import Judge, Map

from example.judge import Lists


def observe(use: Use, rule: Loaded, rows: dict[str, Any], profile: str) -> dict[str, Any]:
    with closing(Map.of_rows(use.schema, rows)) as data, closing(Judge(use.schema, rule, profile)) as judge:
        out = Lists(record_passes=True)
        out.out.findings.extend(data.findings)
        reads = {}
        try:
            out.out.add(judge.all(record_passes=True))
        except SchemaError as error:
            out.stopped.append({"rule": rule.rule.id, "why": str(error)})
            return {"report": out.said(), "reads": None}
        for subject in core.subjects(judge.judges):
            core.judge_reads(judge.number, 1)
            judge._batch([subject])
            _, seen = judge.said()
            reads[core.id_of(subject)] = sorted(core.id_of(n) for n in seen)
        return {"report": out.said(), "reads": reads}


def main() -> None:
    for base, maps, profiles in json.load(sys.stdin):
        path = Path(base)
        use = Use(path.parent.parent, path.with_suffix(".py"))
        [rule] = use.rules
        path.with_suffix(".py.json").write_text(rule.said(use.schema))
        answers = []
        for rows in maps:
            for profile in profiles:
                try:
                    answers.append(observe(use, rule, rows, profile))
                except (SchemaError, ValueError) as error:
                    answers.append({"error": str(error)})
        path.with_suffix(".answers.json").write_text(json.dumps(answers))


if __name__ == "__main__":
    main()
