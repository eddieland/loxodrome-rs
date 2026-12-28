"""Judges a map: every thing of a kind with each rule, or after an edit only what read the change."""

from __future__ import annotations

import json
import math
import traceback
from collections.abc import Callable, Iterable, Mapping, Sequence
from contextlib import suppress
from pathlib import Path
from typing import Any, Literal, TypedDict

from typing_extensions import NotRequired

from loxodrome.rules import core
from loxodrome.rules.errors import NoVerdict, SchemaError, _divided_by_zero, told
from loxodrome.rules.load import Loaded
from loxodrome.rules.measurement import Asked, Unknown, edited, raise_fault
from loxodrome.rules.quantities import Quantity
from loxodrome.rules.rule import Measured, _emitted_type, _numbers
from loxodrome.rules.schema import Schema, Thing, _judged

Said = dict[str, Any]


class Outline(TypedDict):
    """A closed shell in longitude, latitude nanodegrees."""

    shell: Sequence[tuple[int, int] | list[int]]


class Covers(Outline):
    """A map's completeness claim, with overrides and bounds on incoming links in meters."""

    kinds: NotRequired[dict[str, Outline | Literal["world"]]]
    incoming_m: NotRequired[dict[str, float]]


#: A map as rows. What a row does not name, nobody knows.
#: `{"crs":"OGC:CRS84","slide":[{"id":"A","geometry":[[lon,lat], …]}]}`
Rows = Mapping[str, Any]


class Outcome:
    """What rules said about some things."""

    def __init__(self) -> None:
        #: Sorted comparison keys, with repeats. None unless recording passes.
        self.passed: list[str] | None = None
        self.pass_readings: list[Said] = []
        self.findings: list[Said] = []
        #: No verdict. Like findings, these carry a key and ordered subjects.
        self.gaps: list[Said] = []
        #: Rule and property that the data does not have, with the number of
        #: things that got no verdict for it.
        self.not_in_data: dict[tuple[str, str], int] = {}
        #: Absent starting tables and the rules that would judge their rows.
        self.missing_tables: dict[str, list[str]] = {}

    def add(self, other: Outcome) -> None:
        """Add what was said about other things."""
        if other.passed is not None:
            if self.passed is None:
                self.passed = []
            self.passed.extend(other.passed)
            self.pass_readings.extend(other.pass_readings)
        self.findings += other.findings
        self.gaps += other.gaps
        for key, count in other.not_in_data.items():
            self.not_in_data[key] = self.not_in_data.get(key, 0) + count
        for table, rules in other.missing_tables.items():
            self.missing_tables[table] = sorted(set(self.missing_tables.get(table, ())).union(rules))

    def sorted(self) -> Outcome:
        """The same in the order of ids."""
        if self.passed is not None:
            self.passed.sort()
            self.pass_readings.sort(key=lambda one: str(one["key"]))
        self.findings.sort(key=lambda one: str(one["key"]))
        self.gaps.sort(key=lambda one: (one["rule"], one["key"], one["reason"], one["about"]))
        return self


def _source_ids(items: list[Said]) -> None:
    # The core carries decimal text so even a 64-digit table id is lossless.
    for item in items:
        for source in item.get("sources", ()):
            if source and source.pop("integer"):
                source["id"] = int(source["id"])


