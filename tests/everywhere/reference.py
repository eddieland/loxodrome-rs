"""Specification for the generated park language. Runs with python -I, on JSON only."""

from __future__ import annotations

import json
import sys
from collections import Counter
from fractions import Fraction
from math import floor
from typing import Any

Row = dict[str, Any]


def rounded(value: Fraction) -> int:
    """Round to nearest, away from zero at a half."""
    return (1 if value >= 0 else -1) * floor(abs(value) + Fraction(1, 2))


def steps(program: Row, value: int, n: int = 0) -> int:
    for step in program["steps"]:
        op, k = step["op"], step["k"]
        if op == "loop":
            end = min(k, n)
            value += end * (end + 1) // 2
        elif op == "floor":
            value = floor(Fraction(value, k))
        elif op == "mod":
            value -= k * floor(Fraction(value, k))
        elif op == "+":
            value += k
        elif op == "-":
            value -= k
        elif op == "*":
            value *= k
        else:
            raise ValueError(op)
    return value


def escaped(name: str) -> str:
    return "".join(f"%{ord(c):02X}" if c in "%/@#" else c for c in name)


class Gap(Exception):
    """Abort this judgement, including any pending emissions."""


class Stop(Exception):
    """Discard the rule on the whole map."""


class Park:
    def __init__(self, program: Row, rows: Row, reveal: bool, compiled: bool, typescript: bool = False) -> None:
        self.r = program
        self.kind = program["family"]
        self.limit = -(10**12) if reveal else program["limit"]
        self.compiled = compiled
        self.typescript = typescript
        self.rows = rows
        self.posts = {p["id"]: p for p in rows["post"]}
        self.pits = {p["id"]: p for p in rows["pit"]}
        self.findings: list[Row] = []
        self.missing: dict[str, str] = {}
        self.gaps: list[Row] = []
        self.passed: list[str] = []
        self.pass_readings: list[Row] = []
        self.absent: Counter[str] = Counter()
        self.reads: dict[str, list[str]] = {}

    def run(self) -> Row:
        table = "chute" if self.kind in ("guard", "units") else "slide"
        subjects = self.rows[table]
        # A missing target is a schema finding even when a guard skips that link.
        for row in subjects:
            prop = "into" if table == "chute" else "posts"
            targets = ([row[prop]] if prop in row else []) if table == "chute" else row.get(prop, [])
            for target in targets:
                if target not in (self.pits if table == "chute" else self.posts):
                    key = self.cause(row, prop)
                    self.missing[key] = target
                    self.findings.append(dict(key=key, subjects=[row["id"]], property=prop))
                    break
        schema = sorted(self.findings, key=lambda f: f["key"])
        for row in subjects:
            self.first = row["id"]
            self.seen = {self.first}
            self.key = "park.check/" + escaped(self.first)
            self.subjects = [self.first]
            try:
                self.judge(row)
            except Gap as gap:
                self.gap(gap)
            except Stop as stop:
                return {
                    "stop": stop.args[0],
                    "subject": self.first,
                    **({"findings": schema} if schema else {}),
                    **({"partner": stop.args[1]} if len(stop.args) > 1 else {}),
                }
            self.reads[self.first] = sorted(self.seen)
        return {
            "findings": sorted(self.findings, key=lambda f: f["key"]),
            "gaps": sorted(self.gaps, key=lambda g: (g["key"], g["reason"], g["about"])),
            "passed": sorted(self.passed),
            "pass_readings": sorted(self.pass_readings, key=lambda p: p["key"]),
            "not_in_data": dict(self.absent),
            "reads": self.reads,
        }

    @staticmethod
    def cause(row: Row, prop: str) -> str:
        return "schema.missing_target/" + escaped(row["id"]) + "@" + prop

    def gap(self, gap: Gap) -> None:
        reason, about, *cause = gap.args
        record = dict(key=self.key, subjects=self.subjects, reason=reason, about=about)
        if cause:
            record["cause"] = cause[0]
        if reason == "not_in_data":
            self.absent[about] += 1
        else:
            self.gaps.append(record)

    def get(self, row: Row, field: str, table: str) -> Any:
        if field in row:
            return row[field]
        if not any(field in other for other in self.rows[table]):
            owner = "frame" if table == "slide" else table
            raise Gap("not_in_data", owner + "." + field)
        why = "missing_link" if field in ("into", "posts") else "missing_value"
        raise Gap(why, field if row["id"] == self.first else row["id"])

    def depth(self, row: Row) -> Fraction | None:
        target = self.get(row, "into", "chute")
        self.seen.add(target)
        if target not in self.pits:
            raise Gap("schema", target, self.cause(row, "into"))
        value = self.get(self.pits[target], "depth", "pit")
        if value is None:
            return None
        scale = {"mm": 1000, "m": 1_000_000}[self.rows["units"]["pit"]["depth"]]
        # The map contract specifies two binary64 roundings before the
        # nearest whole micrometre. In particular 4.0005 mm falls below half.
        count = Fraction.from_float(float(value))
        product = Fraction.from_float(float(count * scale))
        return Fraction(rounded(product), 1000)

    def judge(self, row: Row) -> None:
        r = self.r
        if self.kind == "precision":
            # Math.floor uses floating-point division. The compiler refuses
            # conversion above the consecutive integer range even at an exact double.
            count = 2
            if r.get("fromPosts"):
                partners = self.get(row, "posts", "slide")
                self.seen.update(partners)
                count = len(partners)
            product = r["factor"] * count
            if self.typescript and abs(product) > 2**53:
                raise Stop("overflow")
            self.record(row, product // 2)
            return
        if self.kind == "guard":
            wet = self.get(row, "is_wet", "chute")
            condition = wet if wet == r["either"] else self.depth(row) is None
            self.record(row, steps(r, 1 if condition else 2))
            return
        if self.kind == "units":
            depth = self.depth(row)
            if depth is not None:
                self.record(row, (depth + r["offset"]) / r["factor"])
            return
        if self.kind == "near":
            # All points are on the equator within one metre. Their projected
            # distances increase strictly with absolute longitude difference.
            x = row["geometry"][0][0]
            targets = sorted(self.posts, key=lambda t: (abs(self.posts[t]["geometry"][0] - x), t))
        else:
            targets = self.get(row, "posts", "slide")
            if self.kind == "pair":
                for target in targets:
                    self.seen.add(target)
                    self.subjects = [self.first, target]
                    self.key = "park.check/" + "/".join(map(escaped, self.subjects))
                    try:
                        if target not in self.posts:
                            raise Gap("schema", target, self.cause(row, "posts"))
                        bare = self.get(self.posts[target], "age_group", "post") is None
                        self.record(row, steps(r, 1 if bare else 2))
                    except Gap as gap:
                        self.gap(gap)
                return
            for target in targets:
                if target not in self.posts:
                    self.seen.add(target)
                    raise Gap("schema", target, self.cause(row, "posts"))
        self.seen.update(targets)
        n = len(targets)
        if self.kind == "count":
            self.record(row, steps(r, n + r["start"], n))
        elif self.kind == "overflow":
            product = (n - 1) * r["factor"] ** 2
            if self.compiled and not -(2**63) <= product < 2**63:
                raise Stop("overflow")
            self.record(row, product - product)
        elif self.kind == "links":
            count = 0
            for target in targets:
                if self.get(self.posts[target], "age_group", "post") is None:
                    break
                count += 1
            self.record(row, steps(r, r["start"] + count))
        else:
            assert self.kind in ("emit", "near", "stop")
            pending: dict[str, int] = {}
            rank = r["start"]
            for target in targets:
                if target in pending:
                    raise Stop("duplicate", target)
                rank += 1
                if self.kind == "emit" and self.get(self.posts[target], "age_group", "post") is None:
                    rank += 1
                rank = pending[target] = steps(r, rank)
            for target, value in pending.items():
                self.record(row, value, target)

    def record(self, row: Row, value: Fraction | int, target: str | None = None) -> None:
        key = self.key if target is None else self.key + "@" + escaped(target)
        subjects = self.subjects if target is None else [self.first, target]
        unit = "mm" if self.kind == "units" else ""
        name = "max_depth_mm" if unit else "max_count"
        exact = self.r.get("exact", False)
        if isinstance(value, Fraction) and not exact:
            value = rounded(value)
        # Compare exactly before converting the displayed number to JSON.
        if value <= self.limit:
            self.passed.append(key)
            if exact:
                reading = dict(
                    name=name,
                    unit=unit,
                    measured=float(value),
                    comparison="exact",
                    sense="at_most",
                    limits=[{"value": self.limit}],
                )
                self.pass_readings.append(dict(key=key, readings=[reading]))
        else:
            x, y = row["geometry"][0][:2]
            self.findings.append(
                dict(
                    key=key,
                    subjects=subjects,
                    measured=float(value),
                    unit=unit,
                    at=dict(lon_ndeg=x, lat_ndeg=y),
                    name=name,
                    limit=self.limit,
                    comparison="exact" if exact else "rounded",
                )
            )


if __name__ == "__main__":
    cases = json.load(sys.stdin, parse_float=Fraction)
    predictions = []
    for r, rows, reveal in cases:
        park = Park(r, rows, reveal, False)
        source = park.run()
        wasm = Park(r, rows, reveal, True).run() if r["family"] == "overflow" else source
        ts = Park(r, rows, reveal, True, True).run() if r["family"] == "precision" else None
        predictions.append([source, wasm, ts, park.missing])
    json.dump(predictions, sys.stdout)
