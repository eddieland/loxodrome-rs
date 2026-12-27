"""Run the same invariants and shrinker for every source language."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from time import monotonic

from loxodrome.rules import core
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.fuzz import compare
from loxodrome.rules.fuzz.maps import Layout, Record

CHECKS = ("repeat", "rows", "ids", "pieces", "edit", "omit")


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
        self.rule = sections[0]["rule"]
        self.id = self.rule["id"]
        limit = self.rule["limit"]["value"]
        self.unit = limit["unit"] if isinstance(limit, dict) else ""
        if file.endswith(".wasm") and sections[0].get("files"):
            file = Path(sections[0]["files"][0]).name
        self.language = Path(file).suffix if Path(file).suffix in (".py", ".ts", ".rs") else ".py"
        self.branches = core.Branches(
            layout, modules[0], measures if sections[0].get("measures") else [], file, times.get(self.id, 1)
        )
        self.options = options
        self.command = options.get("command")
        self.deadline = options["deadline"]
        self.index = 0
        self.checks = (["against"] if self.command or len(modules) > 1 else []) + [
            c for c in CHECKS if c not in options["skip"] and f"{self.id}={c}" not in options["skip"]
        ]
        self.counts: Counter[str] = Counter()
        self.met: set[int] = set()
        self.allowed: list[Record] = options["allowed"]
        self.used: set[int] = set()
        self.witness: tuple[int, Record, Record] | None = None

    def run(self) -> Record:
        """Stop at the first witness for this rule, then shrink only that failure."""
        result: Record = {"rule": self.id, "checks": self.counts, "cases": 0, "seed": self.options["seed"]}
        last = 0.0
        for i in range(self.options["cases"]):
            start = monotonic()
            if start + last >= self.deadline:
                result["incomplete"] = "time budget exhausted"
                break
            self.index = i
            raw = self.engine.map(self.options["seed"], i, self.options["faulty"])
            data = json.loads(raw)
            before = self._judge(data)
            if bool(before["invalid"]) != self.options["faulty"]:
                raise SchemaError(f"unexpected schema validation for case {i} {before['invalid'][:1]}")
            result["cases"] += 1
            self.counts["calls"] += before["calls"]
            self.met.update(before["exceptions"])
            if not before.get("stopped"):
                self.branches.observe(raw)
            failure = self._check(data, before)
            if failure:
                self.witness = (i, data, failure)
                break
            last = monotonic() - start
        if self.witness:
            self.index, data, failure = self.witness
            result["failure"] = self._shrink(data, failure) | {"index": self.index}
            if error := result["failure"].get("error"):
                result["incomplete"] = error
        exceptions = self.rule.get("exceptions", [])
        result["exceptions"] = {
            "total": len(exceptions),
            "missing": [e["where"] for i, e in enumerate(exceptions) if i not in self.met],
        }
        result["branches"] = json.loads(self.branches.report())
        result["intended"] = len(self.used)
        result["skipped"] = [c for c in CHECKS if c not in self.checks]
        result["untried"] = [c for c in self.checks if not self.counts[c]]
        result["faulty"] = self.options["faulty"]
        return result

    def _judge(self, data: Record, mode: str = "whole", edit: Record | None = None) -> Record:
        cuts: list[list[int]] = self.layout.cuts(data) if mode == "pieces" else [[], []]
        raw = self.engine.run(json.dumps(data, sort_keys=True), mode, json.dumps(edit), cuts)
        return dict(json.loads(raw))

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
                    timeout = max(0.01, min(3.0, self.deadline - monotonic()))
                    after = compare.program(self.command, json.dumps(data, sort_keys=True), timeout, self.unit)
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
            elif check == "omit":
                for changed, name in self.layout.omit(data, self.index):
                    after = self._judge(changed)
                    if not only:
                        self.counts[check] += 1
                    keys = [] if after.get("stopped") else compare.flips(before, after)
                    if keys or after.get("stopped"):
                        return {
                            "check": check,
                            "actual": after,
                            "expected": before,
                            "keys": keys,
                            "omitted": name,
                            "changed": changed,
                        }
                continue
            else:
                after = self._judge(data, check)
            if not only:
                self.counts[check] += 1
            if after.get("stopped"):
                return {"check": check, "actual": after, "expected": before, **detail}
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
                if not only and check == "ids" and change["part"] in ("details", "position"):
                    # Equal-distance ties can move a pin or a name. Keep the
                    # witness, but give the stream a chance to change a verdict.
                    if self.witness is None or (change.get("visible") and not self.witness[2]["change"].get("visible")):
                        self.witness = (self.index, data, problem)
                    continue
                return problem
            elif check == "pieces" and after["pieces"] > 1 and not only:
                self.counts["split"] += 1
        return None

    def _shrink(self, data: Record, failure: Record) -> Record:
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