class Map:
    """Things on a map, in the core."""

    def __init__(self, schema: Schema) -> None:
        self.schema = schema
        self.number = core.open_map(schema.layout)

    @property
    def findings(self) -> list[Said]:
        """Schema findings on the current map, once per broken promise."""
        self.use()
        entries: list[Said] = json.loads(core.validation(""))["findings"]
        _source_ids(entries)
        return entries

    @classmethod
    def of_rows(cls, schema: Schema, rows: Rows | str) -> Map:
        """A map from rows or their original JSON, including parse errors from the shared reader."""
        made = cls(schema)
        try:
            if isinstance(rows, str):
                edited()
                core.edit(rows)
            else:
                made.change(rows)
        except ValueError as wrong:
            made.close()
            raise SchemaError(f"the data does not fit: {wrong}") from None
        except SchemaError:
            made.close()
            raise
        return made

    def use(self) -> None:
        """Make it the map that the core answers about."""
        if not core.select(self.number):
            raise SchemaError("the map is closed")

    def close(self) -> None:
        """Free its memory."""
        core.drop_map(self.number)

    def keep(self, path: Path | str, judges: Iterable[Judge], *, record_passes: bool = False) -> Said:
        """Run these judges as compiled modules, save this entire run and return its report."""
        from loxodrome.rules.keep import keep

        return keep(path, self, judges, record_passes=record_passes)

    def change(self, rows: Rows) -> tuple[set[int], set[int]]:
        """Replace, add or take away things: `{"slide": [row, …], "removed": [id, …]}`.

        On an edit, `{"crs":"OGC:CRS84","post":null}` withdraws the post table.
        Gives all things that changed, and those that rows came for. If the
        edit does not fit, the map stays as it was.
        """
        self.use()
        try:
            edited()
            changed, came = core.edit(json.dumps(rows, allow_nan=False, default=_no_json))
        except ValueError as wrong:
            raise SchemaError(f"the data does not fit: {_no_number(rows) or wrong}") from None
        return set(changed), set(came)


def _no_json(value: object) -> object:
    raise SchemaError(f"the data does not fit: {value!r} is no text, number, list or None")


def _no_number(rows: Rows) -> str:
    """What JSON has no word for, such as an empty cell of a table library."""
    for kind, some in rows.items():
        for row in some if isinstance(some, list) else ():
            for name, value in row.items() if isinstance(row, dict) else ():
                if isinstance(value, float) and not math.isfinite(value):
                    return f"{kind} {row.get('id')} has {value} as {name}. Write None for none, or leave it out"
    return ""


