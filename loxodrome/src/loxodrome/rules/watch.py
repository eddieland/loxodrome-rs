"""Build one rule in private and compare successive native judgements."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import select
import signal
import sys
import threading
import time
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from tempfile import TemporaryDirectory
from types import FrameType
from typing import Any

from loxodrome.rules import build, core, watch_process
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.watch_build import Compiler, Module
from loxodrome.rules.watch_inputs import Inputs
from loxodrome.rules.watch_rust import tool_paths

Record = dict[str, Any]
POLL = 0.008


def run(args: argparse.Namespace) -> int:
    """Keep only successful, settled editions as comparison points."""
    # Keep the spelling the editor saves. Resolve it afresh for each build.
    try:
        use = Path(os.path.abspath(args.use or args.rule.parent.parent)).relative_to(Path.cwd())
        file = Path(os.path.abspath(args.rule)).relative_to(Path.cwd())
    except ValueError:
        raise SchemaError(
            f"{args.rule} is outside this folder. Run from the folder where the rule's imports begin"
        ) from None
    if file.parent == Path(".") or (args.use and file.parent == Path("rules")):
        file = use / "rules" / file.name
    if file.parent != use / "rules" or file.suffix not in (".py", ".rs", ".ts"):
        raise SchemaError(f"give a .py, .rs or .ts file in {use / 'rules'}")
    rows = build._map(use, args.map, "watch")
    assert rows is not None
    # Automatic selection is one comparison stream, even if the first
    # file in data/ changes between two --once invocations.
    identity = json.dumps([str(file), str(rows.absolute()) if args.map else None, str(args.profile)])
    state = Path("target/watch", hashlib.sha256(identity.encode()).hexdigest() + ".json")
    last: Record = {}
    if args.once:
        with suppress(FileNotFoundError, json.JSONDecodeError):
            last = json.loads(state.read_text(encoding="utf-8"))
    before = core.selected()
    try:
        with watch_process.workspace() as work:
            watch = _Watch(work, file, rows, args.profile)
            watch.fresh = args.once
            watch.default_map = args.map is None
            try:
                with _terminal(watch, args.json):
                    return _loop(watch, last, state if args.once else None, args.json)
            finally:
                watch.close()
                if watch.opened is not None:
                    core.drop_map(watch.opened)
                core.select(before)
    except KeyboardInterrupt:
        return 130


@contextmanager
def _terminal(watch: _Watch, machine: bool) -> Iterator[None]:
    """Notice a lost reader or terminal even while blocked on a compiler."""
    done = threading.Event()
    outputs = select.poll()
    for fd in (0, 1, 2):
        if fd == 1 or os.isatty(fd):
            outputs.register(fd, 0)  # Errors and hangups only.

    def interrupt(number: int, frame: FrameType | None) -> None:
        if not done.is_set():
            done.set()
            raise KeyboardInterrupt

    def listen() -> None:
        announced = 0.0
        while not done.wait(0.1):
            if outputs.poll(0):
                os.kill(os.getpid(), signal.SIGINT)
                return
            start = watch.building
            now = time.monotonic()
            if start and not machine and now - start >= 2 and now - announced >= 5:
                with suppress(OSError):
                    print(f"Building {watch.file} … {int(now - start)} s elapsed.", file=sys.stderr, flush=True)
                announced = now

    previous = {
        sig: signal.signal(sig, interrupt) for sig in (signal.SIGINT, signal.SIGHUP, signal.SIGTERM, signal.SIGQUIT)
    }
    thread = threading.Thread(target=listen)
    try:
        thread.start()
        yield
    finally:
        done.set()
        # A final poll must finish before restoring signals or tearing
        # down the interpreter, including after a short --once command.
        if thread.ident is not None:
            thread.join()
        for sig, handler in previous.items():
            signal.signal(sig, handler)


def _loop(watch: _Watch, last: Record, state: Path | None, machine: bool) -> int:
    previous = None
    published: Record = {}
    while True:
        current = watch.inputs()
        if state is None and previous == current:
            time.sleep(POLL)
            continue
        if state is None:
            time.sleep(POLL)
            if current != watch.inputs() or Path(".git/index.lock").exists():
                continue
        try:
            result = watch.evaluate(current)
        except _Changed:
            continue
        except (SchemaError, ValueError, OSError) as error:
            result = {"build": {"error": str(error)}}
        # A write anywhere on an import path can require a new build.
        # Don't queue a duplicate reply for an unrelated file just before
        # the author's next save. Direct saves always get a reply.
        if previous and current == dict(previous, generation=current["generation"]):
            if json.dumps(dict(result, calls=0)) == json.dumps(dict(published, calls=0)):
                previous = current
                continue
        report = result.get("judge", {})
        good = bool(report) and not report["problems"]
        changes = _diff(last, result) if good else []
        line = json.dumps(dict(result, diff=changes), ensure_ascii=False) if machine else _text(result, changes)
        # A large diff can take longer than the next save. Settle even the
        # final output before moving the comparison point forward.
        if state is None and (current != watch.inputs() or Path(".git/index.lock").exists()):
            continue
        if line == "No change." and "error" in published.get("build", {}):
            line = f"{watch.file} is running again."
        previous, published = current, result
        if good:
            last = result
            if state:
                state.parent.mkdir(parents=True, exist_ok=True)
                with TemporaryDirectory(dir=state.parent) as tmp:
                    out = Path(tmp) / "last.json"
                    out.write_text(json.dumps(last), encoding="utf-8")
                    out.replace(state)
        print(line, flush=True)
        if state:
            if not good:
                return 3 if report else 2
            return int(bool(report["stopped"]))


class _Changed(Exception):
    """A read crossed a save. Drop the entire turn."""


class _Watch:
    def __init__(self, work: Path, file: Path, rows: Path, profile: Path | None) -> None:
        self.work, self.alias, self.rows, self.profile = work, file, rows, profile
        self.compiler = Compiler(work, file)
        self.building: float | None = None
        self._target(file)
        self.monitor: Inputs | None = None
        self.fresh = False
        self.default_map = False
        self.module: Module | None = None
        self.active: Module | None = None
        self.checked: list[tuple[str, list[str]]] | None = None
        self.raw = ""
        self.opened: int | None = None
        self.map_layout = ""
        self.refused: Record | None = None
        self.layout = ""
        self.measures: list[core.Measures] = []

    def _target(self, file: Path) -> None:
        self.file = self.compiler.file = file
        self.use = file.parent.parent
        self.settings = file.with_suffix(".toml")
        self.override = Path("target/try", self.use, self.settings.name)

    def close(self) -> None:
        self.compiler.close()
        if self.monitor:
            self.monitor.close()

    def primary(self) -> Record:
        if not self.fresh and self.monitor is None:
            paths = [self.alias, self.rows, *([self.profile] if self.profile else [])]
            self.monitor = Inputs(self.work, paths)
        event = {}
        if self.monitor:
            event = dict(generation=self.monitor.poll(), request=self.monitor.request)
        # The override lives under target/, outside the observed source tree.
        override = None
        try:
            override = self.override.read_bytes()
        except FileNotFoundError:
            pass
        except OSError as error:
            return dict(event, error=str(error))
        return dict(event, override=override, path=self.override)

    def inputs(self) -> Record:
        return dict(folders={}, **self.primary())

    def compile(self, current: Record) -> None:
        try:
            file = build._relative(self.alias)
            parent = build._relative(self.alias.parent)
        except RuntimeError as error:
            raise SchemaError(str(error)) from None
        if file.parent != parent or file.suffix not in (".py", ".ts", ".rs"):
            raise SchemaError(f"give a .py, .rs or .ts file in {self.alias.parent}")
        self._target(file)
        if self.default_map:
            rows = build._map(self.alias.parent.parent, None, "watch")
            assert rows is not None
            self.rows = rows
        if self.monitor:
            if file.suffix == ".rs" and not self.monitor.sdk:
                self.monitor.guard(tool_paths())
            self.compiler.guarded = bool(self.monitor.sdk) and self.monitor.fd >= 0
            # Retargeting a link retires its old target. It can still
            # trigger a build, but is no longer an explicit save.
            paths = (self.alias, self.file, self.settings, self.use / "schema.toml", self.profile, self.rows)
            self.monitor.direct = {p.absolute() for p in paths if p is not None}
        if current != self.inputs():
            raise _Changed
        if file.suffix == ".rs":
            self.building = time.monotonic()
        try:
            module = self.compiler.build(self.monitor is not None)
        finally:
            self.building = None
            if self.monitor:
                self.monitor.extend(self.compiler.reads, self.compiler.search, self.compiler.directories)
        if current != self.inputs():
            raise _Changed
        if self.compiler.slow:
            # A declaration can depend on arbitrary code. Even when the
            # emitted bytes match, run all examples and all subjects.
            self.active = self.module = None
            self.map_layout = ""
        if self.module is None or module.layout != self.layout or self.module.measures != module.measures:
            measures = [core.Measures(module.layout, data) for data in module.measures]
        else:
            measures = self.measures
        rule = json.loads(module.section)["rule"]
        self.name = rule["id"]
        self.build = dict(version=rule["version"], module=core.digest(module.wasm), source=module.source)
        self.layout, self.measures = module.layout, measures
        if module != self.module:
            self.checked = None
            self.module = module

    def _select(self, settings: str, override: str) -> None:
        module = self.module
        assert module is not None
        if self.active == module:
            return
        # A side file can replace a limit. Removing an explicit comparison
        # mode, however, can leave that mode in a previously filled section.
        if self.active and settings and settings == override and self.active.same_code(module):
            with suppress(ValueError):
                if core.fill_settings(self.layout, self.active.section, settings) == module.section:
                    return
        self.rule = core.WatchRule(
            self.layout, module.wasm, self.measures, module.times, not self.compiler.slow and self.file.suffix == ".py"
        )
        self.active = module

    def evaluate(self, current: Record) -> Record:
        if "error" in current:
            raise SchemaError(current["error"])
        if self.monitor and self.monitor.restart:
            raise SchemaError("The installed tools changed. Restart lox watch.")
        self.compile(current)
        assert self.module is not None
        settings = self.settings.read_text(encoding="utf-8")
        section = self.module.section
        override = current["override"].decode("utf-8") if current["override"] is not None else settings
        profile = self.profile.read_text(encoding="utf-8") if self.profile else ""
        self._select(settings, override)
        examples = []
        trial = False
        try:
            trial = self.rule.lay(self.layout, override, profile)
            if self.checked is None:
                self.checked = self.rule.check(self.layout, section)
            examples = self.checked
            wrong = "\n".join(line for _, errors in examples for line in errors)
        except ValueError as error:
            wrong = str(error)
        result = dict(build=dict(rule=self.name, file=str(self.file)), examples=dict(examples))
        if self.opened is not None:
            core.select(self.opened)
        data = self.rows.read_text(encoding="utf-8")
        if data != self.raw:
            if not (
                self.opened is not None
                and self.layout == self.map_layout
                and not self.refused
                and self.rule.patch(self.raw, data)
            ):
                # A refused patch can have partially changed the map.
                # Never refresh its schema or reuse readings from it.
                self.map_layout = ""
            self.raw = data
        if self.layout != self.map_layout and not (
            self.map_layout and not self.refused and core.refresh_schema(self.map_layout, self.layout)
        ):
            if self.opened is not None:
                core.drop_map(self.opened)
            self.opened = core.open_map(self.layout)
            self.refused = None
            try:
                core.edit(self.raw)
            except ValueError as error:
                self.refused = json.loads(core.fatal(str(error), self.layout, self.raw))
        self.map_layout = self.layout
        if self.refused:
            return dict(result, judge=self.refused)
        said, calls = self.rule.judge(profile, bool(wrong))
        report = json.loads(said)
        report["builds"][self.name] = self.build
        if wrong:
            path = self.override.with_suffix(".wasm")
            report["notes"] = [n for n in report["notes"] if n["rule"] != self.name]
            side = report["tried"] if trial else report
            side["stopped"].append(dict(rule=self.name, file=str(path), why=f"{path}: {wrong}"))
        return dict(result, judge=report, calls=calls)


def _groups(result: Record) -> dict[tuple[str, str, bool], list[Any]]:
    groups: dict[tuple[str, str, bool], list[Any]] = defaultdict(list)
    if result:
        for name, errors in result["examples"].items():
            groups["example", name, False].append(errors)
        judge = result["judge"]
        for table, rules in judge.get("missing_tables", {}).items():
            groups["missing_table", table, False].append(rules)
        for trial, part in enumerate((judge, judge["tried"])):
            for kind in ("finding", "gap", "note", "stopped"):
                for item in part.get("stopped" if kind == "stopped" else kind + "s", []):
                    groups[kind, item.get("key", item["rule"]), bool(trial)].append(item)
            for name, count in part["not_in_data"].items():
                groups["not_in_data", name, bool(trial)].append(count)
    return groups


def _diff(last: Record, result: Record) -> list[Record]:
    before, after = _groups(last), _groups(result)
    changes = []
    for index in sorted(before.keys() | after.keys()):
        kind, key, trial = index
        old, new = before[index], after[index]
        if old == new:
            continue
        # Repeated links give repeated keys. Cancel equal occurrences first.
        for item in old.copy():
            if item in new:
                old.remove(item)
                new.remove(item)
        while old or new:
            change: Record = dict(kind=kind, key=key, trial=trial)
            if old:
                change.update(change="gone", before=old.pop())
            if new and not (kind == "gap" and "before" in change):
                change.update(change="new", after=new.pop())
                if "before" in change:
                    moved = kind == "finding" and any(
                        change["before"].get(k) != change["after"].get(k) for k in ("at", "no_place", "shown")
                    )
                    change["change"] = "moved" if moved else "changed"
            changes.append(change)
    return changes


def _text(result: Record, changes: list[Record]) -> str:
    if "error" in result["build"]:
        return f"build failed  {result['build']['error']}"
    if result["judge"]["problems"]:
        return f"map refused  {result['judge']['problems'][0]['text']}"
    lines = []
    for entry in changes:
        kind, key = entry["kind"], entry["key"]
        label = "trial " if entry["trial"] else ""
        label += f"{entry['change']} {kind} {key}"
        item = entry["after"] if "after" in entry else entry["before"]
        if kind == "example":
            detail = "failed" if item else "passed"
        elif kind == "finding" and "after" in entry and "before" in entry:
            old = entry["before"]
            if old["limit"] != item["limit"] and {**old["limit"], "value": item["limit"]["value"]} == item["limit"]:
                old, item = ({**v, "limit": v["limit"]["value"]} for v in (old, item))
            detail = ", ".join(
                f"{k} {old.get(k)} -> {item.get(k)}"
                for k in sorted(old.keys() | item.keys())
                if old.get(k) != item.get(k)
            )
        elif kind == "finding":
            detail = item.get("detail")
            if not detail:
                limit = item["limit"]
                mode = f" ({limit['comparison']})" if limit.get("comparison") else ""
                detail = f"{item['severity']} {item['measured']} {item['unit']} (limit {limit['value']}){mode}"
        elif kind == "gap":
            detail = f"{item['reason']} {item.get('about') or ''}"
        elif kind == "not_in_data":
            detail = f"{item} times"
        elif kind == "missing_table":
            label = f"{entry['change']} missing table {key}"
            detail = ", ".join(item)
        elif kind == "stopped":
            detail = "running again" if entry["change"] == "gone" else item["why"].splitlines()[0]
        else:
            detail = item["text"]
        lines.append(f"{label}  {detail}".rstrip())
    return "\n".join(lines) or "No change."
