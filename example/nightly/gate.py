"""Return yes (exit 0) or no (exit 1) from a saved park run."""

import json
import sys
from pathlib import Path


def ready(path: Path) -> bool:
    """A warning can stand. An error or an unanswered check holds the park."""
    run = json.loads(path.read_text())
    if not run["rows"]["pit"]:
        return False
    for part in (run["plan"], run["report"]):
        if part["problems"] or part["stopped"] or part["gaps"] or part["not_in_data"]:
            return False
        if any(item["severity"] == "error" for item in part["findings"]):
            return False
    wanted = {item["subjects"][0] for item in run["plan"]["findings"] if item["rule"] == "pit.depth"}
    searches = run["rows"]["search"]
    if {row["pit"] for row in searches} != wanted:
        return False
    passed = set(run["report"].get("passed", []))
    for row in searches:
        question = row["id"].replace("%", "%25").replace("/", "%2F").replace("@", "%40")
        if f"search.recent/{question}" not in passed:
            return False
    return True


if __name__ == "__main__":
    ok = ready(Path(sys.argv[1]))
    print("yes" if ok else "no")
    sys.exit(0 if ok else 1)
