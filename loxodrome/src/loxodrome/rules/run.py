"""Judges a map: every thing of a kind with each rule, or after an edit only what read the change."""

from __future__ import annotations

import json
import math
import operator
import traceback
from collections.abc import Callable, Iterable, Mapping, Sequence
from contextlib import nullcontext, suppress
from pathlib import Path
from typing import Any, Literal, NotRequired, TypedDict

from loxodrome.rules import core
from loxodrome.rules.errors import NoVerdict, SchemaError, _divided_by_zero, told
from loxodrome.rules.load import Loaded, project
from loxodrome.rules.measurement import Asked, Unknown, _near, edited, raise_fault
from loxodrome.rules.quantities import Quantity, _checked_units, _rounds
from loxodrome.rules.rule import (
    Done,
    Fail,
    Gap,
    Input,
    Measured,
    Pass,
    Skip,
    _decision,
    _emitted_type,
    _numbers,
    _reasons,
    emit,
    setting,
)
from loxodrome.rules.schema import Schema, Thing, _judged

#: A report entry. Use its key to match a comparison across runs.
Said = dict[str, Any]


class Outline(TypedDict):
    """A survey boundary in whole nanodegrees, longitude first. A value such as 2.0 is valid.

    Give at least three distinct corners in `shell`. The last joins the
    first. Supply every row that touches the boundary or its interior.
    """

    shell: Sequence[tuple[float, float] | list[int] | list[float]]


class Covers(Outline):
    """Declare where the survey is complete.

    Give a common `shell`. Override it in `kinds` by table name with another
    outline or `"world"`. Use `incoming_m` for proven distance bounds in
    metres on forward links such as `frame.posts`. An omitted table stays
    unknown even if its coverage says world.
    """

    kinds: NotRequired[dict[str, Outline | Literal["world"]]]
    incoming_m: NotRequired[dict[str, float]]


#: A map as rows. What a row does not name, nobody knows.
#: `{"crs":"OGC:CRS84","slide":[{"id":"A","geometry":[[lon,lat], …]}]}`
Rows = Mapping[str, Any]


