"""Run the generated functions in plain Python, before translation."""

import json
import sys
from contextlib import closing
from pathlib import Path

from loxodrome.rules.load import Use
from loxodrome.rules.run import Judge, Map

from example.judge import Lists


def main() -> None:
    for base, rows, profiles, examples in json.load(sys.stdin):
        path = Path(base)
        use = Use(path.parent.parent, path.with_suffix(".py"))
        [rule] = use.rules
        said = json.loads(rule.said(use.schema))
        said["examples"] = examples
        path.with_suffix(".py.json").write_text(json.dumps(said))
        answers = []
        with closing(Map.of_rows(use.schema, rows)) as data:
            for profile in profiles:
                out = Lists(record_passes=True)
                out.out.findings.extend(data.findings)
                with closing(Judge(use.schema, rule, profile)) as judge:
                    out.out.add(judge.all(record_passes=True))
                    assert not judge.notes()
                answers.append({**out.said(), "tried": Lists(record_passes=True).said(), "problems": [], "notes": []})
        path.with_suffix(".answers.json").write_text(json.dumps(answers))


if __name__ == "__main__":
    main()
