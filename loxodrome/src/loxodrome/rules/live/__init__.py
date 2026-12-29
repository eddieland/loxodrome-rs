"""An optional companion to watch, with a stricter last-good boundary for comparisons."""

from __future__ import annotations

import json
import re
import threading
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
    lock = Path(".git/index.lock")
    while True:
        current = watch.inputs()
        if previous is not None and current == dict(previous, folders=current["folders"]):
            for _ in range(5):
                index = board.requested(POLL)
                if any(current[k] != v for k, v in watch.primary().items()):
                    break
                if index is not None and older and last:
                    if not _inspect(watch, current, board, older, last, index):
                        previous = None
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
            # A loader frame precedes the real location on Python syntax errors.
            message = re.sub(r"<frozen importlib\.[^>]+>:\d+: ", "", str(problem))
            error = f"Build failed\n{message}"
            result = {"build": {"error": str(problem)}}
        diff = _diff(last.result if last else {}, result) if edition else []
        line = json.dumps(dict(result, diff=diff), ensure_ascii=False) if machine else error or _text(result, diff)

        def settled() -> bool:
            return dict(current, folders={}) == dict(watch.inputs(), folders={}) and not lock.exists()

        answer = None
        if edition:
            changes = [d for d in diff if last and d["kind"] in ("finding", "gap")]
            judge = result["judge"]
            parts = (judge, judge["tried"])
            answer = dict(
                rule=result["build"]["rule"],
                baseline=last is None,
                changes=changes,
                examples=len(result["examples"]),
                findings=sum(len(part["findings"]) for part in parts),
                gaps=sum(len(part["gaps"]) for part in parts),
                missing=judge.get("missing_tables", {}),
                skipped=sum(sum(part["not_in_data"].values()) for part in parts),
            )
        if not board.publish("ready" if edition else "error", answer, error, settled):
            continue
        previous = current
        if edition:
            older, last = last, edition
        print(line, flush=True)


def _inspect(watch: _Watch, inputs: Record, board: Board, old: Edition, new: Edition, index: int) -> bool:
    # A stateful guest may take seconds. The native map belongs to this
    # thread, so let a helper keep polling file stamps until replay returns.
    done = threading.Event()

    def guard() -> None:
        while not done.wait(POLL):
            if any(inputs[k] != v for k, v in watch.primary().items()):
                board.publish("checking")
                return

    monitor = threading.Thread(target=guard, daemon=True)
    monitor.start()
    try:
        evidence = detail(old, new, board.answer["changes"][index])
    finally:
        done.set()
        monitor.join()
    if not board.ready:
        return False
    if dict(inputs, folders={}) != dict(watch.inputs(), folders={}):
        board.publish("checking")
        return False
    board.provide(index, evidence)
    return True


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