class Outcome:
    """Answers for a rule or a set of judgements.

    Read `findings` and `gaps` by comparison key. A gap means no verdict.
    Check `missing_tables` even if there are no gaps. A Judge reports one
    rule here, including when it is on trial. Read schema findings on the
    Map separately.
    """

    def __init__(self) -> None:
        #: Sorted comparison keys, with repeats. None unless recording passes.
        self.passed: list[str] | None = None
        #: Readings for recorded passes when at least one limit uses exact comparison.
        self.pass_readings: list[Said] = []
        #: Explicit skips with their reasons. None unless recording skips.
        self.skipped: list[Said] | None = None
        #: One entry per failed comparison. Keep repeated keys for repeated links.
        self.findings: list[Said] = []
        #: No verdict. Like findings, these carry a key and ordered subjects.
        self.gaps: list[Said] = []
        #: Rule and property that the data does not have, with the number of
        #: things that got no verdict for it.
        self.not_in_data: dict[tuple[str, str], int] = {}
        #: Absent starting tables and the rules that would judge their rows.
        #: The list is empty for an absent table that only a choice by id named.
        self.missing_tables: dict[str, list[str]] = {}

    def add(self, other: Outcome) -> None:
        """Append answers from other to this outcome, keeping repeated keys.

        Sum missing-column counts and merge absent-table notices by rule.
        Pass lists contribute only where recording was enabled.
        """
        if other.skipped is not None:
            if self.skipped is None:
                self.skipped = []
            self.skipped.extend(other.skipped)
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
        """Sort this outcome in place by comparison keys and return it.

        Gaps sort by rule, key, reason and subject of the missing read.
        """
        if self.skipped is not None:
            self.skipped.sort(key=lambda one: str(one["key"]))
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
    """An open map with a schema, initially empty.

    Use `Map.of_rows` for a snapshot. A judge reads the selected map on
    this thread. Call `use()` when switching between maps. Release the
    map with `close()` or `contextlib.closing`.
    """

    def __init__(self, schema: Schema) -> None:
        self.schema = schema
        self.number = core.open_map(schema.layout)

    @classmethod
    def _from_tables(
        cls,
        schema: Schema,
        batches: Sequence[object],
        rows: Rows | None,
        recover: bool,
        draw: Callable[..., object],
        blocks: Mapping[int, int] | None = None,
    ) -> Map | Said:
        """Select the finished map or return the first strict row finding."""
        try:
            data = json.dumps(rows, default=_no_json) if rows is not None else ""
            number, problem = core.open_tables(schema.layout, batches, data, recover, draw, blocks)
        except ValueError as wrong:
            raise SchemaError(str(wrong)) from None
        if problem is not None:
            finding: Said = json.loads(problem)
            return finding
        return cls._opened(schema, number)

    @classmethod
    def _opened(cls, schema: Schema, number: int) -> Map:
        edited()
        on = cls.__new__(cls)
        on.schema = schema
        on.number = number
        return on

    @property
    def findings(self) -> list[Said]:
        """Schema findings on the current map, once per broken promise."""
        self.use()
        entries: list[Said] = json.loads(core.validation(""))["findings"]
        _source_ids(entries)
        return entries

    @classmethod
    def of_rows(cls, schema: Schema, rows: Rows | str) -> Map:
        """Open a mapping or a JSON string for this schema.

        Include `"crs": "OGC:CRS84"`. Give longitude then latitude in integer
        nanodegrees. A refused snapshot raises SchemaError. A usable snapshot
        can still have rejected rows. Inspect the returned map's findings.
        """
        if not isinstance(rows, (str, Mapping)):
            raise SchemaError("Supply a JSON object of tables with a crs.")
        try:
            data = rows if isinstance(rows, str) else json.dumps(rows, default=_no_json)
        except ValueError as wrong:
            # These rows can hold themselves. Do not look through them.
            raise SchemaError(f"the data does not fit: {wrong}") from None
        try:
            number = core.open_map(schema.layout, data)
        except ValueError as wrong:
            hint = "" if isinstance(rows, str) else _no_number(rows)
            raise SchemaError(f"the data does not fit: {hint}{wrong}") from None
        return cls._opened(schema, number)

    def use(self) -> None:
        """Select this map for subsequent judgements. A closed map raises SchemaError."""
        if not core.select(self.number):
            raise SchemaError("the map is closed")

    def close(self) -> None:
        """Release this map's native storage. Do not use its handles again."""
        core.drop_map(self.number)

    def keep(
        self, path: Path | str, judges: Iterable[Judge], *, record_passes: bool = False, record_skips: bool = False
    ) -> Said:
        """Compile trusted rules and save the whole map and run at path.

        Use judges with this schema and one profile. Return the report.
        Set `record_passes` to preserve passing keys. A changed source or
        incompatible judge raises SchemaError. Treat the file as data from
        the entire map, including rows without findings.
        """
        from loxodrome.rules.keep import keep

        return keep(path, self, judges, record_passes=record_passes, record_skips=record_skips)

    def change(self, rows: Rows) -> tuple[set[int], set[int]]:
        """Apply a mapping of row replacements, additions and removals.

        Include the CRS on every edit. Give complete rows by id. Use `removed`
        for ids to delete. An empty list leaves existing rows alone. A table
        set to None withdraws the table. Rejected edits raise SchemaError.
        Check findings after accepted edits for bad rows.

        Return two sets of internal numbers, the things affected and those
        with incoming rows. These numbers belong to this map.
        """
        if not isinstance(rows, Mapping):
            raise SchemaError("Supply a JSON object of tables with a crs.")
        self.use()
        try:
            # Let the reader reject nonfinite tokens at the field that declares their type.
            data = json.dumps(rows, default=_no_json)
        except ValueError as wrong:
            raise SchemaError(f"the data does not fit: {wrong}") from None
        try:
            changed, came = core.edit(data)
        except ValueError as wrong:
            raise SchemaError(f"the data does not fit: {_no_number(rows)}{wrong}") from None
        edited()
        return set(changed), set(came)


def _no_json(value: object) -> object:
    raise SchemaError(f"the data does not fit: {value!r} is no text, number, list or None")


