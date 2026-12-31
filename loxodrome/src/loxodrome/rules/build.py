"""Build Python rules and run the native commands in the installed extension."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import site
import subprocess
import sys
import sysconfig
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, redirect_stdout, suppress
from importlib.machinery import PathFinder
from pathlib import Path
from tempfile import TemporaryDirectory

from loxodrome import output
from loxodrome.rules import core, folder
from loxodrome.rules.errors import NEAREST, SchemaError
from loxodrome.rules.load import Loaded, Use, declared_id, python_folder, rule_files, schema_at
from loxodrome.rules.schema import Schema
from loxodrome.rules.sources import Sources, name_of, relative


def arguments(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Add the commands that build one rule or all of them."""
    for name, help in (
        ("compile", "Build one rule or a folder and schema for another host"),
        ("try", "Check one rule or a folder, examples and a map"),
        ("watch", "Build one trusted rule on save and show what changed"),
        ("explain", "Judge one comparison key again and show the evidence"),
        ("judge", "Compile the rules of a folder and judge its map"),
        ("report", "Judge a map and write one offline HTML file"),
        ("profile", "Measure where one rule spends its time"),
    ):
        parser = commands.add_parser(name, help=help, description=help)
        parser.set_defaults(structured=False, force_text=False)
        if name == "judge":
            parser.add_argument("--keep", type=Path, metavar="FILE", help="keep the whole run for lox replay")
            parser.add_argument("--jobs", default="1", metavar="N|auto", help="judge whole rules on N workers")
            parser.add_argument("--packed", action="store_true", help="read a LOXROW1 map with --map")
            parser.add_argument("--spill", type=Path, metavar="DIR", help="batch JSON output on disk without --keep")
        if name == "watch":
            parser.add_argument("rule", type=Path, metavar="RULE", help="a file under rules/ (.py, .rs or .ts)")
            parser.add_argument("--once", action="store_true", help="compare once with the last run in target/watch/")
        if name == "explain":
            parser.epilog = (
                "Builds in a private temporary directory. Use trusted Python source or a compiled module. "
                "In a checkout, use make explain for Rust and TypeScript sources."
            )
            parser.add_argument("key", metavar="KEY", help="exact comparison key, including escapes and any station")
            parser.add_argument("--rule", type=Path, help="choose one source or a compiled .wasm rule")
            parser.add_argument("--report", type=Path, metavar="FILE", help="compare the rule build with a JSON report")
            parser.add_argument("--html", type=Path, metavar="FILE", help="write a self-contained page")
        if name == "report":
            parser.add_argument("--report", type=Path, metavar="FILE", help="verify a saved judge JSON run")
            parser.add_argument("--time", default="", help="run time to print verbatim (default: omit)")
            parser.add_argument("--out", type=Path, default=Path("report.html"), help="default: report.html")
        if name in ("judge", "report"):
            parser.add_argument("--record-passes", action="store_true", help="include passing comparison keys")
            parser.epilog = (
                "Exit codes in priority order are 2 for usage or setup, 3 for a refused map, "
                "1 for a rule set aside, 4 for findings and 0 otherwise. Trial rules do not count. "
                "Check problems, gaps, not_in_data and missing_tables even on 0."
            )
        if name in ("judge", "report", "explain", "watch"):
            parser.add_argument(
                "use",
                type=Path,
                nargs="?",
                default=None if name == "watch" else Path("."),
                metavar="FOLDER|RUN.lox" if name in ("report", "explain") else "FOLDER",
                help="folder with schema.toml and rules/" + (" or a kept run" if name in ("report", "explain") else ""),
            )
            parser.add_argument("--profile", type=Path, help="TOML overrides for this map")
        else:
            parser.add_argument(
                "rule",
                type=Path,
                help="Python file under rules/" + (" or a folder" if name in ("compile", "try") else ""),
            )
        if name == "profile":
            parser.add_argument("--against", help="earlier .wasm or .json, or 'clean' to skip comparison")
        if name == "report":
            from loxodrome.rules.report.louvre import arguments as publish_arguments

            publish_arguments(parser)
            parser.add_argument(
                "--map", type=Path, metavar="FILE", help="JSON map (with --report defaults to adjacent map.json)"
            )
            parser.set_defaults(make=False)
            continue
        if name == "compile":
            parser.add_argument("-o", "--out", type=Path, help="output .wasm file or folder (includes schema.json)")
        else:
            parser.add_argument("--map", type=Path, help="JSON map (default: first in data/)")
            detail = "the evidence for this key" if name == "explain" else "the full report"
            if name == "judge":
                output = parser.add_mutually_exclusive_group()
                output.add_argument("--text", action="store_true", help="print the human-readable report")
                output.add_argument("--json", action="store_true", help=f"print {detail} as JSON")
            else:
                parser.add_argument("--json", action="store_true", help=f"print {detail} as JSON")
        # Only the Makefile opts in to executing source builds in the checkout.
        parser.add_argument("--make", action="store_true", help=argparse.SUPPRESS)


