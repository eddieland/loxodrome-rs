"""Run the same invariants and shrinker for every source language."""

from __future__ import annotations

import json
import math
from collections import Counter
from itertools import chain
from pathlib import Path
from time import monotonic

from loxodrome.rules import core
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.fuzz import compare
from loxodrome.rules.fuzz.maps import Layout, Record
from loxodrome.rules.fuzz.reference import Reference

CHECKS = ("repeat", "rows", "ids", "pieces", "edit", "omit", "window", "selected")


class Search:
    """One loaded program, with optional reference, for a stream of independent cases."""

    def __init__(
        self,
        layout: str,
        modules: list[bytes],
        measures: list[bytes],
        times: dict[str, int],
        file: str,
        options: Record,
    ) -> None:
        self.engine = core.Fuzzer(layout, modules, measures, times)
        sections = json.loads(self.engine.sections())
        self.layout = Layout(json.loads(layout), sections)
        self.literals = sections[0].get("literals", sections[0].get("targets"))
        self.exception_cases: list[int] = sections[0]["exception_cases"]
        self.probe_end = 0
        self.advice: dict[str, Record] = {}
        self.rule = sections[0]["rule"]
        self.id = self.rule["id"]
        limit = self.rule.get("limit", {}).get("value")
        self.unit = limit["unit"] if isinstance(limit, dict) else ""
        if file.endswith(".wasm") and sections[0].get("files"):
            file = Path(sections[0]["files"][0]).name
        self.language = Path(file).suffix if Path(file).suffix in (".py", ".ts", ".rs") else ".py"
        self.branches = core.Branches(
            layout, modules[0], measures if sections[0].get("measures") else [], file, times.get(self.id, 1)
        )
        self.options = options
        self.progress = Path(options["progress"])
        self.command = (
            Reference(options["command"], options["stream"], options["reference_seconds"])
            if options.get("command")
            else None
        )
        self.deadline = math.inf
        self.index = 0
        self.completed = 0
        self.checks = (["against"] if self.command or len(modules) > 1 else []) + [
            c for c in CHECKS if c not in options["skip"] and f"{self.id}={c}" not in options["skip"]
        ]
        self.skipped = [c for c in CHECKS if c not in self.checks]
        if not self.layout.ownership and "selected" in self.checks:
            self.checks.remove("selected")
        self.counts: Counter[str] = Counter()
        self.refused: set[int] = set()
        self.refused_checks: Counter[str] = Counter()
        self.met: set[int] = set()
        self.allowed: list[Record] = options["allowed"]
        self.used: set[int] = set()
        self.witness: tuple[int, Record, Record] | None = None

    def run(self) -> Record:
        """Stop at the first witness for this rule, then shrink only that failure."""
        result: Record = {"rule": self.id, "checks": self.counts, "seed": self.options["seed"]}
        last = 0.0
        # Keep early witnesses within the same time budget. Only append
        # exception boundaries beyond the ordinary stream.
        cases = self.options["cases"]
        sweep = self.exception_cases if self.options.get("automatic") else ()
        for i in chain(range(cases), (j for j in sweep if j >= cases)):
            start = monotonic()
            if start + last >= self.deadline:
                result["incomplete"] = "time budget exhausted"
                break
            self.index = i
            if i < cases:
                self.probe_end = i + 1
            raw = self.engine.map(self.options["seed"], i, self.options["faulty"])
            data = json.loads(raw)
            before = self._judge(data)
            # Only an explicit row finding excuses an ordinary drawing.
            # Loader errors propagate and a rule stop is still a witness.
            if before["invalid"] and not self.options["faulty"] and not before.get("stopped"):
                self.refused.add(i)
                result.setdefault("first_refusal", {"index": i, "finding": before["invalid"][0]})
                continue
            if self.options["faulty"] and not before["invalid"]:
                raise SchemaError(f"expected a schema finding for faulty case {i}")
            self.counts["calls"] += before["calls"]
            self.met.update(before["exceptions"])
            if not before.get("stopped"):
                self.branches.observe(raw)
            failure = self._check(data, before)
            self.completed += 1
            if failure:
                self.witness = (i, data, failure)
                break
            last = monotonic() - start
        result["cases"] = self.completed
        result["refused"] = len(self.refused)
        result["refused_checks"] = self.refused_checks
        exceptions = self.rule.get("exceptions", [])
        result["exceptions"] = {
            "total": len(exceptions),
            "missing": [e["where"] for i, e in enumerate(exceptions) if i not in self.met],
        }
        if self.witness:
            self.index, data, failure = self.witness
            result["failure"] = self._shrink(data, failure) | {"index": self.index}
            if error := result["failure"].get("error"):
                result["incomplete"] = error
        elif not self.options["faulty"] and result["exceptions"]["missing"] and "incomplete" not in result:
            missed = ", ".join(json.dumps(where, ensure_ascii=False) for where in result["exceptions"]["missing"])
            result["incomplete"] = f"unreached exceptions: {missed}"
            retry = min(2**32, max(2 * cases, max(self.exception_cases, default=0) + 1))
            result["action"] = f"Try again with --cases {retry}."
            if self.refused:
                result["action"] += " Check the missed selectors against the schema as well."
        elif len(self.refused) > result["cases"]:
            result.setdefault("incomplete", "the schema refused more than half the generated maps")
        elif any(n > self.counts[check] for check, n in self.refused_checks.items()):
            result.setdefault("incomplete", "the schema refused more than half the maps for a check")
        result["branches"] = json.loads(self.branches.report())
        result["intended"] = len(self.used)
        result["skipped"] = self.skipped
        result["untried"] = [c for c in self.checks if not self.counts[c]]
        result["faulty"] = self.options["faulty"]
        result["advice"] = list(self.advice.values())
        return result

    def _judge(self, data: Record, mode: str = "whole", edit: Record | str | None = None) -> Record:
        cuts: list[list[int]] = self.layout.cuts(data) if mode == "pieces" else [[], []]
        # The parent can kill this process in native code. Publish the exact
        # input before entering it, including transformed and reduced maps.
        pending = self.progress.with_suffix(".tmp")
        last = {"index": self.index, "map": data, "mode": mode, "edit": edit}
        pending.write_bytes(json.dumps({"last": last, "cases": self.completed, "refused": len(self.refused)}).encode())
        pending.replace(self.progress)
        raw = self.engine.run(json.dumps(data, sort_keys=True), mode, json.dumps(edit), cuts)
        return dict(json.loads(raw))

    def _refused_change(self, after: Record, check: str, record: bool) -> bool:
        if after.get("stopped") or not after["invalid"]:
            return False
        if record:
            self.refused_checks[check] += 1
        return True

    def _check(self, data: Record, before: Record, only: str = "") -> Record | None:
        if before.get("stopped"):
            return {"check": "stop", "actual": before, "expected": {}}
        if only == "stop":
            return None
        for check in [only] if only else self.checks:
            # A rejected source is for robustness and differential testing.
            if before["invalid"] and check not in ("against", "repeat"):
                continue
            detail: Record = {}
            undo = None
            if check == "against":
                if self.command:
                    after = self.command.ask(data, self.deadline, self.unit)
                else:
                    after = self._judge(data, "against")
            elif check == "rows":
                changed = {k: v[::-1] if isinstance(v, list) else v for k, v in data.items()}
                if changed == data:
                    continue
                after = self._judge(changed)
                detail["changed"] = changed
            elif check == "ids":
                changed, undo = self.layout.rename(data)
                if not undo:
                    continue
                after = self._judge(changed)
                detail.update(changed=changed, undo=undo)
            elif check == "edit":
                edit = self.layout.edit(data, self.index)
                if edit is None:
                    continue
                original, replacement = edit
                after = self._judge(original, "edit", replacement)
                detail.update(original=original, edit=replacement)
            elif check == "selected":
                for end, wanted in compare.selections(before, self.id).items():
                    after = self._judge(data, "selected", end)
                    if not only:
                        self.counts[check] += 1
                        self.counts["owner_not_selected"] += sum(
                            g["reason"] == "owner_not_selected" for g in after.get("gaps", [])
                        )
                    keys = [] if after.get("stopped") else compare.silent(wanted, after)
                    if keys or after.get("stopped"):
                        return {"check": check, "actual": after, "expected": before, "selected": end, "keys": keys}
                continue
            elif check == "window":
                changed, touches = self.layout.window(data, self.index)
                after = self._judge(changed)
                if self._refused_change(after, check, not only):
                    continue
                if not only:
                    self.counts[check] += 1
                    self.counts["window_smaller"] += any(len(changed[t]) < len(data[t]) for t in self.layout.fields)
                    self.counts["window_touches"] += touches
                    self.counts["window_passes"] += len(after.get("passed", []))
                    self.counts["outside_coverage"] += sum(
                        g["reason"] == "outside_coverage" for g in after.get("gaps", [])
                    )
                keys = [] if after.get("stopped") else compare.window(before, after)
                if keys or after.get("stopped"):
                    return {"check": check, "actual": after, "expected": before, "keys": keys, "changed": changed}
                continue
            elif check == "omit":
                if problem := self._omit(data, before, record=not only):
                    return problem
                continue
            else:
                after = self._judge(data, check)
            if not only:
                self.counts[check] += 1
            if after.get("stopped"):
                return {"check": check, "actual": after, "expected": before, **detail}
            # A permutation or a consistent rename preserves the whole map.
            # A refusal here is itself the contradiction, even if the rule
            # gave exactly the same answers.
            if check in ("rows", "ids") and after["invalid"]:
                return {
                    "check": check,
                    "actual": after,
                    "expected": before,
                    "change": {"part": "validity", "key": after["invalid"][0]["rule"]},
                    **detail,
                }
            if check == "against":
                differences = compare.differences(
                    before, after, self.layout.units["Length"], self.options["tolerance_mm"], bool(self.command)
                )
                unexpected = []
                for difference in differences:
                    if difference not in self.allowed:
                        unexpected.append(difference)
                    elif not only:
                        self.used.add(self.allowed.index(difference))
                if unexpected:
                    return {"check": check, "actual": before, "expected": after, "differences": unexpected}
            elif after.get("holes"):
                return {"check": check, "actual": after, "expected": before}
            elif change := compare.change(before, after, undo):
                problem = {"check": check, "actual": after, "expected": before, "change": change, **detail}
                if check == "ids" and change["part"] == "presentation":
                    if not only and check not in self.advice:
                        self.advice[check] = {
                            "check": check,
                            "index": self.index,
                            "before": before,
                            "after": after,
                            "map": data,
                            **detail,
                        }
                    continue
                return problem
            elif check == "pieces" and after["pieces"] > 1 and not only:
                self.counts["split"] += 1
        return None

    def _omit(self, data: Record, before: Record, *, record: bool) -> Record | None:
        for changed, name, owner in self.layout.omit(data, self.index):
            after = self._judge(changed)
            if self._refused_change(after, "omit", record):
                continue
            if record:
                self.counts["omit"] += 1
            if after.get("stopped"):
                keys: list[str] = []
            elif owner is not None or self.branches.asks_known():
                keys, unseen, raised = compare.omissions(before, after)
                if owner is not None:
                    # An unlocated target no longer has a pair key. A
                    # breach on another drawn pair can still settle the
                    # judgement. A pass needs an explicit drawn-only search.
                    if self.layout.drawn_only:
                        unseen += keys
                        keys = []
                    elif not self.branches.asks_known():
                        keys += compare.unexplained(before, after, owner, unseen) + raised
                        unseen, raised = [], []
                # Keep one illustration of each direction. An earlier note
                # never excuses a pass on an ordinary search.
                if record:
                    for direction, affected in (("unseen", unseen), ("raised", raised)):
                        if affected and direction not in self.advice:
                            self.advice[direction] = {
                                "check": "omit",
                                "direction": direction,
                                "index": self.index,
                                "omitted": name,
                                "keys": affected,
                                "before": before,
                                "after": after,
                                "map": data,
                                "changed": changed,
                            }
            else:
                keys = compare.flips(before, after)
            if keys or after.get("stopped"):
                return {
                    "check": "omit",
                    "actual": after,
                    "expected": before,
                    "keys": keys,
                    "omitted": name,
                    "changed": changed,
                }
        return None

    def distinguish(self, alternate: core.Fuzzer, indices: list[int]) -> Record | None:
        """Find a drawing whose Example would detect this particular change."""
        for index in indices:
            if monotonic() >= self.deadline:
                break
            self.index = index
            data = json.loads(self.engine.map(self.options["seed"], index, False))
            if failure := self._number(data, self._judge(data), alternate):
                return self._shrink(data, failure, alternate) | {"index": index}
        return None

    def _number(self, data: Record, before: Record, alternate: core.Fuzzer) -> Record | None:
        if before.get("stopped") or before["invalid"]:
            return None
        after = json.loads(alternate.run(json.dumps(data, sort_keys=True), "whole", "", [[], []]))
        if after.get("stopped"):
            return None

        # Examples can specify findings and gaps. They cannot distinguish
        # an explicit pass from an empty return or assert a missing column.
        def visible(report: Record) -> Record:
            return {"findings": report["findings"], "gaps": report["gaps"], "not_in_data": {}}

        differences = compare.differences(visible(after), visible(before), self.layout.units["Length"], 0, False)
        if not differences:
            return None
        return {"check": "number", "expected": before, "actual": after, "differences": differences}

    def _shrink(self, data: Record, failure: Record, alternate: core.Fuzzer | None = None) -> Record:
        # Greedy fixed point. Restart after each deletion because removing a
        # column or link can make a previously indispensable row redundant.
        tried = 0
        while monotonic() < self.deadline:
            for small in self.layout.smaller(data):
                if monotonic() >= self.deadline:
                    break
                tried += 1
                before = self._judge(small)
                if bool(before["invalid"]) != bool(self.options["faulty"]):
                    continue
                try:
                    if alternate is not None:
                        other = self._number(small, before, alternate)
                    else:
                        other = self._check(small, before, failure["check"])
                except SchemaError as error:
                    # A late or broken reference can't erase the original witness.
                    return failure | {"map": data, "attempts": tried, "minimal": False, "error": str(error)}
                if other and _same(failure, other):
                    data, failure = small, other
                    break
            else:
                return failure | {"map": data, "attempts": tried, "minimal": True}
        return failure | {"map": data, "attempts": tried, "minimal": False}


def _same(failure: Record, other: Record) -> bool:
    if failure["check"] != other["check"]:
        return False
    if "differences" in failure:
        first = failure["differences"][0]
        return any(
            d["key"] == first["key"]
            and all([v[0] for v in d[k]] == [v[0] for v in first[k]] for k in ("actual", "expected"))
            for d in other.get("differences", [])
        )
    if failure.get("selected") != other.get("selected"):
        return False
    if failure.get("keys"):
        return failure["keys"][0] in other.get("keys", [])
    # Reordering can move a state leak to a different row when the first
    # row is deleted. It must still give the very same kind of contradiction.
    if failure.get("change") != other.get("change"):
        if failure["check"] not in ("rows", "repeat"):
            return False
        if any(failure.get("change", {}).get(k) != other.get("change", {}).get(k) for k in ("part", "units")):
            return False
    if failure["actual"].get("holes") != other["actual"].get("holes"):
        return False

    def stop(case: Record) -> str:
        return str(case["actual"].get("stopped", "")).partition("\n")[0]

    return stop(failure) == stop(other)
