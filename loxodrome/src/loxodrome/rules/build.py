"""Build Python rules and run the native commands in the installed extension."""

from __future__ import annotations

import argparse
import ast
import json
import os
import pickle
import re
import shutil
import subprocess
import sys
import tomllib
import zlib
from collections.abc import Callable, Generator, Mapping
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import MappingProxyType

from loxodrome import output
from loxodrome.rules import core, folder, settings
from loxodrome.rules.errors import NEAREST, SchemaError
from loxodrome.rules.inputs import Listed
from loxodrome.rules.load import Use, python_folder, schema_at

WATCH = (
    "Watch runs neither mypy nor Ruff. It can show findings of a rule that judge sets aside.\n"
    "Run lox check before you commit."
)


def arguments(commands: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Add the commands that build one rule or all of them."""
    for name, help in (
        ("compile", "Build one rule or a folder and schema for another host"),
        ("try", "Check one rule or a folder, examples and a map"),
        ("watch", "Build one trusted rule on save and show what changed"),
        ("explain", "Judge one comparison key again and show the evidence"),
        ("judge", "Compile the rules of a folder and judge its map"),
        ("report", "Judge a map and write one offline HTML file"),
        ("profile", "Measure where one rule spends its time, or a folder of them (experimental)"),
    ):
        parser = commands.add_parser(name, help=help, description=help)
        parser.set_defaults(structured=False, force_text=False)
        if name == "judge":
            parser.add_argument("--keep", type=Path, metavar="FILE", help="keep the whole run for lox replay")
            parser.add_argument("--jobs", default="1", metavar="N|auto", help="judge whole rules on N workers")
            parser.add_argument("--packed", action="store_true", help="read a LOXROW1 map with --map")
            parser.add_argument("--spill", type=Path, metavar="DIR", help="batch JSON output on disk without --keep")
        if name == "watch":
            parser.epilog = WATCH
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
            parser.add_argument("--record-skips", action="store_true", help="include explicit skips and their reasons")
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
                help="Python file under rules/" + (" or a folder" if name in ("compile", "try", "profile") else ""),
            )
        if name == "profile":
            parser.add_argument("--against", help="earlier .wasm or .json, or 'clean' to skip comparison")
            parser.add_argument(
                "--share", type=Path, metavar="FILE", help="with a folder, write a new file without names and print it"
            )
            parser.add_argument("--anonymous", action="store_true", help="with a folder, leave names out of --json")
            parser.add_argument(
                "--key", type=Path, metavar="FILE", help="for yourself, a new file with the rule behind each number"
            )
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
    if args.command != "profile":
        return _run(args)
    if args.against if args.rule.is_dir() else args.share or args.anonymous or args.key:
        raise SchemaError(
            "--against compares one rule." if args.against else "--share, --anonymous and --key take a folder."
        )
    if args.anonymous and not args.json:
        raise SchemaError("--anonymous goes with --json. For a file without names give --share FILE.")
    if args.key and not (args.share or args.anonymous):
        raise SchemaError("--key goes with --share or --anonymous. The usual report has the names.")
    return _nameless(args) if args.share or args.anonymous else _run(args)


def _nameless(args: argparse.Namespace) -> int:
    """Say only which step failed. The reasons name rules, kinds, files and lines.

    A rule file can print whenever it likes, even while Python ends. So one process builds the rules with
    its output closed, and this one, which never runs a rule file, measures and prints.
    """
    without = f"run the same command without {'--share' if args.share else '--anonymous'}."
    args.step, args.given, args.unbuilt = "The folder could not be read", None, 0
    # The other process may end before it can tidy up, so all that it puts aside is in here.
    with TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        said = Path(temp, "said.json")
        subprocess.run(
            [sys.executable, "-c", f"import sys; sys.path[:] = {sys.path!r}; from {__name__} import _apart; _apart()"],
            input=pickle.dumps((args, said)),
            env=dict(os.environ, TMPDIR=temp, TEMP=temp, TMP=temp),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        # A rule file can also end the process, before that says anything.
        ended = ("The rules could not be built", None, 0)
        step, given, unbuilt = json.loads(said.read_text()) if said.is_file() else ended
    if given is None:
        args.issues.append(output.problem(f"{step}.", f"To see why, {without}"))
        print(f"lox: {step}. To see why, {without}", file=sys.stderr)
        return 2
    # The native command keeps names to itself.
    with output.native(args):
        status = core.command("profile", given)
    if unbuilt:
        print(f"Rules that did not build: {unbuilt}. To see them, {without}", file=sys.stderr)
    return status


def _apart() -> None:
    """Build for [_nameless] and leave there what to measure, or the step that failed."""
    args, said = pickle.load(sys.stdin.buffer)
    try:
        _run(args)
    except BaseException:
        args.given = None
    said.write_text(json.dumps([args.step, args.given, args.unbuilt]))
    # Threads and exit handlers of a rule file have no say in how this ends.
    os._exit(0)


def _run(args: argparse.Namespace) -> int:
    if args.command == "judge" and args.keep and args.spill:
        raise SchemaError("--keep needs the whole report in memory. Omit --spill to save a run.")
    export = args.command == "report"
    if export and not args.map:
        if not args.report:
            raise SchemaError("Give the map to judge with --map FILE.")
        args.map = args.report.with_name("map.json")
    multi = args.command == "judge" or export
    directory = args.command in ("compile", "try", "profile") and args.rule.is_dir()
    lines = args.command == "profile" and not directory
    use = _relative(args.use if multi else args.rule if directory else args.rule.parent.parent)
    if multi or directory:
        if not (use / "schema.toml").is_file():
            raise SchemaError(f"{use} has no schema.toml")
        files = _rules(use, suffixes=(".py", ".wasm", ".rs", ".ts")) if export else _rules(use)
    else:
        rule = _relative(args.rule)
        if rule.parent.name != "rules" or not rule.is_file():
            raise SchemaError(f"{rule}: give a file in rules/ beside schema.toml")
        files = [rule]
    args.step = "The schema was refused"
    for file in files:
        if file.suffix == ".py":
            python_folder(use)
        if export and (file.suffix == ".wasm" or (args.report and file.suffix in (".ts", ".rs"))):
            continue
        if file.suffix != ".py" and not (args.make and file.suffix in (".rs", ".ts")):
            raise SchemaError(f"{file}: the wheel compiles Python rules. For Rust or TypeScript use make in a checkout")
    work = Path("target", "profile" if lines else "try", use)
    if directory and args.command == "try":
        work = work / "examples"
    if directory and args.command == "profile":
        work = Path("target", "profile", use, "set")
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
    args.step = "The map was not found"
    rows = None if args.command == "compile" else _map(use, args.map, args.command)
    if multi and args.profile and not args.profile.is_file():
        raise SchemaError(f"there is no profile {args.profile}")
    args.step = "The measurements could not be built"
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    cache = folder.Cache(use)
    if args.make and (use / "measures/Cargo.toml").is_file():
        _measurements(cache, use)
    measures = sorted((use / "measures").glob("*.wasm"))
    layout = out / "schema.json"
    args.step = "The schema was refused"
    schema = schema_at(use)
    args.step = "The rules could not be built"
    batch = folder.Folder(use, files, _validate, cache=cache) if directory or args.command == "judge" else None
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
                if batch:
                    batch.compile(file, base, module, args.command == "try")
                else:
                    status = _compile(use, file, base, module, lines, coverage=args.command == "try", cache=cache)
                    if status:
                        return status
            elif export:
                # A saved make judge run already has the foreign module. Verify both digests below.
                if not module.is_file():
                    raise SchemaError(f"Use the compiled module {module} from the saved run.")
            else:
                target = "foreign-try" if args.command == "try" else "foreign-lines" if lines else "foreign"
                _foreign(cache, target, file, base, module)
        except (ValueError, SchemaError, subprocess.CalledProcessError) as error:
            if not batch:
                raise
            batch.errors[file] = str(error)
            continue
        modules.append(module)
        if multi:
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
                reused=cache.reused,
                stopped=batch.stopped() if batch else [],
            )
            return int(bool(batch and batch.errors))
        if batch:
            for module in modules:
                print(module)
            print(
                f"{layout} ({len(modules) - cache.reused} built, {cache.reused} reused, {len(batch.errors)} set aside)"
            )
            return int(bool(batch.errors))
        if not args.make:
            print(f"{modules[0]}\n{layout}")
        return 0
    budgets = use / "budgets.toml"
    flags = ["--budgets", str(budgets)] if budgets.is_file() else []
    loaded = [str(path) for path in modules + measures]
    if args.command == "try":
        # An empty path means examples only. Every real file is a map.
        inputs = [*flags, str(layout), str(rows) if rows is not None else ""]
        if batch:
            args.rule_files = [file for file in files if file not in batch.errors]
            return folder.tried(inputs, modules, measures, batch, args.json, args.result if args.structured else None)
        if args.structured:
            args.result = json.loads(core.try_files([*inputs, *loaded]))
            return int(bool(args.result.get("wrong")))
        return core.command("try", [*(["--json"] if args.json else []), *inputs, *loaded])
    assert rows is not None
    if multi:
        if args.profile:
            flags.extend(["--profile", str(args.profile)])
        if args.record_skips:
            flags.append("--record-skips")
        if export:
            from loxodrome.rules.report import write

            return write(args, layout, rows, modules, [*flags, "--", str(layout), str(rows), *loaded], sources)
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
        if not args.json and (not (args.record_passes or args.record_skips) or args.force_text):
            flags.append("--human" if args.force_text else "--text")
        # Let the host include build failures even when it streams the report from disk.
        stopped = batch.stopped() if batch else []
        with output.native(args):
            status = core.command("judge", [*flags, "--", str(layout), str(rows), *loaded], sources, stopped)
        # Existing Make callers treat findings as a completed judgement.
        return 0 if args.make and not args.structured and status == 4 else status
    if args.json:
        flags.append("--json")
    if directory:
        assert batch
        if not modules:
            raise SchemaError(f"{use / 'rules'} has no rule that builds.")
        flags.insert(0, "--set")
        for path in batch.errors:
            flags.extend(["--set-aside", str(path)])
        if args.anonymous:
            flags.append("--anonymous")
        for flag, file in [("--share", args.share), ("--key", args.key)]:
            if file:
                flags.extend([flag, str(file)])
        given = [*flags, str(layout), *loaded, str(rows)]
        if args.share or args.anonymous:
            args.given, args.unbuilt = given, len(batch.errors)
            return 0
        with output.native(args):
            return core.command("profile", given)
    return _profile(args, use, out / files[0].name, [*flags, str(layout), *loaded, str(rows)])


def _relative(path: Path) -> Path:
    try:
        return path.resolve().relative_to(Path.cwd().resolve())
    except ValueError:
        raise SchemaError(
            f"{path} is outside this folder. Run from the folder where the rule's imports begin"
        ) from None


def _rules(use: Path, *, suffixes: tuple[str, ...] = (".py", ".rs", ".ts"), allow_empty: bool = False) -> list[Path]:
    """Choose one file per stem in the caller's order of preference."""
    folder = use / "rules"
    by_name: dict[str, Path] = {}
    for suffix in suffixes:
        for file in folder.glob(f"*{suffix}"):
            if file.name != "__init__.py" and file.is_file():
                by_name.setdefault(file.stem, file)
    if not by_name and not allow_empty:
        raise SchemaError(f"{folder} has no rules. Add a Python rule with settings")
    return [by_name[name] for name in sorted(by_name)]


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


def _settings_error(files: list[Path]) -> bool:
    # Give the same repair even when mypy or Ruff also rejects the spelling.
    try:
        for file in files:
            settings.read(file)
    except SchemaError as error:
        print(error, file=sys.stderr)
        return True
    return False


def _operator_advice(files: list[Path], diagnostics: str) -> None:
    """Keep the compiler's repair, such as Length.zero(), when mypy gets there first."""
    pending = {str(path) for path in files}
    for line in diagnostics.splitlines():
        path, _, message = line.partition(":")
        # Mypy reports the shared Bearing and Height operators as calls with a Never argument.
        missing_unit = '"count" of ' in message and message.endswith("[call-overload]")
        if path not in pending or not (
            missing_unit or message.endswith(("[operator]", 'expected "Never"  [arg-type]'))
        ):
            continue
        pending.remove(path)
        try:
            core.check_plain(path, "")
        except ValueError as wrong:
            # Only offer a repair for the same operation. A file can have
            # unrelated errors in helpers or in its examples.
            # The compiler reports an absolute source path by its file name.
            source, _, detail = str(wrong).partition(":")
            if source in (path, Path(path).name) and detail.startswith(message.partition(":")[0] + ":"):
                print(f"{path}:{detail}", file=sys.stderr)


def _emitting_returns(tree: ast.Module, source: bytes) -> bytes | None:
    """Show mypy the Done() implicit in a checked bare return, preserving line numbers."""
    judge = next(
        fn
        for fn in tree.body
        if isinstance(fn, ast.FunctionDef)
        and fn.decorator_list
        and isinstance(fn.returns, ast.Name)
        and fn.returns.id == "Result"
    )
    bare = [node for node in ast.walk(judge) if isinstance(node, ast.Return) and node.value is None]
    if not bare:
        return None
    lines = source.splitlines(keepends=True)
    for node in reversed(bare):
        line = lines[node.lineno - 1]
        done = b"from loxodrome.rules import Done as _lox_done; return _lox_done()"
        lines[node.lineno - 1] = line[: node.col_offset] + done + line[node.col_offset + 6 :]
    return b"".join(lines)


def _rewrite(ruff: list[str], files: list[Path]) -> subprocess.CompletedProcess[str]:
    return subprocess.run([*ruff, *files], capture_output=True, text=True)


def _validate(
    files: list[Path],
    run_ruff: Callable[[list[str], list[Path]], subprocess.CompletedProcess[str]] = _rewrite,
    texts: Mapping[Path, bytes] = MappingProxyType({}),
) -> int:
    # Give the author's line before Ruff can move it or discard an unused import.
    # Check gives the texts that Ruff would leave.
    shadows = dict(texts)
    for file in files:
        source = texts[file] if file in texts else file.read_bytes()
        if b"Result" in source or b"limit(" in source:
            try:
                tree = settings.read(file, source).tree
                if tree and (shadow := _emitting_returns(tree, source)):
                    shadows[file] = shadow
            except SchemaError as wrong:
                print(wrong, file=sys.stderr)
                return 1
    # Use this interpreter's tools even when the virtual environment is not activated.
    run = [sys.executable, "-m"]
    with TemporaryDirectory() as temp:
        args = [*run, "mypy", "--config-file=", "--strict", "--explicit-package-bases", "--no-error-summary"]
        for i, (file, data) in enumerate(shadows.items()):
            path = Path(temp, f"rule{i}.py")
            path.write_bytes(data)
            # mypy keeps the time and size of this text for the real file. Only the same text may match.
            os.utime(path, (0, zlib.crc32(data)))
            args.extend(["--shadow-file", str(file), str(path)])
        checked = subprocess.run([*args, *files], capture_output=True, text=True)
    # mypy puts source diagnostics on stdout, even for syntax errors (exit 2).
    # A missing module can instead give exit 1 and only a launcher error.
    if checked.returncode and not checked.stdout.strip():
        raise SchemaError(checked.stderr.strip() or f"mypy failed with exit {checked.returncode}")
    if checked.returncode and _settings_error(files):
        return 1
    if checked.returncode:
        _operator_advice(files, checked.stdout)
    if checked.stdout or checked.stderr:
        print(checked.stdout + checked.stderr, file=sys.stderr, end="")
    if checked.returncode:
        if any(
            ('has no attribute "nearest"' in line and "GeoLine" in line)
            or ('"Ground"' in line and 'expected "Place"' in line)
            for line in checked.stdout.splitlines()
        ):
            print(NEAREST, file=sys.stderr)
        return checked.returncode
    config = Path(__file__).with_name("rule.toml")
    ruff = [*run, "ruff", "--config", str(config)]
    what = files[0] if len(files) == 1 else f"{len(files)} files"
    if run_ruff is _rewrite:
        print(
            f"Ruff may rewrite {what} to format it and apply lint fixes, including removing unused imports.",
            file=sys.stderr,
            flush=True,
        )
    for step in (["format"], ["check", "-q", "--fix", "--output-format", "concise"]):
        result = run_ruff([*ruff, *step], files)
        if result.returncode:
            # The formatter reports parse errors on stderr. Keep the file and
            # location so a bad rule can be set aside like a lint violation.
            if step[0] == "format" and result.stderr.startswith("error: Failed to parse "):
                print(result.stderr.removeprefix("error: Failed to parse "), file=sys.stderr, end="")
                return result.returncode
            if result.returncode != 1 or not result.stdout.strip():
                raise SchemaError(
                    (result.stderr or result.stdout).strip() or f"Ruff failed with exit {result.returncode}"
                )
            if _settings_error(files):
                return 1
            print(result.stdout + result.stderr, file=sys.stderr, end="")
            return result.returncode
    return 0


def _compile(
    use: Path,
    file: Path,
    base: Path,
    module: Path,
    lines: bool,
    *,
    explain: bool = False,
    coverage: bool = False,
    cache: folder.Cache | None = None,
) -> int:
    if not lines and (status := _validate([file])):
        return status
    loaded = Use(use, file)
    one = loaded.rule(str(file))
    flags = ["--explain"] if explain else ["--lines"] if lines or coverage else []
    # Profile and explanation builds live in private trees. A single file
    # can also be rebuilt in place without permission to create a stamp.
    if lines or not os.access(base.parent, os.W_OK):
        cache = None
    return folder.compile_rule(one, loaded.schema, base, module, flags, cache)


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
    # The recipes look for what Cargo built in the target folder of the checkout, and we for its lists. Variables of a
    # make that called this command are about its own target.
    env = dict(os.environ, CARGO_TARGET_DIR="target", CARGO_BUILD_BUILD_DIR="target", CARGO_BUILD_DEP_INFO_BASEDIR="")
    for name in ("MAKEFLAGS", "MFLAGS", "MAKEOVERRIDES"):
        env.pop(name, None)
    subprocess.run(["make", "-s", "--no-print-directory", target, *variables], env=env, check=True)


def _foreign(cache: folder.Cache, target: str, file: Path, base: Path, module: Path) -> None:
    wasm = Path("target" if target == "foreign" else "target/lines", _RULES, f"{file.parent.parent.name}.d")
    rust = [Path(f"target/debug/{file.parent.parent.name}-says.d"), wasm]
    lists = [Path("target/debug/lox-compile.d")] if file.suffix == ".ts" else rust
    if file.suffix == ".ts" and not _installed():
        # Install the locked compiler before reading what is there. Make alone compares times.
        _make("node_modules/.modules.yaml", "-B")

    def make(work: Path, kinds: str) -> Path:
        prefix = work / base.name
        _make(target, f"rule={file}", f"trying={work}", f"profiled={prefix}", f"LOX_KINDS={kinds}")
        return Path(f"{prefix}.wasm")

    _publish(cache, target, file, base, module, make, lists)


def _installed() -> bool:
    """The last document of the lock file stands beside what pnpm installed from it."""
    installed = Path("node_modules/.pnpm/lock.yaml")
    return installed.is_file() and Path("pnpm-lock.yaml").read_bytes().endswith(installed.read_bytes())


def _measurements(cache: folder.Cache, use: Path) -> None:
    manifest = use / "measures/Cargo.toml"
    try:
        name = tomllib.loads(manifest.read_text(encoding="utf-8"))["package"]["name"]
    except (KeyError, TypeError, ValueError) as wrong:
        raise SchemaError(f"{manifest}: cannot read the package name") from wrong
    base = Path("target/try", use, ".measures")
    base.parent.mkdir(parents=True, exist_ok=True)

    def make(work: Path, kinds: str) -> Path:
        out = work / "measures.wasm"
        _make("own-measures", f"use={use}", f"measures_out={out}", f"LOX_KINDS={kinds}")
        return out

    lists = [Path("target", _RULES, f"{name.replace('-', '_')}.d")]
    _publish(cache, "own-measures", None, base, manifest.with_name(f"{name}.wasm"), make, lists)


#: Where Cargo leaves the modules of rules, and beside each a list of its sources.
_RULES = "wasm32-unknown-unknown/rule"


def _publish(
    cache: folder.Cache,
    target: str,
    file: Path | None,
    base: Path,
    module: Path,
    make: Callable[[Path, str], Path],
    lists: list[Path],
) -> None:
    """Only a successful make in a fresh directory can supply a new module, and only if its inputs stood still."""
    sources = Path(f"{base}.imports")

    def current() -> bool:
        listed = _recorded(sources)
        key = cache.inputs.foreign(file, target, listed or Listed())
        return listed is not None and cache.current(base, module, key.text, rule=file is not None)

    if current():
        return
    # Another command can have built it while this one waited.
    with _alone():
        if current():
            return
        with TemporaryDirectory(dir=base.parent) as work:
            since = os.stat(work).st_ctime_ns
            lists = [*lists, Path("target/debug/lox-schema.d")]
            kinds = cache.inputs.rust_kinds(_listed(lists))
            # Only a list of this very build counts. A setting can send the next one elsewhere.
            for path in lists:
                path.unlink(missing_ok=True)
            made = make(Path(work), kinds)
            listed = _listed(lists)
            if listed and file is not None and file.suffix == ".ts":
                read = json.loads(made.with_suffix(".imports").read_bytes())
                # Make prints the kinds from the schema for each build.
                files = {*listed.files, *map(Path, read)} - {file.parent.parent / "kinds.ts"}
                listed = replace(listed, files=frozenset(files))
            key = cache.inputs.foreign(file, target, listed or Listed())
            with folder.pending(module) as built:
                shutil.copyfile(made, built.path)
                if not cache.inputs.settled(key, since):
                    raise SchemaError(f"{file or module}: a source changed during the build. Try again")
                if listed is None or not cache.inputs.apart(file, listed, since):
                    sources.unlink(missing_ok=True)
                else:
                    folder.write_text(sources, json.dumps({k: sorted(map(str, v)) for k, v in vars(listed).items()}))
                built.publish_module(base, key.text)


@contextmanager
def _alone() -> Generator[None]:
    """Cargo writes all rules of a crate to one file, so a second command must wait until the first has read it."""
    import fcntl

    lock = os.open("target/.lox-make", os.O_RDONLY | os.O_CREAT, 0o666)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield
    finally:
        os.close(lock)


#: What a build script asks Cargo to look at, and what rustc says of `env!`.
_WATCHED = re.compile(r"(?m)^cargo::?rerun-if-(env-)?changed=(.*)$")
_COMPILED = re.compile(r"(?m)^# env-dep:([^=\n]+)")
#: Cargo sets these variables for each script.
_ASKS = re.compile(rb'\benv::(?!var(?:_os)?\("(?:OUT_DIR|CARGO_\w+)"\))')


def _listed(lists: list[Path]) -> Listed | None:
    """What Cargo read, also outside the crate. None if that leaves anything open, so that nobody reuses the module."""
    files = set()
    for path in lists:
        if not path.is_file():
            return None
        _, _, names = path.read_text(encoding="utf-8").partition(": ")
        # Cargo writes a backslash before a space, and before nothing else.
        for name in re.findall(r"(?:\\ |\S)+", names):
            files.add(Path(os.path.relpath(name.replace("\\ ", " "))))
    # Build scripts print the generated kinds from the schema.
    made = {path for path in files if path.parts[0] == "target" and "build" in path.parts}
    files -= made
    # A build script can also name a whole folder.
    if not all(path.is_file() for path in files):
        return None
    crates, variables, scripted = set(), set(), set()
    for path in files:
        crate = next((p for p in path.parents if (p / "Cargo.toml").is_file()), None)
        if crate is None:
            # Without its package nobody can tell which script belongs to it.
            return None
        crates.add(crate)
    for crate in crates:
        package = tomllib.loads((crate / "Cargo.toml").read_text(encoding="utf-8")).get("package", {})
        name, script = package.get("name"), package.get("build", "build.rs")
        if not isinstance(script, str):
            return None
        # It lists no manifests, and a package without a build script can get one.
        files |= {crate / "Cargo.toml", crate / script}
        builds = [build for to in ("debug", _RULES) for build in Path("target", to, "build").glob(f"{name}/*")]
        for path in (path for build in builds for path in build.glob("out/*.d")):
            variables.update(_COMPILED.findall(path.read_text(encoding="utf-8")))
        if not (crate / script).is_file():
            continue
        # Cargo keeps what the script printed. Runs for other tools stand there too, so take those that made the kinds.
        runs = [build for build in builds if (build / "run").is_dir()]
        runs = [build for build in runs if any(build in path.parents for path in made)] or runs
        if not all((run / "run/stdout").is_file() for run in runs):
            return None
        said = [_WATCHED.findall((run / "run/stdout").read_text(errors="replace")) for run in runs]
        # Cargo compares only the times of what a script reads, if that does not ask for the contents.
        if not said or not all(("env-", "LOX_KINDS") in told for told in said):
            return None
        asked = {what for told in said for env, what in told if env}
        own = [path for path in files if crate in path.parents and path.is_file()]
        if asked == {"LOX_KINDS"} and any(_ASKS.search(path.read_bytes()) for path in own):
            return None
        variables |= asked
        scripted |= {Path(os.path.relpath(crate / what)) for told in said for env, what in told if not env}
    return Listed(frozenset(files), frozenset(variables), frozenset(scripted))


def _recorded(path: Path) -> Listed | None:
    try:
        said = json.loads(path.read_bytes())
        files, scripted = (frozenset(map(Path, said[name])) for name in ("files", "scripted"))
        return Listed(files, frozenset(said["variables"]), scripted)
    except (FileNotFoundError, ValueError, TypeError, KeyError):
        return None