def run(args: argparse.Namespace) -> int:
    """Run the selected command. Keep reports on stdout, diagnostics on stderr."""
    if args.command == "judge" and args.keep and args.spill:
        raise SchemaError("--keep needs the whole report in memory. Omit --spill to save a run.")
    export = args.command == "report"
    if export and not args.map:
        if not args.report:
            raise SchemaError("Give the map to judge with --map FILE.")
        args.map = args.report.with_name("map.json")
    multi = args.command == "judge" or export
    lines = args.command == "profile"
    directory = args.command in ("compile", "try") and args.rule.is_dir()
    use = relative(args.use if multi else args.rule if directory else args.rule.parent.parent)
    if multi or directory:
        if not (use / "schema.toml").is_file():
            raise SchemaError(f"{use} has no schema.toml")
        files = rule_files(use, suffixes=(".py", ".wasm", ".rs", ".ts")) if export else rule_files(use)
    else:
        rule = relative(args.rule)
        if rule.parent.name != "rules" or not rule.is_file():
            raise SchemaError(f"{rule}: give a file in rules/ beside schema.toml")
        files = [rule]
    python = [file for file in files if file.suffix == ".py"]
    if python:
        python_folder(use)
    for file in files:
        if export and (file.suffix == ".wasm" or (args.report and file.suffix in (".ts", ".rs"))):
            continue
        if file.suffix != ".py" and not (args.make and file.suffix in (".rs", ".ts")):
            raise SchemaError(f"{file}: the wheel compiles Python rules. For Rust or TypeScript use make in a checkout")
    work = Path("target", "profile" if lines else "try", use)
    if directory and args.command == "try":
        work = work / "examples"
    out = work
    if args.command == "compile" and args.out:
        if directory:
            if args.out.suffix == ".wasm" or args.out.is_file():
                raise SchemaError("--out needs a directory when compiling a folder")
            out = args.out
        elif args.out.suffix != ".wasm":
            raise SchemaError("--out needs a .wasm filename")
        else:
            out = args.out.parent
    rows = None if args.command == "compile" else _map(use, args.map, args.command)
    if multi and args.profile and not args.profile.is_file():
        raise SchemaError(f"there is no profile {args.profile}")
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    if args.make and (use / "measures/Cargo.toml").is_file():
        _make("own-measures", f"use={use}")
    measures = sorted((use / "measures").glob("*.wasm"))
    layout = out / "schema.json"
    schema, errors, ready = _prepare(use, [] if lines else python, warn=True)
    many = directory or args.command == "judge"
    if errors and not many:
        print(next(iter(errors.values())), file=sys.stderr)
        return 1
    with redirect_stdout(sys.stderr if many else sys.stdout):
        loaded = Use(use, errors=errors if many else None, schema=schema, files=python, sources=ready)
    builder = folder.Folder(loaded, errors)
    batch = builder if many else None
    modules = []
    sources = {}
    for file in files:
        base = work / (file.name if lines else file.stem)
        if file.suffix == ".wasm":
            modules.append(file)
            continue
        module = (
            out / f"{base.name}.wasm"
            if directory
            else (args.out if args.command == "compile" else None) or Path(f"{base}.wasm")
        )
        if batch and file in batch.errors:
            continue
        try:
            if file.suffix == ".py":
                builder.compile(file, base, module, lines or args.command == "try")
            elif export:
                # A saved make judge run already has the foreign module. Verify both digests below.
                if not module.is_file():
                    raise SchemaError(f"Use the compiled module {module} from the saved run.")
            else:
                target = "foreign-try" if args.command == "try" else "foreign-lines" if lines else "foreign"
                _make(target, f"rule={file}", *([f"trying={out}"] if directory else []))
        except (ValueError, SchemaError, subprocess.CalledProcessError) as error:
            if not batch:
                raise
            batch.errors[file] = str(error)
            continue
        modules.append(module)
        if multi:
            if file.suffix == ".py":
                digest = builder.rules[file].source
                assert digest is not None
                sources[str(module)] = digest
            else:
                sources[str(module)] = core.digest(file.read_bytes())
    if modules or args.command != "compile":
        folder.write_text(layout, schema.layout)
    if batch:
        for path, why in sorted(batch.errors.items()):
            print(f"{path}: set aside: {why}", file=sys.stderr)
        if batch.errors and getattr(args, "keep", None):
            raise SchemaError("Cannot keep an incomplete build. Correct the sources above first.")
    if args.command == "compile":
        if args.structured:
            args.result = dict(
                modules=list(map(str, modules)),
                schema=str(layout),
                reused=batch.reused if batch else 0,
                stopped=batch.stopped() if batch else [],
            )
            return int(bool(batch and batch.errors))
        if batch:
            for module in modules:
                print(module)
            print(
                f"{layout} ({len(modules) - batch.reused} built, {batch.reused} reused, {len(batch.errors)} set aside)"
            )
            return int(bool(batch.errors))
        if not args.make:
            print(f"{modules[0]}\n{layout}")
        return 0
    budgets = use / "budgets.toml"
    flags = ["--budgets", str(budgets)] if budgets.is_file() else []
    paths = [str(path) for path in modules + measures]
    if args.command == "try":
        # An empty path means examples only. Every real file is a map.
        inputs = [*flags, str(layout), str(rows) if rows is not None else ""]
        if batch:
            args.rule_files = [file for file in files if file not in batch.errors]
            return folder.tried(inputs, modules, measures, batch, args.json, args.result if args.structured else None)
        if args.structured:
            args.result = json.loads(core.try_files([*inputs, *paths]))
            return int(bool(args.result.get("wrong")))
        return core.command("try", [*(["--json"] if args.json else []), *inputs, *paths])
    assert rows is not None
    if multi:
        if args.profile:
            flags.extend(["--profile", str(args.profile)])
        if export:
            from loxodrome.rules.report import write

            return write(args, layout, rows, modules, [*flags, "--", str(layout), str(rows), *paths], sources)
        if args.keep:
            from loxodrome.rules.keep import from_files

            return from_files(args, layout, rows, modules + measures, budgets, sources, files)
        flags.extend(["--jobs", args.jobs])
        if args.structured or args.force_text:
            flags.append("--coverage")
        if args.packed:
            flags.append("--packed")
        if args.spill:
            flags.extend(["--spill", str(args.spill)])
        if args.record_passes:
            flags.append("--record-passes")
        if not args.json and (not args.record_passes or args.force_text):
            flags.append("--human" if args.force_text else "--text")
        # Let the host include build failures even when it streams the report from disk.
        stopped = batch.stopped() if batch else []
        with output.native(args):
            status = core.command("judge", [*flags, "--", str(layout), str(rows), *paths], sources, stopped)
        # Existing Make callers treat findings as a completed judgement.
        return 0 if args.make and not args.structured and status == 4 else status
    if args.json:
        flags.append("--json")
    return _profile(args, use, out / files[0].name, [*flags, str(layout), *paths, str(rows)])


