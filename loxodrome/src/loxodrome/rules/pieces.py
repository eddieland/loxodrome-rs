"""Judge snapshots in pieces with compiled rule and measurement modules."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from typing import Any

from loxodrome.rules import core
from loxodrome.rules.errors import unique_names

Record = dict[str, Any]
Owners = Mapping[str, tuple[int, int] | list[int]]


class Pieces:
    """Distribute a snapshot across jobs. Create one instance per thread.

    Give the schema layout as JSON, the compiled modules as bytes and
    the optional profile as TOML text. Use `files` for settings overrides
    and `times` for rule budget multipliers. Use the same inputs and
    `record_passes` flag for all workers and the join. Invalid examples,
    settings or deliveries can raise ValueError.
    """

    def __init__(
        self,
        layout: str,
        modules: Iterable[bytes],
        profile: str = "",
        *,
        files: Mapping[str, str] | None = None,
        times: Mapping[str, int] | None = None,
        record_passes: bool = False,
        record_skips: bool = False,
    ) -> None:
        settings = json.dumps([unique_names(files), unique_names(times), record_passes, record_skips])
        self._rules = core.Pieces(layout, list(modules), profile, settings)
        self.inputs: list[Record] = json.loads(self._rules.inputs())

    def cut(self, rows: str, cuts: list[list[int]], max_rows: int = 4096, owners: Owners | None = None) -> Record:
        """Cut at longitude and latitude boundaries in nanodegrees. Bound rows per job.

        Map selected first ids to zero-based (longitude cell, latitude cell) pairs.
        Other jobs use the first drawn position or (0, 0) for an undrawn thing.
        """
        result: Record = json.loads(self._rules.cut(rows, cuts, max_rows, json.dumps(unique_names(owners))))
        return result

    def work(self, manifest: Record, rows: list[str]) -> Record:
        """Take one manifest and its encoded rows. A missing row gives affected jobs no verdict."""
        receipt: Record = json.loads(self._rules.work(json.dumps(manifest), rows))
        return receipt

    def join(self, plan: Record, replies: Iterable[Record]) -> Record:
        """Combine receipts for a cut plan. Read both jobs and report in the result.

        Jobs follow source order. Check for missing deliveries before counting
        a disappearance as a fix.
        """
        jobs, report = json.loads(self._rules.join(json.dumps(plan), json.dumps(list(replies))))
        return {"jobs": jobs, "report": report}
