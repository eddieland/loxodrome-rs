"""Time one anonymous diagnosis at a time on the generated park cases.

Start with python -m bench.decision_reader py reports. Repeat with one quoted
answer as the final argument until done. Use a fresh reader for each session.
For pages give the reader the local HTML or an offline browser rendering.
"""

from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path


def main() -> None:
    """Measure elapsed wall time from presentation to submission, including tools."""
    submitted = time.monotonic_ns()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("language", choices=["py", "rs", "ts"])
    parser.add_argument("mode", choices=["reports", "page"])
    parser.add_argument("answer", nargs="?")
    parser.add_argument("--root", type=Path, default=Path("target/decision-trials"))
    args = parser.parse_args()
    path = args.root / f"reader-{args.language}-{args.mode}.json"
    order = list(range(1, 21))
    random.Random(917).shuffle(order)
    session = json.loads(path.read_text()) if path.exists() else {"answers": []}
    answers = session["answers"]
    if len(answers) == len(order):
        print("Done")
        return
    if args.answer:
        answers.append(
            {
                "case": order[len(answers)],
                "seconds": (submitted - session["start"]) / 1e9,
                "answer": args.answer,
            }
        )
    elif "start" in session:
        parser.error("Please submit the answer to the previous case.")
    if len(answers) == len(order):
        print("Done")
    else:
        directory = args.root.resolve() / args.language / f"{order[len(answers)]:02}"
        if args.mode == "reports":
            print("Before", (directory / "before.json").read_text(), "After", (directory / "after.json").read_text())
        else:
            print(directory / "page.html")
        session["start"] = time.monotonic_ns()
    path.write_text(json.dumps(session, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