def _no_number(rows: Rows) -> str:
    """What JSON has no word for, such as an empty cell of a table library."""

    # Only add an id for the first bad number. A nested value in an
    # earlier field (for example a height) already has the reader's path.
    def bad(value: Any) -> bool:
        if isinstance(value, dict):
            return any(bad(v) for v in value.values())
        if isinstance(value, (list, tuple)):
            return any(bad(v) for v in value)
        return isinstance(value, float) and not math.isfinite(value)

    for kind, some in rows.items():
        for row in some if isinstance(some, (list, tuple)) else (some,):
            if not isinstance(row, dict):
                if bad(row):
                    return ""
                continue
            for name, value in row.items():
                if bad(value):
                    if isinstance(value, float) and "id" in row:
                        return f"{kind} {row['id']} has {value} as {name}. "
                    return ""
    return ""


class Judge:
    """Run one loaded rule on the selected map for its schema.

    Pass TOML text in `profile`, or leave it empty for the rule defaults.
    An incompatible declaration or profile raises SchemaError. Check
    `trial` before counting findings. Close the judge before its map.
    """

    def __init__(self, schema: Schema, rule: Loaded, profile: str = "") -> None:
        """`profile` is the text of a file that lies on top of the author settings."""
        if rule.refused:
            raise SchemaError(rule.refused)
        self.rule = rule
        self.kinds = schema.kinds
        self._selected_passes: bool | None = None
        self._selected_skips = False
        self._selected_missing: dict[str, list[str]] = {}
        self._running = False
        self.asked = Asked(schema, rule.measures, rule.rule.id, rule.times)
        try:
            self._profile, self._override = profile, ""
            self._layout = schema.layout
            self._section = rule.section(schema)
            self.number = core.open_rule(self._layout, self._section, "", profile)
            facts = json.loads(core.rule_facts(self.number))
        except ValueError as wrong:
            raise SchemaError(f"{rule.file}: {wrong}") from None
        #: Numbers of the kinds that it judges, and how many examples it has.
        self.judges: list[int] = facts["kinds"]
        self._subject_kinds = bytes(self.judges)
        self.examples: int = facts["examples"]
        #: What it says is seen, and does not count.
        self.trial: bool = facts["trial"]

    def close(self) -> None:
        """Release the native rule and its saved readings."""
        core.drop_rule(self.number)
        self.asked.stop()

    def remember(self, yes: bool = True) -> None:
        """Enable or disable reuse of measurements on this map after settings change.

        Call before judging. New inputs may require fresh readings.
        """
        core.judge_remember(self.number, yes)

    def lay(self, *, file: str = "", profile: str = "") -> None:
        """Apply new settings and a profile to this judge.

        Pass TOML text in both parameters. Empty strings restore the original
        settings without overrides. Examples still use their original defaults.
        Invalid settings raise SchemaError.
        """
        self._require_collected()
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
        """Return advice about the applied profile after judging the whole map."""
        return core.rule_notes(self.number)

    def all(self, *, record_passes: bool = False, record_skips: bool = False) -> Outcome:
        """Run this rule on every starting subject of the selected map.

        Set `record_skips=True` to include explicit skips and their reasons.
        Set `record_passes=True` to retain sorted comparison keys, including
        repeated occurrences. For a rule with an exact limit, this also
        records the values and comparison modes in `pass_readings`.
        Without recording, `passed` is None. Check gaps and
        missing tables before treating an empty finding list as success.
        A rule that stops can raise SchemaError. Test examples separately
        with `lox check`.

        In the folder from the table guide, a lone post has no neighbour.
        The clearance rule returns `Measured.nothing()`. There is no
        comparison to count as a pass.

        >>> from contextlib import closing
        >>> from pathlib import Path
        >>> from loxodrome.rules.load import Use
        >>> from loxodrome.rules.run import Map, Judge
        >>> park = Use(Path("."))
        >>> one = {"id": "P", "geometry": [0, 0]}
        >>> rows = {"crs": "OGC:CRS84", "post": [one]}
        >>> with closing(Map.of_rows(park.schema, rows)) as on:
        ...     rule = park.rule("post.clear")
        ...     with closing(Judge(on.schema, rule)) as judge:
        ...         result = judge.all(record_passes=True)
        >>> result.findings, result.gaps, result.passed
        ([], [], [])
        """
        self._require_collected()
        self._require_map()
        core.judge_skips(self.number, int(record_skips))
        if record_passes:
            core.judge_passes(self.number, 1)
        try:
            self._batch(core.subjects(self.judges))
            out = self.said()[0]
            out.missing_tables = self._missing_tables()
            return out
        finally:
            core.judge_skips(self.number, 0)
            if record_passes:
                core.judge_passes(self.number, 0)

    def _require_map(self) -> None:
        # Another schema has other tables under the same numbers.
        try:
            core.rule_texts(self.number, allow_missing_tables=True)
        except ValueError as wrong:
            raise SchemaError(str(wrong)) from None

    def _missing_tables(self) -> dict[str, list[str]]:
        return core.missing_tables([(self.rule.rule.id, self.judges)])

    def again(self, thing: int) -> tuple[Outcome, list[int]]:
        """Recheck one internal thing number and return its outcome and reads.

        The outcome names absent starting tables like `all`. A map with
        another schema raises SchemaError before anything is judged.
        The list holds internal dependency numbers for later edits. Use map
        numbers from this session, never string ids from the input.
        """
        thing = operator.index(thing)
        self._require_collected()
        core.judge_reads(self.number, 1)
        self._batch([thing], selected=True)
        return self.said()

    def some(
        self,
        things: Iterable[int] | Mapping[str, Iterable[str]],
        *,
        record_passes: bool = False,
        record_skips: bool = False,
    ) -> None:
        """Judge chosen rows against the whole map. Collect the result with `said()`.

        Give map ids by table, as in `judge.some({"post": ["A"]})`. The other
        rows stay visible to the rule and start no judgement. Each chosen row
        is judged once, even if its id is repeated. Rows in tables where this
        rule does not start are skipped, so one choice serves several rules.
        A rule on links starts from the row that names them. A rule on pairs
        of two kinds starts from the first.
        An unknown table or an id that is not on the map raises SchemaError
        before anything is judged and leaves the pending answers alone. An
        absent table is named in `missing_tables` instead.

        Internal thing numbers work too. Skip numbers outside this rule's
        current subjects. Repeated numbers are judged repeatedly.
        Named rejected rows contribute gaps either way.
        Set `record_skips=True` to include explicit skips and their reasons.
        Set `record_passes=True` to retain passing comparisons as in `all`.
        Each call also notes which starting tables the map leaves out, even
        if nothing could be selected. Read them in `missing_tables`.
        A map with another schema raises SchemaError before anything is
        judged and leaves the pending answers alone.
        Repeated calls accumulate until `said()`. Even after `some([])`,
        call `said()` before changing recording mode or calling `all`,
        `again` or `lay`. Otherwise these calls raise SchemaError.
        Pass recording leaves dependency recording unchanged.
        Selection can leave a symmetric pair without its owning end.
        """
        self._check_selection_mode(record_passes, record_skips)
        absent: dict[str, list[str]] = {}
        # Iteration may fail before we start, or run another selection on this judge.
        if isinstance(things, Mapping) and any(isinstance(table, str) for table in things):
            selected, absent = self._by_id(things)  # type: ignore[arg-type]
        else:
            selected = [operator.index(thing) for thing in things]  # type: ignore[arg-type]
        self._check_selection_mode(record_passes, record_skips)
        self._batch(selected, selected=True, record_passes=record_passes, record_skips=record_skips)
        self._selected_missing = absent | self._selected_missing

    def _by_id(self, chosen: Mapping[str, Iterable[str]]) -> tuple[list[int], dict[str, list[str]]]:
        """Numbers of the chosen rows on which this rule starts, and chosen tables that the map leaves out."""
        numbers = {kind.table: number for number, kind in enumerate(self.kinds)}
        wanted: dict[str, list[str]] = {}
        for table, ids in chosen.items():
            if table not in numbers:
                raise SchemaError(f"{table}: expected a table of {', '.join(numbers)}")
            some = list(ids) if isinstance(ids, Iterable) and not isinstance(ids, str) else None
            if some is None or not all(isinstance(id, str) for id in some):
                raise SchemaError(f"{table}: give a list of ids, and an id is a text")
            if some:
                wanted[table] = some
        self._require_map()
        absent = core.missing_tables([("", [numbers[table] for table in wanted])])
        things: dict[int, None] = {}
        strangers = []
        for table, ids in wanted.items():
            if table in absent:
                continue
            # A rejected row counts as well. It has a number and gives its gap.
            rows = {core.id_of(thing): thing for thing in core.subjects([numbers[table]])}
            strangers += [f"{table} {id}" for id in dict.fromkeys(ids) if id not in rows]
            if numbers[table] in self.judges:
                things.update((rows[id], None) for id in ids if id in rows)
        if strangers:
            raise SchemaError(f"not on the map: {', '.join(strangers)}")
        return list(things), {table: [] for table in absent}

    def _check_selection_mode(self, record_passes: bool, record_skips: bool) -> None:
        if self._selected_passes is not None and self._selected_skips != record_skips:
            raise SchemaError("Call said() before changing skip recording")
        if self._selected_passes is not None and self._selected_passes != record_passes:
            raise SchemaError("Call said() before changing pass recording")

    def _require_idle(self) -> None:
        if self._running:
            raise SchemaError("The same judge is already running")

    def _require_collected(self) -> None:
        self._require_idle()
        if self._selected_passes is not None:
            raise SchemaError("Call said() to collect the selected answers first")

    def _end_selection(self) -> None:
        # Disabling recording discards the keys, so wait until the native read.
        if self._selected_passes:
            core.judge_passes(self.number, 0)
        self._selected_passes = None
        self._selected_missing = {}
        if self._selected_skips:
            core.judge_skips(self.number, 0)
            self._selected_skips = False

    def _batch(
        self, things: list[int], *, selected: bool = False, record_passes: bool = False, record_skips: bool = False
    ) -> None:
        with project(root=self.rule.root) if self.rule.root else nullcontext():
            self._enter_batch(things, selected, record_passes, record_skips)

    def _enter_batch(self, things: list[int], selected: bool, record_passes: bool, record_skips: bool) -> None:
        # A rejected selection has not started and must leave pending answers intact.
        if selected:
            self._require_map()
            filtered = core.judge_select(self.number, self._subject_kinds, things)
            if filtered is not None:
                things = filtered
        else:
            core.judge_enter(self.number)
        self._running = True
        try:
            self._run_entered(things, selected, record_passes, record_skips)
        except BaseException:
            if selected:
                self._forget()
                self._end_selection()
            raise
        finally:
            self._running = False

    def _run_entered(self, things: list[int], selected: bool, record_passes: bool, record_skips: bool) -> None:
        try:
            if selected:
                if record_passes and self._selected_passes is None:
                    core.judge_passes(self.number, 1)
                if record_skips and self._selected_passes is None:
                    core.judge_skips(self.number, 1)
                self._selected_skips = record_skips
                self._selected_passes = record_passes
                # The map can change or close before said().
                self._selected_missing = self._selected_missing | self._missing_tables()
            with self.asked.here():
                limit = self.rule.rule.limit
                token = _emitted_type.set((limit.of or int) if limit else Pass)
                reasons = _reasons.set(self.rule.rule.reasons)
                numbers = _numbers.set(self.rule.rule.numbers)
                units = _checked_units.set(self.rule.checked_units)
                rounds = _rounds.set(self.rule.rounds)
                subject = _judged.set(-1)
                try:
                    self._some(things)
                finally:
                    _judged.reset(subject)
                    _rounds.reset(rounds)
                    _checked_units.reset(units)
                    _numbers.reset(numbers)
                    _reasons.reset(reasons)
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
        """Collect the pending outcome and any recorded dependency numbers.

        Call after `some`. This consumes the pending answers. As with `all`,
        check gaps and `missing_tables` before treating an empty finding list
        as success. The notice names each starting table that was absent when
        a selection was judged. A supplied empty table gets none. Without a
        selection, nothing was judged and the outcome is empty.
        Calling it while this judge is running raises SchemaError.
        """
        self._require_idle()
        return self._collect()

    def _collect(self) -> tuple[Outcome, list[int]]:
        missing = self._selected_missing
        try:
            said = json.loads(core.judge_said(self.number))
        except ValueError as wrong:
            raise SchemaError(str(wrong)) from None
        finally:
            self._end_selection()
        out = Outcome()
        out.skipped = said.get("skipped")
        out.passed = said.get("passed")
        out.pass_readings = said.get("pass_readings", [])
        out.findings, out.gaps = said["findings"], said["gaps"]
        _source_ids(out.findings)
        _source_ids(out.gaps)
        out.not_in_data = {(self.rule.rule.id, column): count for column, count in said["not_in_data"].items()}
        out.missing_tables = missing
        return out, said.get("reads", [])

    def _plain(self, things: tuple[Thing, ...]) -> Measured:
        declaration = self.rule.rule
        arguments: dict[str, object] = {}
        if declaration.limit:
            arguments[declaration.limit.name] = declaration.limit
        for number in declaration.numbers:
            if isinstance(number, Input):
                arguments[number.name] = setting(number.name, number.of) if number.of else setting(number.name)
            else:
                arguments[number.name] = number

        def answer(*subjects: Thing) -> Measured:
            result = self.rule.judge(*subjects, **arguments)
            if result is None:  # A bare return after emit.
                return Done()
            if isinstance(result, Gap):
                raise NoVerdict(result.reason, result.about)
            return result

        pair = declaration.pair
        if pair is None:
            return answer(*things)
        (first,) = things
        partners = _near(pair.second, first, pair.within, False, pair=True)
        assert partners is not None
        for other in partners:
            if pair.first is pair.second and not first.precedes(other):
                continue
            result = answer(first, other)
            if not isinstance(result, Done):
                emit(other, result)
        return Done()

    def _one(self, *things: Thing) -> None:
        try:
            try:
                measured = self._plain(things) if self.rule.rule.plain else self.rule.judge(*things)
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
            if isinstance(measured, (Pass, Fail, Skip)):
                for name, place in measured.shown.items():
                    self._take(core.judge_shows_said, name, place._n)
                if core.judge_decided(self.number, *_decision(measured)) < 0:
                    self._collect()
                return
            if measured.value is None:
                done = core.judge_emitted(self.number)
                if done < 0:
                    self._collect()
                elif done == 0:
                    core.judge_nothing(self.number)
                return
            value, limit = measured.value, self.rule.rule.limit
            if limit is None:
                raise self._wrong("a decision cannot give a reading")
            if type(value) is not (limit.of or int):
                raise self._wrong(f"it measured {value!r}, and {limit.name} is a {(limit.of or int).__name__}")
        except Unknown as gap:
            if core.judge_gap(self.number, gap.AS_SAID, 0, gap.said, -1) < 0:
                self._collect()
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
            self._collect()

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
    """Track rule results across edits to an open map.

    Pass loaded rules for the same schema. The first evaluation runs
    immediately. Set `record_passes=True` to keep passing keys through edits.
    Use `change` here for subsequent edits so the stored results stay current.
    Close the judges in `judges` and the map when finished.
    """

    def __init__(
        self, on: Map, rules: list[Loaded], *, record_passes: bool = False, record_skips: bool = False
    ) -> None:
        """With record_passes, keep the current comparison keys across edits."""
        self.on = on
        self._record_passes = record_passes
        self._record_skips = record_skips
        self.judges = [Judge(on.schema, rule) for rule in rules]
        self.said: dict[tuple[int, int], Outcome] = {}
        #: Those of `said` that add something to a report. Most rows add nothing.
        self._reported: dict[tuple[int, int], Outcome] = {}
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
        Collect any selection with `said()` first or the edit raises SchemaError.
        """
        for judge in self.judges:
            judge._require_collected()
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
        """Combine current rule answers. Read schema findings separately on the map.

        Only this outcome names absent starting tables. The single answers in
        `said` leave `missing_tables` empty, because an edit can supply a
        table without any of them being judged again.
        """
        out = Outcome()
        if self._record_passes:
            out.passed = []
        if self._record_skips:
            out.skipped = []
        out.findings.extend(self.on.findings)
        out.missing_tables = core.missing_tables([(judge.rule.rule.id, judge.judges) for judge in self.judges])
        for said in self._reported.values():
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
        self._reported.pop(key, None)
        judge = self.judges[index]
        if not self._applies(judge, thing):
            return
        # The other jobs of this whole-map sweep may already be up to date.
        core.judge_reads(judge.number, 1)
        if self._record_skips:
            core.judge_skips(judge.number, 1)
        if self._record_passes:
            core.judge_passes(judge.number, 1)
        try:
            judge._batch([thing])
            out, reads = judge.said()
        finally:
            if self._record_skips:
                core.judge_skips(judge.number, 0)
            if self._record_passes:
                core.judge_passes(judge.number, 0)
        self.said[key], self.reads[key] = out, reads
        if out.findings or out.gaps or out.not_in_data or out.passed or out.skipped:
            self._reported[key] = out
        for read in reads:
            self.readers.setdefault(read, set()).add(key)