class Judge:
    """One rule, on the map that is in use. The core does everything but the measuring."""

    def __init__(self, schema: Schema, rule: Loaded, profile: str = "") -> None:
        """`profile` is the text of a file that lies on top of the one beside the rule."""
        self.rule = rule
        self.kinds = schema.kinds
        self.asked = Asked(schema, rule.measures, rule.rule.id, rule.times)
        try:
            self._profile, self._override = profile, ""
            self._layout = schema.layout
            self._section = rule.said(schema)
            self.number = core.open_rule(self._layout, self._section, "", profile)
            facts = json.loads(core.rule_facts(self.number))
        except ValueError as wrong:
            raise SchemaError(f"{rule.file}: {wrong}") from None
        #: Numbers of the kinds that it judges, and how many examples it has.
        self.judges: list[int] = facts["kinds"]
        self.examples: int = facts["examples"]
        #: What it says is seen, and does not count.
        self.trial: bool = facts["trial"]

    def close(self) -> None:
        """Free its memory."""
        core.drop_rule(self.number)
        self.asked.stop()

    def remember(self, yes: bool = True) -> None:
        """Keep readings on this map for later settings changes."""
        core.judge_remember(self.number, yes)

    def lay(self, *, file: str = "", profile: str = "") -> None:
        """Replace settings, leaving examples on the original defaults."""
        try:
            new = core.open_rule(self._layout, self._section, file, profile)
        except ValueError as wrong:
            raise SchemaError(str(wrong)) from None
        core.judge_reuse(self.number, new)
        core.drop_rule(self.number)
        self.number = new
        self._profile, self._override = profile, file
        self.trial = json.loads(core.rule_facts(new))["trial"]

    def notes(self) -> list[str]:
        """What somebody should know who laid a profile on it. Ask after the whole map is judged."""
        return core.rule_notes(self.number)

    def all(self, *, record_passes: bool = False) -> Outcome:
        """Judge the whole map. Ask `check` about the rule before you believe it."""
        try:
            core.rule_texts(self.number)
        except ValueError as wrong:
            raise SchemaError(str(wrong)) from None
        if record_passes:
            core.judge_passes(self.number, 1)
        try:
            self._batch(core.subjects(self.judges))
            out = self.said()[0]
            out.missing_tables = core.missing_tables([(self.rule.rule.id, self.judges)])
            return out
        finally:
            if record_passes:
                core.judge_passes(self.number, 0)

    def again(self, thing: int) -> tuple[Outcome, list[int]]:
        """Judge one thing, and say what it read."""
        core.judge_reads(self.number, 1)
        self.some([thing])
        return self.said()

    def some(self, things: Iterable[int]) -> None:
        """Judge some things. What comes of it waits for `said`."""
        self._batch(list(things), selected=True)

    def _batch(self, things: list[int], *, selected: bool = False) -> None:
        core.judge_enter(self.number, things if selected else None)
        try:
            with self.asked.here():
                token = _emitted_type.set(self.rule.rule.limit.of or int)
                numbers = _numbers.set(self.rule.rule.numbers)
                subject = _judged.set(-1)
                try:
                    self._some(things)
                finally:
                    _judged.reset(subject)
                    _numbers.reset(numbers)
                    _emitted_type.reset(token)
        finally:
            core.judge_leave(self.number)

    def _some(self, things: Iterable[int]) -> None:
        rule, kinds = self.number, self.kinds
        for number in things:
            _judged.set(number)
            for at in range(core.judge_begin(rule, number)):
                other = core.judge_at(rule, number, at)
                if other < -1:
                    continue
                first = kinds[core.kind(number)](number)
                self._one(first) if other < 0 else self._one(first, kinds[core.kind(other)](other))

    def said(self) -> tuple[Outcome, list[int]]:
        """What the rule said since the last time, and what it read for that if somebody asked."""
        try:
            said = json.loads(core.judge_said(self.number))
        except ValueError as wrong:
            raise SchemaError(str(wrong)) from None
        out = Outcome()
        out.passed = said.get("passed")
        out.pass_readings = said.get("pass_readings", [])
        out.findings, out.gaps = said["findings"], said["gaps"]
        _source_ids(out.findings)
        _source_ids(out.gaps)
        out.not_in_data = {(self.rule.rule.id, column): count for column, count in said["not_in_data"].items()}
        return out, said.get("reads", [])

    def _one(self, *things: Thing) -> None:
        try:
            try:
                measured = self.rule.judge(*things)
            finally:
                raise_fault()
            if core.read_status() == 1:
                core.judge_nothing(self.number)
                return
            if core.read_status() == 2:
                raise self._wrong("invalid or expired geometry view")
            if not isinstance(measured, Measured):
                name = self.rule.judge.__name__
                raise self._wrong(f"`{name}` in {self.rule.file} gave {measured!r}. Give back `Measured(…)`")
            if measured.value is None:
                done = core.judge_emitted(self.number)
                if done < 0:
                    self.said()
                elif done == 0:
                    core.judge_nothing(self.number)
                return
            value, limit = measured.value, self.rule.rule.limit
            if type(value) is not (limit.of or int):
                raise self._wrong(f"it measured {value!r}, and {limit.name} is a {(limit.of or int).__name__}")
        except Unknown as gap:
            if core.judge_gap(self.number, gap.AS_SAID, 0, gap.said, -1) < 0:
                self.said()
            return
        except NoVerdict as gap:
            about = gap.about.id if isinstance(gap.about, Thing) else str(gap.about)
            self._take(core.judge_gap_said, gap.reason, about)
            return
        except SchemaError:
            if core.read_status() == 1:
                core.judge_nothing(self.number)
                return
            self._forget()
            raise
        except Exception as wrong:
            if core.read_status() == 1:
                core.judge_nothing(self.number)
                return
            if _divided_by_zero(wrong):
                self._take(core.judge_gap_said, "arithmetic", things[0].id)
                return
            # What lies in the frames that have ended is no use, and can belong to this thread.
            traceback.clear_frames(wrong.__traceback__)
            on = " and ".join(repr(thing) for thing in things)
            raise self._wrong(f"it stopped at {on}. {told(wrong)}") from wrong
        for name, place in measured.shown.items():
            self._take(core.judge_shows_said, name, place._n)
        base = value._base if isinstance(value, Quantity) else value
        measured._send_bound()
        if core.judge_measured(self.number, base, -1 if measured.place is None else measured.place._n) < 0:
            self.said()

    def _take(self, tell: Callable[..., None], *answer: Any) -> None:
        try:
            tell(self.number, *answer)
        except ValueError as wrong:
            raise self._wrong(str(wrong)) from None

    def _wrong(self, text: str) -> SchemaError:
        self._forget()
        return SchemaError(f"{self.rule.rule.id}: {text}")

    def _forget(self) -> None:
        """What was said before the rule stopped is not the whole answer."""
        with suppress(ValueError):
            core.judge_said(self.number)