def checking(
    use: Path, selectors: list[str], errors: dict[Path, str], pending: ExitStack | None = None
) -> tuple[Use, folder.Folder]:
    """Select sources before editing, then load the declarations and examples once."""
    python_folder(use)
    files = all_files = rule_files(use, suffixes=(".py",), allow_empty=True)
    before = Sources(name_of(use / "kinds.py"))
    if selectors:
        wanted = {*selectors, None}
        files = [file for file in files if str(file) in wanted or declared_id(file, before) in wanted]
    schema, refused, ready = _prepare(use, files, warn=False, sources=before, pending=pending)
    loaded = Use(use, errors=errors, schema=schema, files=all_files, sources=ready)
    if selectors:
        # A broken folder still fails selector setup. A selected rule that broke
        # during a fix is a failed check, even if its examples no longer load.
        for file, why in errors.items():
            if file not in loaded.sources.edited or file not in loaded.ids:
                raise SchemaError(why)
    return loaded, folder.Folder(loaded, refused)


def check(batch: folder.Folder, rules: list[Loaded]) -> dict[Path, str]:
    """Run judge's admission checks, including trials and cached builds, without a map."""
    if not rules:
        return {}
    root = batch.schema.folder
    work = Path("target", "try", root)
    work.mkdir(parents=True, exist_ok=True)
    layout = work / "schema.json"
    folder.write_text(layout, batch.schema.layout)
    modules: dict[str, Path] = {}
    for file in dict.fromkeys(rule.file for rule in rules):
        if file in batch.errors:
            continue
        base = work / file.stem
        module = Path(f"{base}.wasm")
        try:
            batch.compile(file, base, module, False)
        except (ValueError, SchemaError) as error:
            batch.errors[file] = str(error)
        else:
            modules[str(module)] = file
    budgets = root / "budgets.toml"
    flags = ["--budgets", str(budgets)] if budgets.is_file() else []
    measures = sorted((root / "measures").glob("*.wasm"))
    for name, why in core.check_files([*flags, "--", str(layout), *modules, *map(str, measures)]).items():
        if name not in modules:
            raise SchemaError(why)
        batch.errors[modules[name]] = why
    return batch.errors


