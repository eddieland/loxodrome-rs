"""Build one rule in private and compare successive native judgements."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import time
from collections import defaultdict
from contextlib import suppress
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from loxodrome import _loxodrome_rs
from loxodrome.rules import build, core
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.watch_build import Compiler, Module, cargo_configs, fingerprint

Record = dict[str, Any]
Stamp = tuple[int, int, int, int]
POLL = 0.008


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
            watch.compiler.live = not args.once
            watch.fresh = args.once
            try:
                return _loop(watch, last, state if args.once else None, args.json)
            finally:
                watch.compiler.close()
                if watch.opened is not None:
                    core.drop_map(watch.opened)
                core.select(before)
    except KeyboardInterrupt:
        return 130


def _loop(watch: _Watch, last: Record, state: Path | None, machine: bool) -> int:
    previous = None
    while True:
        current = watch.inputs()
        # A transient helper can appear and disappear during a build.
        # Directory generations matter for that race, but an unrelated
        # rename between builds should not print a second verdict.
        if state is None and previous is not None and current == dict(previous, folders=current["folders"]):
            # Check the rule and its settings often. Sweep helpers less often.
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
        except _Changed:
            continue
        except (SchemaError, ValueError, OSError) as error:
            result = {"build": {"error": str(error)}}
        report = result.get("judge", {})
        good = bool(report) and not report["problems"]
        changes = _diff(last, result) if good else []
        line = json.dumps(dict(result, diff=changes), ensure_ascii=False) if machine else _text(result, changes)
        # A large diff can take longer than the next save. Settle even the
        # final output before moving the comparison point forward.
        if state is None and (
            dict(current, folders={}) != dict(watch.inputs(), folders={}) or Path(".git/index.lock").exists()
        ):
            continue
        previous = current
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
    """A read crossed a save. Drop the entire turn, including its cache entry."""


def _read(path: Path, expected: Stamp | None) -> str:
    # A symlink can switch twice while the path has identical stamps at
    # both ends of a turn. Check the actual file that supplied the bytes.
    with path.open(encoding="utf-8") as stream:
        data = stream.read()
        if _stamp(stream.fileno()) != expected:
            raise _Changed
        return data


def _stamp(path: Path | str | int) -> Stamp | None:
    try:
        s = os.stat(path)
        return s.st_ino, s.st_mtime_ns, s.st_ctime_ns, s.st_size
    except (FileNotFoundError, NotADirectoryError):
        return None


class _Watch:
    def __init__(self, work: Path, file: Path, rows: Path, profile: Path | None) -> None:
        self.work, self.file, self.rows, self.profile = work, file, rows, profile
        self.use = file.parent.parent
        self.settings = file.with_suffix(".toml")
        self.override = Path("target/try", self.use, self.settings.name)
        self.sources: Record = {}
        self.compiler = Compiler(work, file)
        self.cargo: tuple[int, Record] | None = None
        self.fresh = False
        self.module: Module | None = None
        self.active: Module | None = None
        self.checked: list[tuple[str, list[str]]] | None = None
        # Never combine an old engine with a newly installed compiler.
        package = Path(__file__).parent
        tools = [Path(sys.executable), Path(_loxodrome_rs.__file__), *package.rglob("*.py")]
        if file.suffix == ".ts":
            tools.extend(Path("node_modules/typescript").rglob("*.js"))
            tools.extend(Path("node_modules").glob("@typescript/*/lib/*"))
            tools.append(Path(shutil.which("node") or "node"))
        if file.suffix == ".rs" or (self.use / "measures/Cargo.toml").is_file():
            tools.extend(Path(shutil.which(name) or name) for name in ("make", "rustc", "cargo"))
        if file.suffix == ".rs":
            tools.extend(path for path in cargo_configs() if path.is_absolute())
        self.tools = {str(p): _stamp(p) for p in tools}
        self.dirs: dict[Path, Stamp | None] = {}
        self.paths: list[str] = []
        self.packages: set[Path] = set()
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
        packages = {Path(Path(p).parts[0]) for p in self.compiler.imports if len(Path(p).parts) > 1}
        if packages != self.packages or not self.dirs or any(_stamp(p) != stamp for p, stamp in self.dirs.items()):
            self.paths = [str(p / "__init__.py") for p in self.use.parents]
            self.dirs.clear()
            self.packages = packages
            # A namespace can gain an initializer or a previously absent
            # optional import. Track the package as well as loaded modules.
            for package in packages:
                self.scan(package, (".py",))
            if self.file.suffix == ".py" and self.use != Path("."):
                # The compiler can also import helpers from the command directory.
                self.dirs[Path(".")] = _stamp(".")
                self.paths.extend(str(p) for p in Path(".").glob("*.py"))
            # Include the whole private tree copied by Builds.stage. Only
            # the kinds beside schema.toml are generated. A nested file of
            # the same name can be a helper imported by the rule.
            suffixes = (".toml", ".py", ".ts", ".rs")
            self.scan(self.use, suffixes)
            for name in ("rules", "measures"):
                self.scan(self.use / name, (*suffixes, ".wasm"))
            if self.file.suffix == ".ts":
                self.paths.extend(["package.json", "package-lock.json"])
                self.scan(Path("typescript"), (".mjs", ".ts"))
                self.paths.extend(["node_modules/.package-lock.json", "node_modules/typescript/package.json"])
            if self.file.suffix == ".rs" or (self.use / "measures/Cargo.toml").is_file():
                self.paths.extend(
                    [
                        "Cargo.lock",
                        "Cargo.toml",
                        "Makefile",
                        "rust-toolchain.toml",
                        ".cargo/config",
                        ".cargo/config.toml",
                    ]
                )
                for crate in ("engine", "rust", "loxodrome-rs", "schema", "digest"):
                    self.scan(Path(crate), (".rs", ".toml"))
        paths = [*self.paths, *self.compiler.imports, str(self.file), str(self.settings), str(self.use / "schema.toml")]
        reusable = True
        if self.file.suffix == ".ts":
            from loxodrome.rules.watch_typescript import project

            configs, reusable = project()
            paths.extend(configs)
        parents = set(self.use.parents) | {Path(p).parent for p in self.compiler.imports}
        return dict(
            reusable=reusable,
            sources={p: _stamp(p) for p in paths},
            folders={**self.dirs, **{p: _stamp(p) for p in parents}},
            tools={p: _stamp(p) for p in self.tools},
            **self.primary(),
        )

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
        with suppress(FileNotFoundError, NotADirectoryError), os.scandir(folder) as entries:
            for entry in entries:
                if entry.is_dir(follow_symlinks=False) and folder != self.use:
                    self.scan(Path(entry.path), suffixes)
                elif entry.name.startswith("words.") or entry.name.endswith(suffixes):
                    if folder != self.use or Path(entry.name).stem != "kinds":
                        self.paths.append(entry.path)

    def _prepare_target(self, sources: Record) -> None:
        # Cargo and schema build scripts can judge freshness by mtime.
        # Keep the private target only for input changes visibly newer
        # than its last completed build. Failed or racing builds do not
        # establish a comparison point, even if an undo hits the Wasm cache.
        target = self.work / "cargo"
        previous, self.cargo = self.cargo, None
        if not target.exists():
            return
        if previous:
            finished, old = previous
            changed = (p for p in old.keys() | sources.keys() if old.get(p) != sources.get(p))
            if all((stamp := sources.get(p)) and stamp[1] > finished for p in changed):
                return
        shutil.rmtree(target)

    def compile(self, current: Record, *, final: bool = False) -> None:
        sources = current["sources"]
        changed = {Path(p) for p in self.sources.keys() | sources.keys() if self.sources.get(p) != sources.get(p)}
        if self.sources and Path("Makefile").is_file():
            if any(p.suffix == ".wasm" for p in changed):
                self.rebuild = False
            elif any(p.name == "schema.toml" or self.use / "measures" in p.parents for p in changed):
                self.rebuild = True
        base = fingerprint([p for p in sources if p != str(self.file)], self.rebuild)
        key = base + fingerprint([str(self.file)], False)
        if not current["reusable"]:
            self.compiler.close()
        self.compiler.reusable = current["reusable"]
        module = self.compiler.cache.get(key) if self.compiler.reusable else None
        compiler = self.compiler
        if final:
            # The normal build replaces this input's preview, including on undo.
            # It shares the private source tree but never a live worker.
            compiler.close()
            compiler.staged = None
            compiler = Compiler(self.work, self.file)
            module = None
        built = module is None
        if module is None:
            self._prepare_target(sources)
            try:
                module = compiler.build(self.rebuild, base, self._retire if self.file in changed else None)
            except BrokenPipeError:
                self.compiler.close()
                module = compiler.build(self.rebuild, base)
        # A second save can land between reading the key and copying the project.
        after = self.inputs()
        if any(after[k] != current[k] for k in ("sources", "folders", "tools", "reusable")):
            self.compiler.staged = None
            raise _Changed
        if built and (self.work / "cargo").is_dir():
            self.cargo = time.time_ns(), sources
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
        self.sources = sources
        if self.compiler.reusable:
            self.compiler.keep(key, module)

    def _retire(self) -> None:
        # A new source edition needs a new guest. Free large sets of
        # readings while the compiler is busy in its own process.
        if self.active is not None:
            self.active = None
            del self.rule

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
            self.layout,
            module.wasm,
            self.measures,
            module.times,
            not self.fresh and self.file.suffix in (".py", ".ts"),
            module.preview,
        )
        self.active = module

    def evaluate(self, current: Record) -> Record:
        if current["tools"] != self.tools:
            raise SchemaError("The installed tools changed. Restart lox watch.")
        if not current["reusable"] or not self.sources or current["sources"] != self.sources:
            self.compile(current)
        assert self.module is not None
        if self.module.preview:
            # A different instruction stream can run out of fuel at a
            # different point. Recheck stops before advancing the diff.
            try:
                result = self._judge(current)
            except ValueError:
                pass  # A larger module can exceed the host's load limit.
            else:
                report = result["judge"]
                if not (any(result["examples"].values()) or report["stopped"] or report["tried"]["stopped"]):
                    return result
            self.compile(current, final=True)
        return self._judge(current)

    def _judge(self, current: Record) -> Record:
        assert self.module is not None
        # Keep the checker's peak separate from loading a large map.
        # Start the persistent checker again on the next source edit.
        if self.file.suffix == ".ts" and self.opened is None and current["rows"] and current["rows"][3] >= 1024**2:
            self.compiler.close()
        settings = _read(self.settings, current["settings"])
        section = self.module.section
        override = _read(self.override, current["override"]) if current["override"] else settings
        profile = _read(self.profile, current["profile"]) if self.profile else ""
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
        if self.module.preview:
            result["build"]["preview"] = True
        if self.opened is not None:
            core.select(self.opened)
        if self.map_stamp != current["rows"] or not current["rows"]:
            data = _read(self.rows, current["rows"])
            if not self.map_stamp or data != self.raw:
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
            self.map_stamp = current["rows"]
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
    if result["build"].get("preview"):
        lines.append("Rust preview (step counts can differ, overflow checks on)")
    if not changes:
        lines.append("No change.")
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
    return "\n".join(lines)
