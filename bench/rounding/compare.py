"""Counterfactual verdicts from engine evidence. Units in base counts throughout."""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from fractions import Fraction as Q
from itertools import product
from math import inf, trunc
from pathlib import Path
from typing import Any

CHOICES = json.loads(Path(__file__).with_name("choices.json").read_text())
LENGTH = {"mm", "m", "cm", "um"}


def whole(x: float) -> int:
    """Round binary halves away from zero."""
    t = trunc(x)
    return t + (x - t >= 0.5) - (x - t <= -0.5)


def policy(mode: str, rule: str, slot: list[Any]) -> tuple[float, float, float]:
    """Step, allowance on passing side, half-width of uncertainty, all independent."""
    name, unit, direction, strict, exact, value, factor = slot
    if not unit:
        return 0, 0, 0
    if mode == "A" and not exact:
        return factor, 0, 0
    if mode == "C" and unit in LENGTH:
        return 0, 500, 0
    if mode == "D":
        # Test model only, deliberately not a certificate for arbitrary rule code.
        error = {"deg": 10, "mdeg": 10, "kg": 0.5, "g": 0.5}.get(unit, 160)
        if rule == "chute.run":
            error = 0.5
        return 0, 0, error
    if mode == "E":
        choice = CHOICES[rule][name]  # no fallback for missing declarations
        steps = (
            {"nearest mm": 1000, "nearest m": 1000000}
            if unit in LENGTH
            else (
                {"nearest deg": 1000}
                if unit in ("mdeg", "deg")
                else {"nearest kg": 1000}
                if unit in ("g", "kg")
                else {}
            )
        )
        if choice in steps:
            return steps[choice], 0, 0
        if choice != "full":
            raise ValueError((rule, name, choice))
    if mode not in "ABCDE":
        raise ValueError(mode)
    return 0, 0, 0


def aligned(step: float, factor: float, count: float, allowed: tuple[int, int] | None) -> bool:
    """Check a whole setting and every count in its inclusive range, without enumeration."""
    if step <= 0 or count * factor % step:
        return False
    if allowed is None:
        return True
    first, last = allowed
    return first <= last and first * factor % step == 0 and (first == last or factor % step == 0)


def interval(
    mode: str, rule: str, slot: list[Any], limits: Sequence[float | None] | None, bound: int, tie: str | None = None
) -> str:
    """Return P, F or G over possible unrounded completions of one reading."""
    if limits is None:
        return "P"
    name, unit, direction, strict, exact, value, factor = slot
    low, high = limits
    step, allow, error = policy(mode, rule, slot)
    low = low * factor + direction * allow
    if high is not None:
        high = high * factor - allow
        if low >= high:
            raise ValueError("allowance removes the band")
    if step:
        if low % step or (high is not None and high % step):
            raise ValueError("off-step limit")
        if high is not None and high - low < 2 * step:
            raise ValueError("no failure on this scale")
        value = whole(value / step) * step
    if tie is not None:
        assert tie in ("pass", "fail")
        # Resolve the uncertainty at each point BEFORE considering a bound.
        sign = 1 if tie == "pass" else -1
        low += sign * direction * error
        if high is not None:
            high -= sign * error
            assert high > low
        error = 0
    a = -inf if bound == -1 else value - error
    b = inf if bound == 1 else value + error
    if high is not None:
        if b <= low or a >= high:
            return "P"
        return "F" if a > low and b < high else "G"
    best, worst = (a, b) if direction == 1 else (-b, -a)
    edge = direction * low
    if best > edge or (strict and best == edge):
        return "F"
    return "P" if worst < edge or (not strict and worst == edge) else "G"


def together(results: Iterable[str]) -> str:
    """Combine slots or ends where one definite breach suffices."""
    values = set(results)
    return "F" if "F" in values else ("G" if "G" in values else "P")


def decide(mode: str, rule: str, slots: list[list[Any]], ends: list[Any], bound: int) -> str:
    """Apply one policy to all choices without mixing selector cases."""

    def end_verdict(end: list[Any]) -> str:
        cases = {
            together(
                interval(mode, rule, s, limit, bound if i == 0 else 0)
                for i, (s, limit) in enumerate(zip(slots, case, strict=True))
            )
            for case in end
        }
        return next(iter(cases)) if len(cases) == 1 else "G"

    return together(end_verdict(e) for e in ends)


def oracle(slots: list[list[Any]], ends: list[Any], bound: int) -> str:
    """Independent full-reading specification. Enumerate exact cells and assignments."""
    points = {Q(slots[0][-2])}
    if bound:
        start = next(iter(points))
        for end in ends:
            for case in end:
                if case[0]:
                    for threshold in case[0]:
                        if threshold is not None:
                            x = Q(threshold) * Q(slots[0][-1])
                            if (x - start) * bound >= 0:
                                points.add(x)
        ordered = sorted(points)
        points.update((x + y) / 2 for x, y in zip(ordered, ordered[1:]))
        points.add((max(points) if bound == 1 else min(points)) + bound)

    def accepts(s: list[Any], value: Q, limits: Sequence[float | None] | None) -> bool:
        if limits is None:
            return True
        lo, hi = limits
        count = value / Q(s[-1])
        if hi is not None:
            return count <= lo or count >= hi
        return (count == lo and not s[3]) or (count < lo if s[2] == 1 else count > lo)

    outcomes = set()
    for x, choices in product(points, product(*ends)):
        ok = all(
            accepts(s, Q(s[-2]) if j else x, limit)
            for case in choices
            for j, (s, limit) in enumerate(zip(slots, case, strict=True))
        )
        outcomes.add("P" if ok else "F")
    return next(iter(outcomes)) if len(outcomes) == 1 else "G"


def evaluate(key: str, slots: list[list[Any]], ends: list[Any], bound: int) -> tuple[str, str]:
    """Check all five answers against the full oracle."""
    rule = key.split("/")[0]
    answers = "".join(decide(mode, rule, slots, ends, bound) for mode in "ABCDE")
    truth = oracle(slots, ends, bound)
    assert answers[1] == truth, (key, slots, ends, bound, answers, truth)
    return answers, truth