class Live:
    """A map that is edited. It keeps what each judgement read, so an edit asks only those again."""

    def __init__(self, on: Map, rules: list[Loaded], *, record_passes: bool = False) -> None:
        """With record_passes, keep the current comparison keys across edits."""
        self.on = on
        self._record_passes = record_passes
        self.judges = [Judge(on.schema, rule) for rule in rules]
        self.said: dict[tuple[int, int], Outcome] = {}
        self.reads: dict[tuple[int, int], list[int]] = {}
        #: Judgements that read a thing.
        self.readers: dict[int, set[tuple[int, int]]] = {}
        #: Judgements of an edit that a rule stopped, with what they said before. The next edit makes them again.
        self.left: dict[tuple[int, int], Outcome] = {}
        on.use()
        for index, judge in enumerate(self.judges):
            for number in core.subjects(judge.judges):
                self._judge(index, number)

    def change(self, rows: Rows) -> dict[tuple[int, int], Outcome]:
        """Apply an edit. Gives the judgements that were made again, by number of the rule and of the thing.

        With each comes what it said before. `said` has what it says now, if the thing is still there. If a rule
        stops, the edit holds, and the next one also gives what this one could not.
        """
        changed, came = self.on.change(rows)
        again = {one for thing in changed for one in self.readers.get(thing, ())}
        for index, judge in enumerate(self.judges):
            # Something can have come to where a judgement looked, and it did not read that.
            near = {one for thing in changed for one in core.judge_near(judge.number, thing)}
            again |= {one for thing in near for one in self.readers.get(thing, ()) if one[0] == index}
            again |= {(index, thing) for thing in came if self._applies(judge, thing)}
        before = {one: self.said.get(one, Outcome()) for one in sorted(again)} | self.left
        self.left = before
        for index, thing in before:
            self._judge(index, thing)
        self.left = {}
        return before

    def outcome(self) -> Outcome:
        """Everything that holds now."""
        out = Outcome()
        if self._record_passes:
            out.passed = []
        out.findings.extend(self.on.findings)
        out.missing_tables = core.missing_tables([(judge.rule.rule.id, judge.judges) for judge in self.judges])
        for said in self.said.values():
            out.add(said)
        return out.sorted()

    def _applies(self, judge: Judge, thing: int) -> bool:
        kind = core.kind(thing)
        if kind >= 0:
            return kind in judge.judges
        return thing in core.subjects(judge.judges)

    def _judge(self, index: int, thing: int) -> None:
        key = (index, thing)
        for read in self.reads.pop(key, ()):
            self.readers[read].discard(key)
        self.said.pop(key, None)
        judge = self.judges[index]
        if not self._applies(judge, thing):
            return
        # The other jobs of this whole-map sweep may already be up to date.
        core.judge_reads(judge.number, 1)
        if self._record_passes:
            core.judge_passes(judge.number, 1)
        judge._batch([thing])
        out, reads = judge.said()
        self.said[key], self.reads[key] = out, reads
        for read in reads:
            self.readers.setdefault(read, set()).add(key)
