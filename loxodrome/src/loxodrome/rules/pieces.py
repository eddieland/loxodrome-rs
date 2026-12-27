"""Judge snapshots in pieces with compiled rule and measurement modules."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from typing import Any

from loxodrome.rules import core

Record = dict[str, Any]


class Pieces:
    """One set per thread. Bad examples, settings or deliveries raise ValueError."""

    def __init__(
        self,
        layout: str,
        modules: Iterable[bytes],
        profile: str = "",
        *,
        files: Mapping[str, str] | None = None,
        times: Mapping[str, int] | None = None,
        record_passes: bool = False,
    ) -> None:
        settings = json.dumps([dict(files or {}), dict(times or {}), record_passes])
        self._rules = core.Pieces(layout, list(modules), profile, settings)
        self.inputs: list[Record] = json.loads(self._rules.inputs())

    def cut(self, rows: str, cuts: list[list[int]], max_rows: int = 4096) -> Record:
        """Plan jobs by longitude and latitude cuts in units of 10⁻⁹ degrees. Bound rows per job."""
        result: Record = json.loads(self._rules.cut(rows, cuts, max_rows))
        return result

    def work(self, manifest: Record, rows: list[str]) -> Record:
        """Take one manifest and its encoded rows. A missing row gives affected jobs no verdict."""
        receipt: Record = json.loads(self._rules.work(json.dumps(manifest), rows))
        return receipt

    def join(self, plan: Record, replies: Iterable[Record]) -> Record:
        """Get jobs in source order and the report, including any holes in delivery."""
        jobs, report = json.loads(self._rules.join(json.dumps(plan), json.dumps(list(replies))))
        return {"jobs": jobs, "report": report}
