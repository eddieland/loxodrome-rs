"""One park snapshot, two isolated native judgements and one decision."""

import argparse
import json
from collections import defaultdict
from pathlib import Path

from loxodrome.rules import core

from .today import HERE, OUT, RULE, Report


def _judge(pin: Report, rows: str, layout: str) -> tuple[int, Report]:
    name = f"v{pin['version']}.wasm"
    module = (OUT / name).read_bytes()
    if core.digest(module) != pin["module"]:
        raise ValueError(f"{name} differs from lock")
    kept = core.Kept.capture(layout, "", "", True, [(name, module, pin["source"], "")], rows)
    status, raw = kept.output(False)
    report = json.loads(raw)
    if status in (0, 4) and report["builds"] != {RULE: pin}:
        raise ValueError(f"{name} has the wrong build")
    if kept.unmeasured:
        report["unmeasured"] = kept.unmeasured
    return status, report


def _groups(report: Report) -> dict[str, list[Report]]:
    groups: dict[str, list[Report]] = defaultdict(list)
    for key in report["passed"]:
        groups[key].append({"state": "pass"})
    for field, state in (("findings", "finding"), ("gaps", "gap")):
        for row in report[field]:
            if row["rule"] == RULE:
                # A version bump alone does not change the observation.
                item = dict(row, state=state)
                item.pop("version", None)
                groups[row["key"]].append(item)
    return groups


def _label(row: Report) -> str:
    if row["state"] == "finding":
        return f"{row['measured']} mm · limit {row['limit']['value']} mm"
    if row["state"] == "gap":
        return f"gap · {row['reason']} ({row['about']})"
    return "pass"


def _diff(before: Report, after: Report) -> list[str]:
    left, right = _groups(before), _groups(after)
    lines = []
    for key in sorted(left.keys() | right.keys()):
        a, b = left[key], right[key]
        if a == b:
            continue
        # Identical repeated links have no separate identity. Do not invent pairings.
        if len(a) != len(b) or any(x != a[0] for x in a) or any(x != b[0] for x in b):
            lines.append(f"| `{key}` | {len(a)} observations | {len(b)} observations | review group |")
            continue
        pair = (a[0]["state"], b[0]["state"])
        change = {
            ("pass", "finding"): "new finding",
            ("finding", "pass"): "gone · pass recorded",
            ("finding", "gap"): "new gap",
            ("pass", "gap"): "new gap",
        }.get(pair, "review change")
        if pair == ("finding", "finding") and a[0]["measured"] != b[0]["measured"]:
            change = "other reading"
        count = f" × {len(a)}" if len(a) > 1 else ""
        lines.append(f"| `{key}`{count} | {_label(a[0])} | {_label(b[0])} | {change} |")
    return lines


def judge(rows: str, lock: Report) -> tuple[int, Report, str]:
    """Both roles read immutable bytes. Only the active judgement sets the gate."""
    layout = (OUT / "schema.json").read_text()
    status, active = _judge(lock["active"], rows, layout)
    one, two = (lock[role]["version"] for role in ("active", "shadow"))
    try:
        if one == two:
            raise ValueError("Select distinct versions")
        second, shadow = _judge(lock["shadow"], rows, layout)
    except (OSError, ValueError) as error:
        return status, {"active": active, "shadow_error": str(error)}, f"Shadow unavailable. {error}\n"
    bundle = {"active": active, "shadow": shadow}
    lines = [
        f"# Park supports · {RULE}",
        "",
        f"Only v{one} counts. Both versions checked the same survey.",
        "",
        "| Role | Findings | Gaps | Judge exit |",
        "| --- | ---: | ---: | ---: |",
        f"| Active v{one} | {len(active['findings'])} | {len(active['gaps'])} | {status} |",
        f"| Shadow v{two} | {len(shadow['findings'])} | {len(shadow['gaps'])} | {second} |",
        "",
    ]
    incomplete = ("problems", "stopped", "unmeasured", "not_in_data", "missing_tables")
    if not any(r.get(field) for r in (active, shadow) for field in incomplete):
        lines += [
            f"| Link | Active v{one} | Shadow v{two} | Change |",
            "| --- | --- | --- | --- |",
            *_diff(active, shadow),
            "",
            "A new pass shows what the rule change did. Nothing in the park moved.",
        ]
    else:
        lines.append("Comparison incomplete. Check coverage, problems and stops in both reports.")
    lines += [
        "",
        f"Map `{core.digest(rows.encode())}` · active `{lock['active']['module']}` "
        f"· shadow `{lock['shadow']['module']}`",
    ]
    return status, bundle, "\n".join(lines) + "\n"


def main() -> int:
    """Use today's pins, or exchange their roles without compiling."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--swap", action="store_true")
    parser.add_argument("--map", type=Path, default=HERE / "map.json")
    args = parser.parse_args()
    lock = json.loads((OUT / "lock.json").read_text())
    if args.swap:
        lock["active"], lock["shadow"] = lock["shadow"], lock["active"]
    status, bundle, page = judge(args.map.read_bytes().decode(), lock)
    (OUT / "comparison.json").write_text(json.dumps(bundle, indent=2) + "\n")
    print(page, end="")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
