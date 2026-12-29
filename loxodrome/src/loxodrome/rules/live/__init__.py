"""An optional companion to watch, with a stricter last-good boundary for comparisons."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from loxodrome.rules.errors import SchemaError
from loxodrome.rules.watch import POLL, _Changed, _diff, _text, _Watch

from .evidence import Edition, detail
from .server import Board, launch, serve

Record = dict[str, Any]


def run(watch: _Watch, machine: bool) -> int:
    """Run the ordinary judge. Only repeat a selected call after the report has settled."""
    board = Board(str(watch.file), str(watch.rows))
    watch.compiler.page = True
    with serve(board) as url:
        launch(url)
        return _follow(watch, board, machine)


def _follow(watch: _Watch, board: Board, machine: bool) -> int:
    previous: Record | None = None
    older: Edition | None = None
    last: Edition | None = None
    changes: list[Record] = []
    lock = Path(".git/index.lock")
    while True:
        current = watch.inputs()
        if previous is not None and current == dict(previous, folders=current["folders"]) and not lock.exists():
            for _ in range(5):
                index = board.requested(POLL)
                if any(current[k] != v for k, v in watch.primary().items()) or lock.exists():
                    break
                if index is not None and older and last:
                    evidence = detail(older, last, changes[index])
                    if current == watch.inputs() and not lock.exists():
                        board.provide(index, evidence)
                    break
            continue

        if previous is not None:
            board.publish("checking")
            previous = None
        time.sleep(POLL)
        if current != watch.inputs() or lock.exists():
            continue
        edition = None
        try:
            result = watch.evaluate(current)
            error = _error(result)
            if not error:
                edition = Edition.capture(watch, current, result)
        except _Changed:
            continue
        except (SchemaError, ValueError, OSError) as problem:
            error = f"Build failed\n{problem}"
            result = {"build": {"error": str(problem)}}
        diff = _diff(last.result if last else {}, result) if edition else []
        line = json.dumps(dict(result, diff=diff), ensure_ascii=False) if machine else _text(result, diff)
        if dict(current, folders={}) != dict(watch.inputs(), folders={}) or lock.exists():
            continue
        previous = current
        if edition:
            older, last = last, edition
            changes = [d for d in diff if older and d["kind"] in ("finding", "gap")]
            judge = result["judge"]
            parts = (judge, judge["tried"])
            board.publish(
                "ready",
                dict(
                    rule=result["build"]["rule"],
                    baseline=older is None,
                    changes=changes,
                    examples=len(result["examples"]),
                    findings=sum(len(part["findings"]) for part in parts),
                    gaps=sum(len(part["gaps"]) for part in parts),
                    missing=judge.get("missing_tables", {}),
                    skipped=sum(sum(part["not_in_data"].values()) for part in parts),
                ),
            )
        else:
            board.publish("error", error=error)
        print(line, flush=True)


def _error(result: Record) -> str:
    report = result["judge"]
    if report["problems"]:
        return "Map refused\n" + str(report["problems"][0]["text"])
    failed = [f"{name}: {error}" for name, errors in result["examples"].items() for error in errors]
    if failed:
        return "Examples failed\n" + "\n".join(failed)
    for part in (report, report["tried"]):
        if part["stopped"]:
            return "Rule stopped\n" + str(part["stopped"][0]["why"])
    return ""
