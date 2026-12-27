"""Give park staff a CSV of things to check from one saved night."""

import csv
import json
import sys
from pathlib import Path
from typing import TextIO


def sheet(path: Path, stream: TextIO) -> None:
    """Show the pit and the state of its search alongside inspection results."""
    run = json.loads(path.read_text())
    changes = {key: group for group in ("new", "still", "changed") for key in run["changes"][group]}
    searches = {row["id"]: row for row in run["rows"]["search"]}
    out = csv.DictWriter(
        stream,
        ["change", "status", "key", "rule", "id", "severity", "observed", "unit", "limit", "reason", "cause", "search"],
    )
    out.writeheader()
    report = run["report"]
    for prefix, part in [("", report), ("trial ", report["tried"])]:
        for status in ("findings", "gaps"):
            for item in part[status]:
                key = item["key"]
                subject = next(iter(item["subjects"]), "")
                search = searches.get(subject, {})
                out.writerow(
                    {
                        "change": changes[key],
                        "status": prefix + status,
                        "key": key,
                        "rule": item["rule"],
                        "id": search.get("pit", subject),
                        "severity": item.get("severity"),
                        "observed": item.get("measured"),
                        "unit": item.get("unit"),
                        "limit": item.get("limit", {}).get("value"),
                        "reason": item.get("detail", item.get("reason")),
                        "cause": item.get("cause"),
                        "search": search.get("state"),
                    }
                )
        for stop in part["stopped"]:
            out.writerow({"status": prefix + "stopped", "rule": stop["rule"], "reason": stop["why"]})
        for column, count in part["not_in_data"].items():
            out.writerow({"status": prefix + "not_in_data", "observed": count, "reason": column})
    for problem in report["problems"]:
        key = problem["key"]
        out.writerow({"change": changes[key], "status": "problem", "key": key, "reason": problem["text"]})
    note = run["changes"].get("survey_note", "No survey time comparison was saved.")
    for key in run["changes"]["gone"]:
        status = "fixed" if not note and key in run["changes"]["fixed"] else "unconfirmed"
        out.writerow({"change": "gone", "status": status, "key": key, "reason": note})


if __name__ == "__main__":
    sheet(Path(sys.argv[1]), sys.stdout)