def _map(use: Path, rows: Path | None, command: str) -> Path | None:
    if rows is None:
        maps = sorted((use / "data").glob("*.json"))
        other = use.parent / "data" / f"{use.name}.json"
        if other.is_file():
            maps.append(other)
        if maps:
            return maps[0]
        if command == "try":
            return None
        raise SchemaError(f"there is no map. Add --map FILE, or put one into {use / 'data'}")
    if not rows.is_file():
        raise SchemaError(f"there is no map {rows}")
    return rows


def _prepare(
    use: Path, rules: list[Path], *, warn: bool, sources: Sources | None = None, pending: ExitStack | None = None
) -> tuple[Schema, dict[Path, str], Sources | None]:
    """Finish every Ruff edit before type checking or importing any trusted source."""
    if not rules or not (use / "schema.toml").is_file():
        return schema_at(use), {}, None
    sources = sources or Sources(name_of(use / "kinds.py"))
    errors: dict[Path, str] = {}
    inputs: dict[Path, list[Path]] = {}
    for file in rules:
        try:
            group = sources.files(file, typing=True)
            sources.source(file).author  # Report declaration errors at their original lines.
            inputs[file] = [item.path for item in group]
        except SyntaxError as error:
            path = relative(Path(error.filename or file))
            errors[file] = f"{path}:{error.lineno}:{error.offset}: {error.msg}"
        except (OSError, SchemaError, ValueError, ImportError) as error:
            errors[file] = str(error)
    paths = sorted({path for group in inputs.values() for path in group})
    if not paths:
        return schema_at(use), errors, None
    if warn:
        what = rules[0] if len(rules) == 1 else f"{len(rules)} files"
        print(
            f"Ruff may rewrite {what} to format it and apply lint fixes, including removing unused imports.",
            file=sys.stderr,
            flush=True,
        )
    config = Path(__file__).with_name("rule.toml")
    stamp = Path("target/try", use, ".checked")
    installed = site.getsitepackages()
    if site.ENABLE_USER_SITE:
        installed.insert(0, site.getusersitepackages())
    tools = [
        Path(spec.origin)
        for name in ("ruff", "mypy")
        if (spec := PathFinder.find_spec(name, installed)) and spec.origin
    ]
    kinds = use / "kinds.py"
    watched = [*tools, config, Path(__file__), use / "schema.toml", kinds]

    def key() -> str:
        versions = [folder.identity(path) for path in watched]
        return core.digest(repr((sys.executable, sys.version, versions, rules)).encode())

    previous: dict[str, str] = {}
    links: dict[str, str] = {}
    if stamp.is_file() and kinds.is_file():
        with suppress(ValueError, KeyError, TypeError):
            saved = json.loads(stamp.read_bytes())
            if saved["key"] == key():
                previous, links = saved["files"], saved["links"]
    current = {str(path): core.digest(sources.source(path).data) for path in paths}
    changed = {path for path in paths if previous.get(str(path)) != current[str(path)]}
    for path in paths:
        if str(path) in links and path not in changed:
            sources.fix(path, links[str(path)].encode())
    if previous == current:
        return schema_at(use), errors, sources
    if previous.keys() == current.keys():
        # With the same files available, only rules importing an edit can
        # have changed types. Additions or removals can change name lookup.
        paths = sorted({p for group in inputs.values() if not changed.isdisjoint(group) for p in group})

    diagnostics: dict[Path, str] = {}
    with ExitStack() as staged:
        tree = staged.enter_context(TemporaryDirectory())
        for path in paths:
            dest = Path(tree) / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(sources.source(path).data)
        # The rest of the tree is for type resolution only. Helpers belong to the user.
        changed.intersection_update(inputs)
        changed.difference_update(sources.unresolved)
        ruff = ["ruff", "--config", str(config), "--config", f"src = [{json.dumps(str(Path.cwd()))}]"]
        _validate(sorted(changed), diagnostics, tree, *ruff, "format")
        _validate(sorted(changed), diagnostics, tree, *ruff, "check", "--fix", "--output-format", "concise")
        for path in changed:
            data = (Path(tree) / path).read_bytes()
            if data != sources.source(path).data:
                sources.fix(path, data)
                if path.absolute() == path.resolve():
                    path.write_bytes(data)
                    current[str(path)] = core.digest(data)
        schema = schema_at(use)
        shutil.copyfile(kinds, Path(tree) / kinds)
        # Give mypy access to type-only imports without importing or walking them.
        # A staged package must stay private, including its choice of submodules.
        for local in Path.cwd().iterdir():
            if local.stem.isidentifier() and (local.suffix in (".py", ".pyi") or local.is_dir()):
                dest = Path(tree) / local.name
                if not dest.exists() and not (Path(tree) / local.stem).exists():
                    dest.symlink_to(local, target_is_directory=local.is_dir())
        flags = "--config-file=", "--strict", "--explicit-package-bases", "--no-color-output"
        links = {str(p): sources.source(p).data.decode() for p in sources.edited if p.absolute() != p.resolve()}
        checked = json.dumps(dict(key=key(), files=current, links=links))

        def validate() -> str:
            notes = _validate(paths, diagnostics, tree, "mypy", *flags)
            if not diagnostics:
                with suppress(PermissionError):
                    stamp.parent.mkdir(parents=True, exist_ok=True)
                    folder.write_text(stamp, checked)
            return notes

        def finish(notes: str) -> None:
            # Only the main thread writes diagnostics, after any compiler errors.
            print(notes, end="", file=sys.stderr)
            for rule, group in inputs.items():
                if why := next((diagnostics[path] for path in group if path in diagnostics), None):
                    errors[rule] = why

        if pending is None:
            finish(validate())
        else:
            # Check can run examples while mypy reads its private tree.
            # Join before reporting any result, including on an early exit.
            pending.enter_context(staged.pop_all())
            future = pending.enter_context(ThreadPoolExecutor(1)).submit(validate)
            pending.callback(lambda: finish(future.result()))
    return schema, errors, sources


