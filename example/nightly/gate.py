"""Return yes (exit 0) or no (exit 1) from a saved park run. Explain on stderr."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any


def _key(rule: str, subject: str) -> str:
    return rule + "/" + subject.replace("%", "%25").replace("/", "%2F").replace("@", "%40").replace("#", "%23")


def _hold(run: dict[str, Any], part: str, rule: str, allowed: set[str]) -> str:
    report = run[part]
    state = run["finished"].get(part, {}).get(rule)
    for results in (report, report["tried"]):
        for stop in results["stopped"]:
            if stop["rule"] == rule:
                return f"{rule} stopped or was set aside. {stop['why']}"
    if state == "trial":
        return f"{rule} is on trial."
    kind = run["rule_kinds"].get(rule)
    if state != "active" or not kind or rule not in run["versions"]["rules"]:
        return f"{rule} was set aside or never finished."
    for gap in report["gaps"]:
        if gap["rule"] == rule:
            return f"{gap['key']} has no verdict ({gap['reason']})."
    if "passed" not in report:
        return f"{rule} has no record of passes."
    keys = {key for key in report["passed"] if key.startswith(rule + "/")}
    for item in report["findings"]:
        if item["rule"] == rule:
            if item["severity"] == "error" or rule == "search.recent":
                return f"{item['key']} failed ({item['severity']})."
            keys.add(item["key"])

    rows = run["rows"].get(kind)
    if rows is None:
        return f"{rule} lacks the {kind} table."
    if rows and not keys:
        reason = f"{rule} was off or made no comparison despite rows in {kind}."
        if rule not in allowed:
            return reason
        print(f"{part} — {reason} Allowed by name.", file=sys.stderr)
        return ""
    for row in rows:
        # A mat has no sand. Missing depth on sand still needs an answer.
        if rule == "pit.depth" and "depth" in row and row["depth"] is None:
            continue
        key = _key(rule, row["id"])
        if key not in keys:
            return f"{key} has no active comparison."
    return ""


def ready(path: Path, required: Iterable[str] = (), *, allow_off: Iterable[str] = ()) -> bool:
    """Check the folder's saved requirements and any additional rules named by the caller."""
    run = json.loads(path.read_text())
    rules = set(run.get("required", [])) | set(required)
    allowed = set(allow_off)
    reasons = []
    if not rules or "finished" not in run or "rule_kinds" not in run:
        print("Missing required rules or evidence of which rules finished.", file=sys.stderr)
        return False
    if allowed - rules:
        reasons.append(f"Unknown allowance for {', '.join(sorted(allowed - rules))}.")
    if not run["rows"].get("pit"):
        reasons.append("The survey has no pits.")
    for part in ("plan", "report"):
        report = run[part]
        if report["problems"] or report["not_in_data"]:
            reasons.append(f"The {part} has a map problem or missing columns.")
        for item in report["findings"]:
            if item["rule"].startswith("schema.") and item["severity"] == "error":
                reasons.append(f"{item['key']} has a schema error.")
        for rule in sorted(rules if part == "report" else rules & {"pit.depth"}):
            if reason := _hold(run, part, rule, allowed):
                reasons.append(f"{part} — {reason}")
    if "search.recent" in rules:
        wanted = {item["subjects"][0] for item in run["plan"]["findings"] if item["rule"] == "pit.depth"}
        if {row["pit"] for row in run["rows"].get("search", [])} != wanted:
            reasons.append("search.recent lacks the planned set of inspection requests.")
    for reason in reasons:
        print(reason, file=sys.stderr)
    return not reasons


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--require", action="append", default=[], help="require an additional rule by name")
    parser.add_argument("--allow-off", action="append", default=[], help="allow a named rule to make no comparisons")
    args = parser.parse_args()
    ok = ready(args.run, args.require, allow_off=args.allow_off)
    print("yes" if ok else "no")
    sys.exit(0 if ok else 1)
