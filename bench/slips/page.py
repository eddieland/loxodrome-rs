"""One small text review per rule, plus a tabulation for the study."""

from collections import Counter
from statistics import median
from typing import Any

Record = dict[str, Any]


def verdict(items: list) -> str:
    """Keep repeat answers. Silence is different from passing."""
    answers = []
    for label, value in items:
        if label == "passed":
            answers.append("Pass")
        elif label.startswith("gap "):
            answers.append("Gap " + label[4:].replace("_", " "))
        elif label == "skip":
            answers.append(f"Skip ({value})")
        elif label == "count":
            answers.append(f"{value} absent")
        elif label == "fail":
            answers.append(f"Fail ({value})")
        else:
            unit = label.split()
            bound = {"lower": "at least ", "upper": "at most "}.get(label.split(" ")[0], "")
            if bound:
                unit.pop(0)
            answers.append(f"Fail {bound}{value:g} {' '.join(unit)}".strip())
    return " + ".join(answers) or "No answer"


def picture(data: Record) -> list[str]:
    """Plot each path as connected vertices. Keep original units for exact ties."""
    lines = []
    for kind, rows in data.items():
        if not isinstance(rows, list):
            continue
        for row in rows:
            parts = [kind, row["id"]]
            if geo := row.get("geometry"):
                if isinstance(geo, dict):
                    geo = geo["shell"]
                if not isinstance(geo[0], list):
                    geo = [geo]
                points = ["(" + ",".join("?" if x is None else str(x) for x in p) + ")" for p in geo]
                parts.append(("●" if len(points) == 1 else "") + "──".join(points) + (" ↩" if kind == "pit" else ""))
            for field, value in row.items():
                if field not in ("geometry", "id"):
                    if isinstance(value, list):
                        value = "[" + ",".join(map(str, value)) + "]"
                    parts.append(f"{field}={value}")
            lines.append("  " + " ".join(parts))
    return lines or ["  ∅ Empty park"]


def page(report: Record) -> str:
    """Group equal maps while retaining every witnessed slip."""
    rows = report["slips"]
    count = Counter(r["status"] for r in rows)
    compiled = len(rows) - count["rejected"]
    lines = [
        report["file"],
        report.get("title", ""),
        f"Examples caught {count['caught']}/{compiled}   ·   {count['missed']} shown   ·   "
        f"{count['unresolved']} without a witness   ·   {count['incomplete']} incomplete   ·   "
        f"{count['rejected']} rejected",
    ]
    if count["missed"]:
        lines.append("Rule → slip   |   grid in nanodegrees, heights in mm   |   most likely first")
    maps = []
    for row in rows:
        if row["status"] != "missed":
            continue
        failure = row["failure"]
        data = failure["map"]
        if data not in maps:
            maps.append(data)
            lines.extend(["", f"Map {len(maps)}", *picture(data)])
        d = failure["differences"][0]
        lines.append(
            f"  Map {maps.index(data) + 1} · L{row['line']} · {d['key']}   "
            f"{verdict(d['expected'])} → {verdict(d['actual'])}"
        )
        lines.append(f"  If somebody had {row['change']}, this map would tell.")
        if row.get("verified"):
            lines.append("  A checked example is in the JSON.")
        else:
            lines.append("  The suggested example did not reproduce this difference.")
    return "\n".join(lines) + "\n"


def summary(reports: list[Record]) -> str:
    """Report unresolved searches separately in both denominators."""
    lines = ["file\tcaught\tmissed\tunresolved\tincomplete\trejected\tseconds"]
    total = Counter()
    for report in reports:
        counts = Counter(row["status"] for row in report["slips"])
        total.update(counts)
        values = [counts[k] for k in ("caught", "missed", "unresolved", "incomplete", "rejected")]
        lines.append("\t".join(map(str, [report["file"], *values, report["seconds"]])))
    caught = total["caught"]
    lines.append(
        f"All compiled {caught}/{total.total() - total['rejected']}   "
        f"Distinguished {caught}/{caught + total['missed']}   "
        f"Median {median(r['seconds'] for r in reports):.3f} s"
    )
    return "\n".join(lines) + "\n"