def _validate(paths: list[Path], errors: dict[Path, str], tree: str, *command: str) -> str:
    """Attribute diagnostics to sources, including helpers shared across batches."""
    env = os.environ.copy()
    # Neither the caller's import path nor the staged sources supply tools.
    env.pop("PYTHONPATH", None)
    run = [sys.executable, "-P", "-m", *command]
    if command[0] == "mypy":
        env.pop("MYPYPATH", None)
        env.pop("MYPY_NUM_WORKERS", None)
        env["MYPY_CACHE_DIR"] = os.path.abspath(env.get("MYPY_CACHE_DIR", ".mypy_cache"))
    else:
        # Avoid two Python startups when Ruff is installed beside this interpreter.
        ruff = Path(sysconfig.get_path("scripts")) / ("ruff.exe" if os.name == "nt" else "ruff")
        if ruff.is_file():
            run = [str(ruff), *command[1:]]
    notes = []
    known = {str(path): path for path in paths}
    # Bound mypy's working set. Source syntax was already checked during discovery.
    batch = 320
    for start in range(0, len(paths), batch):
        # mypy checks the hash when the absolute path changes, even when
        # two staged copies have the same size and whole-second mtime.
        files = [Path(tree) / p for p in paths[start : start + batch] if p not in errors]
        if not files:
            continue
        result = subprocess.run([*run, *files], cwd=tree, env=env, capture_output=True, text=True)
        if not result.returncode:
            if not result.stdout.strip():
                raise SchemaError(f"{command[0]} returned no check result")
            if command[0] == "mypy":
                text, _, summary = result.stdout.rstrip().rpartition("\n")
                if summary.removesuffix("s") != f"Success: no issues found in {len(files)} source file":
                    raise SchemaError(f"mypy did not confirm checking {len(files)} files")
                if text:
                    notes.append(text + "\n")
                notes.append(result.stderr)
            continue
        output = (result.stdout + result.stderr).replace(tree + os.sep, "").removeprefix("error: Failed to parse ")
        found = False
        for line in output.splitlines():
            name, _, message = line.partition(":")
            if name in known and "note:" not in message:
                found = True
                # Only Python knows whether an import actually runs. Keep all type errors.
                if command[0] == "mypy" and result.returncode == 1 and message.endswith("[import-not-found]"):
                    continue
                errors.setdefault(known[name], line)
            if ('has no attribute "nearest"' in line and "GeoLine" in line) or (
                '"Ground"' in line and 'expected "Place"' in line
            ):
                notes.append(NEAREST + "\n")
        if not found:
            raise SchemaError(output.strip() or f"{command[0]} failed with exit {result.returncode}")
    return "".join(notes)


def _profile(args: argparse.Namespace, use: Path, base: Path, flags: list[str]) -> int:
    flags.extend(["--source", str(use), "--out", str(base)])
    if args.against is None:
        for suffix in ("wasm", "json"):
            last = Path(f"{base}.last.{suffix}")
            if last.is_file():
                flags.extend(["--against", str(last)])
    elif args.against != "clean":
        flags.extend(["--against", args.against])
    with output.native(args):
        status = core.command("profile", flags)
    if not status:
        for suffix in ("wasm", "json"):
            last = Path(f"{base}.last.{suffix}")
            with folder.pending(last) as temporary:
                shutil.copyfile(f"{base}.{suffix}", temporary.path)
                temporary.publish()
    return status


def _make(target: str, *variables: str) -> None:
    subprocess.run(["make", "-s", "--no-print-directory", target, *variables], check=True)
