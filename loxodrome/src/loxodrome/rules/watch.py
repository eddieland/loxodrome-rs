"""Build one rule in private and compare successive native judgements."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from collections import defaultdict
from contextlib import suppress
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from loxodrome.rules import build, core, folder, settings
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.fuzz.builds import Builds
from loxodrome.rules.load import Use, printed

Record = dict[str, Any]
Stamp = tuple[int, int, int, int]
POLL = 0.04


def run(args: argparse.Namespace) -> int:
    """Keep only successful, settled editions as comparison points."""
    use = build._relative(args.use or args.rule.parent.parent)
    file = build._relative(args.rule)
    if file.parent == Path(".") or (args.use and file.parent == Path("rules")):
        file = use / "rules" / file.name
    if file.parent != use / "rules" or file.suffix not in (".py", ".rs", ".ts"):
        raise SchemaError(f"give a .py, .rs or .ts file in {use / 'rules'}")
    rows = build._map(use, args.map, "watch")
    assert rows is not None
    identity = json.dumps([str(file), str(rows.absolute()), str(args.profile)])
    state = Path("target/watch", hashlib.sha256(identity.encode()).hexdigest() + ".json")
    last: Record = {}
    if args.once:
        with suppress(FileNotFoundError, json.JSONDecodeError):
            last = json.loads(state.read_text(encoding="utf-8"))
    before = core.selected()
    try:
        with TemporaryDirectory(prefix="lox_watch_") as work:
            watch = _Watch(Path(work).resolve(), file, rows, args.profile)
            try:
                return _loop(watch, last, state if args.once else None, args.json)
            finally:
                if watch.opened is not None:
                    core.drop_map(watch.opened)
                core.select(before)
    except KeyboardInterrupt:
        return 130


def _loop(watch: _Watch, last: Record, state: Path | None, machine: bool) -> int:
    previous = None
    while True:
        current = watch.inputs()
        if state is None and current == previous:
            # Check the rule and its settings often. Sweep helpers every 200 ms.
            for _ in range(5):
                time.sleep(POLL)
                if any(current[k] != v for k, v in watch.primary().items()):
                    break
            continue
        if state is None:
            time.sleep(POLL)
            if current != watch.inputs() or Path(".git/index.lock").exists():
                continue
        try:
            result = watch.evaluate(current)
        except (SchemaError, ValueError, OSError) as error:
            result = {"build": {"error": str(error)}}
        if state is None and (current != watch.inputs() or Path(".git/index.lock").exists()):
            continue
        previous = current
        report = result.get("judge", {})
        good = bool(report) and not report["problems"]
        changes = _diff(last, result) if good else []
        if good:
            last = result
            if state:
                state.parent.mkdir(parents=True, exist_ok=True)
                with TemporaryDirectory(dir=state.parent) as tmp:
                    out = Path(tmp) / "last.json"
                    out.write_text(json.dumps(last), encoding="utf-8")
                    out.replace(state)
        if machine:
            print(json.dumps(dict(result, diff=changes), ensure_ascii=False), flush=True)
        else:
            print(_text(result, changes), flush=True)
        if state:
            if not good:
                return 3 if report else 2
            return int(bool(report["stopped"]))


def _stamp(path: Path | str) -> Stamp | None:
    try:
        s = os.stat(path)
        return s.st_ino, s.st_mtime_ns, s.st_ctime_ns, s.st_size
    except FileNotFoundError:
        # A dangling settings link still competes with a decorator.
        try:
            s = os.lstat(path)
        except FileNotFoundError:
            return None
        return s.st_ino, s.st_mtime_ns, s.st_ctime_ns, s.st_size


class _Watch:
    def __init__(self, work: Path, file: Path, rows: Path, profile: Path | None) -> None:
        self.work, self.file, self.rows, self.profile = work, file, rows, profile
        self.use = file.parent.parent
        self.settings = file.with_suffix(".toml")
        self.override = Path("target/try", self.use, self.settings.name)
        self.sources: Record = {}
        self.build: Record = {}
        self.imports: list[str] = []
        self.code = ""
        self.inline: str | None = None
        self.dirs: dict[Path, Stamp | None] = {}
        self.paths: list[str] = []
        self.map_stamp: Stamp | None = None
        self.raw = ""
        self.opened: int | None = None
        self.map_layout = ""
        self.refused: Record | None = None
        self.rebuild = False
        self.layout = ""
        self.measures: list[core.Measures] = []

    def inputs(self) -> Record:
        # Discover additions and removals without walking the tree on every tick.
        if not self.dirs or any(_stamp(p) != stamp for p, stamp in self.dirs.items()):
            self.paths = [str(p / "__init__.py") for p in self.use.parents]
            self.dirs.clear()
            self.scan(self.use, (".toml", self.file.suffix))
            self.scan(self.use / "rules", (self.file.suffix,))
            self.scan(self.use / "measures", (".wasm", ".rs", ".toml", ".py"))
        return dict(sources={p: _stamp(p) for p in self.paths + self.imports}, **self.primary())

    def primary(self) -> Record:
        return dict(
            file=_stamp(self.file),
            schema=_stamp(self.use / "schema.toml"),
            settings=_stamp(self.settings),
            rows=_stamp(self.rows),
            override=_stamp(self.override),
            profile=self.profile and _stamp(self.profile),
        )

    def scan(self, folder: Path, suffixes: tuple[str, ...]) -> None:
        self.dirs[folder] = _stamp(folder)
        with suppress(FileNotFoundError), os.scandir(folder) as entries:
            for entry in entries:
                if entry.is_dir(follow_symlinks=False) and folder != self.use and entry.name != "__pycache__":
                    self.scan(Path(entry.path), suffixes)
                elif entry.name.startswith("words.") or entry.name.endswith(suffixes):
                    if folder == self.use and entry.name in ("kinds.py", "kinds.ts"):
                        continue
                    if Path(entry.path) != self.profile:
                        self.paths.append(entry.path)

    def compile(self, sources: Record) -> None:
        # A new interpreter sees new helpers, even on a same-size save within one second.
        if self.sources and Path("Makefile").is_file():
            changed = {Path(p) for p in self.sources.keys() | sources.keys() if self.sources.get(p) != sources.get(p)}
            if any(p.suffix == ".wasm" for p in changed):
                self.rebuild = False
            elif any(p.name == "schema.toml" or self.use / "measures" in p.parents for p in changed):
                self.rebuild = True
        if (self.work / "source").exists():
            shutil.rmtree(self.work / "source")
        previous = self.code if sources == {**self.sources, str(self.file): _stamp(self.file)} else ""
        checked = self.work / "checked.json"
        checked.unlink(missing_ok=True)
        cmd = [sys.executable, "-B", "-m", __name__, str(self.work), str(self.file), str(int(self.rebuild)), previous]
        env = dict(os.environ, TMPDIR=str(self.work), NODE_COMPILE_CACHE=str(self.work / "node-cache"))
        with subprocess.Popen(
            cmd, env=env, start_new_session=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
        ) as proc:
            try:
                output, _ = proc.communicate()
            except KeyboardInterrupt:
                with suppress(ProcessLookupError):
                    os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
                raise
        code, inline = "", None
        if self.file.suffix == ".py" and (not proc.returncode or checked.is_file()):
            code, inline, imports = json.loads(checked.read_text(encoding="utf-8"))
            # A failed import disappears from sys.modules. Keep watching for its repair.
            self.imports = list(set(self.imports).union(imports)) if proc.returncode else imports
        if proc.returncode:
            raise SchemaError(output.strip().replace(str(self.work / "source") + "/", ""))
        if previous and code == previous:
            self.build = dict(self.build, source=core.digest((self.work / "source" / self.file).read_bytes()))
            self.inline, self.sources = inline, sources
            return
        folder = self.work / "source" / self.use
        layout = printed("layout", folder / "schema.toml")
        if layout != self.layout:
            self.measures = [
                core.Measures(layout, p.read_bytes()) for p in sorted((folder / "measures").glob("*.wasm"))
            ]
            self.layout = layout
        module = (self.work / "rule.wasm").read_bytes()
        section = core.rule_section(module)
        rule = json.loads(section)["rule"]
        self.name = rule["id"]
        staged = self.work / "source" / self.file
        source = staged.read_bytes()
        self.build = dict(version=rule["version"], module=core.digest(module), source=core.digest(source))
        times = core.budgets(str(folder / "budgets.toml")).get(self.name, (1, ""))[0]
        self.rule = core.WatchRule(layout, module, self.measures, times)
        self.section, self.sources = section, sources
        self.code, self.inline = code, inline

    def prepare(self, current: Record) -> tuple[str, str]:
        """Rebuild for code changes. A literal edit can reuse the guest."""
        sources = current["sources"]
        if not self.sources or sources != self.sources:
            self.compile(sources)
        if self.inline is not None:
            if self.settings.is_symlink() or self.settings.exists():
                raise SchemaError(f"{self.file} and {self.settings} both supply settings. Keep one.")
            return core.fill_settings(self.layout, self.section, self.inline), self.inline
        text = self.settings.read_text(encoding="utf-8") if self.settings.is_file() else ""
        return settings.Settings(self.settings, text).fill(self.layout, self.section), text

    def evaluate(self, current: Record) -> Record:
        section, text = self.prepare(current)
        override = self.override.read_text(encoding="utf-8") if current["override"] else text
        profile = self.profile.read_text(encoding="utf-8") if self.profile else ""
        examples = []
        trial = False
        try:
            trial = self.rule.lay(self.layout, override, profile)
            examples = self.rule.check(self.layout, section)
            wrong = "\n".join(line for _, errors in examples for line in errors)
        except ValueError as error:
            wrong = str(error)
        result = dict(build=dict(rule=self.name, file=str(self.file)), examples=dict(examples))
        if self.map_stamp != current["rows"] or not current["rows"]:
            data = self.rows.read_text(encoding="utf-8")
            if not self.map_stamp or data != self.raw:
                self.raw, self.map_layout = data, ""
            self.map_stamp = current["rows"]
        if self.opened is not None:
            core.select(self.opened)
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
                        change["before"].get(k) != change["after"].get(k) for k in ("at", "shown")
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


def _python(builds: Builds, file: Path, previous: str) -> None:
    """Always import the staged rule, even when reusing the guest and its readings."""
    before = set(sys.modules)
    code, inline = "", None
    try:
        with builds.inside():
            loaded = Use(file.parent.parent, file)
            rule = loaded.rule(str(file))
            declared = rule.said(loaded.schema)
            if masked := rule._settings.code:
                code, inline = hashlib.sha256(masked).hexdigest(), rule.settings
            if not code or code != previous:
                if folder.compile_rule(
                    file, builds.out / file.name, builds.work / "rule.wasm", declared, rule.times, ["--lines"]
                ):
                    raise SchemaError(f"could not build {file}")
    finally:
        # Follow imported helpers outside the copy even when they caused a refusal.
        imports = [
            str(path)
            for name in sys.modules.keys() - before
            if (source := getattr(sys.modules[name], "__file__", None))
            and not (path := builds.root / source).is_relative_to(builds.root)
        ]
        checked = (code, inline, imports)
        (builds.work / "checked.json").write_text(json.dumps(checked), encoding="utf-8")


if __name__ == "__main__":
    builds = Builds(Path(sys.argv[1]))
    source = Path(sys.argv[2])
    try:
        builds.stage(source.parent.parent, measures=True if int(sys.argv[3]) else None)
        if source.suffix == ".py":
            _python(builds, source, sys.argv[4])
        else:
            (builds.work / "rule.wasm").write_bytes(builds.module(source))
    except (SchemaError, OSError, ValueError, subprocess.CalledProcessError) as problem:
        sys.exit(str(problem))
