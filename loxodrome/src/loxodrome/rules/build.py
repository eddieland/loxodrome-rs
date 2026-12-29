"""Build Python rules and run the native commands in the installed extension."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

from loxodrome.rules import core, folder
from loxodrome.rules.errors import NEAREST, SchemaError
from loxodrome.rules.load import Use, python_folder, schema_at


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
        if name == "judge":
            parser.add_argument(
                "--preview-exact",
                action="store_true",
                help="show verdicts that would change on this map with full readings for all rounded quantities",
            )
            # Before --preview-exact, --pr selected the profile unambiguously.
            parser.add_argument("--pr", dest="profile", type=Path, help=argparse.SUPPRESS)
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
            parser.add_argument("--json", action="store_true", help=f"print {detail} as JSON")
        # Only the Makefile opts in to executing source builds in the checkout.
        parser.add_argument("--make", action="store_true", help=argparse.SUPPRESS)


def run(args: argparse.Namespace) -> int:
    """Run the selected command. Keep reports on stdout, diagnostics on stderr."""
    preview = args.command == "judge" and args.preview_exact
    if preview and (args.keep or args.spill):
        raise SchemaError("--preview-exact needs a fresh in-memory report. Omit --keep and --spill.")
    if preview:
        with TemporaryDirectory(prefix="lox_preview_") as private:
            return _run(args, Path(private))
    return _run(args)


def _run(args: argparse.Namespace, private: Path | None = None) -> int:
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
    if private is None:
        work.mkdir(parents=True, exist_ok=True)
        out.mkdir(parents=True, exist_ok=True)
    built: dict[str, bytes] = {}
    measure = None
    if args.make and (use / "measures/Cargo.toml").is_file():
        if private:
            (private / "measures").mkdir()
        _make("own-measures", f"use={use}", private=private)
        if private:
            [measure] = (private / "measures").glob("*.wasm")
            built[str(use / "measures" / measure.name)] = measure.read_bytes()
    layout = (private or out) / "schema.json"
    schema = schema_at(use, measure=measure)
    measures = schema.measure_files()
    layout.write_text(schema.layout, encoding="utf-8")
    edits: dict[str, str] | None = {} if private is not None else None
    validate = partial(_validate, edits=edits)
    batch = folder.Folder(use, files, validate, schema, edits) if directory or args.command == "judge" else None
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
                    data = batch.compile(file, base, module, args.command == "try")
                    if data is not None:
                        built[str(module)] = data
                else:
                    status = _compile(use, file, base, module, lines, coverage=args.command == "try")
                    if status:
                        return status
            elif export:
                # A saved make judge run already has the foreign module. Verify both digests below.
                if not module.is_file():
                    raise SchemaError(f"Use the compiled module {module} from the saved run.")
            else:
                target = "foreign-try" if args.command == "try" else "foreign-lines" if lines else "foreign"
                _make(target, f"rule={file}", *([f"trying={out}"] if directory else []), private=private)
                if private:
                    built[str(module)] = (private / module.name).read_bytes()
        except (ValueError, SchemaError, subprocess.CalledProcessError) as error:
            if not batch:
                raise
            batch.errors[file] = str(error)
            continue
        modules.append(module)
        if multi:
            text = edits.get(str(file.resolve())) if edits else None
            sources[str(module)] = core.digest(text.encode() if text is not None else file.read_bytes())
    if batch:
        for path, why in sorted(batch.errors.items()):
            print(f"{path}: set aside: {why}", file=sys.stderr)
        if batch.errors and getattr(args, "keep", None):
            raise SchemaError("Cannot keep an incomplete build. Correct the sources above first.")
    if args.command == "compile":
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
    if rows is None:
        rows = out / "empty.json"
        rows.write_text("{}\n", encoding="utf-8")
    budgets = use / "budgets.toml"
    flags = ["--budgets", str(budgets)] if budgets.is_file() else []
    if batch and args.command == "try":
        return folder.tried([*flags, str(layout), str(rows)], modules, measures, batch, args.json)
    loaded = [str(path) for path in modules + measures]
    if multi:
        if args.profile:
            flags.extend(["--profile", str(args.profile)])
        if export:
            from loxodrome.rules.report import write

            return write(args, layout, rows, modules, [*flags, str(layout), str(rows), *loaded], sources)
        if args.keep:
            from loxodrome.rules.keep import from_files

            return from_files(args, layout, rows, modules + measures, budgets, sources, files)
        if args.preview_exact:
            flags.append("--preview-exact")
        flags.extend(["--jobs", args.jobs])
        if args.packed:
            flags.append("--packed")
        if args.spill:
            flags.extend(["--spill", str(args.spill)])
        if args.record_passes:
            flags.append("--record-passes")
        elif not args.json:
            flags.append("--text")
        # Let the host include build failures even when it streams the report from disk.
        stopped = batch.stopped() if batch else []
        status = core.command("judge", [*flags, str(layout), str(rows), *loaded], sources, stopped, modules=built)
        # Make treats every nonzero code as a failed build.
        return 0 if args.make and status == 4 else status
    if args.json:
        flags.append("--json")
    if not lines:
        return core.command("try", [*flags, str(layout), str(rows), *loaded])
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
        raise SchemaError(f"{folder} has no rules. Add a Python file and its .toml")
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


def _validate(files: list[Path], *, edits: dict[str, str] | None = None) -> int:
    # Use this interpreter's tools even when the virtual environment is not activated.
    run = [sys.executable, "-m"]
    checked = subprocess.run(
        [*run, "mypy", "--config-file=", "--strict", "--explicit-package-bases", "--no-error-summary", *files],
        capture_output=True,
        text=True,
    )
    # mypy puts source diagnostics on stdout, even for syntax errors (exit 2).
    # A missing module can instead give exit 1 and only a launcher error.
    if checked.returncode and not checked.stdout.strip():
        raise SchemaError(checked.stderr.strip() or f"mypy failed with exit {checked.returncode}")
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
    steps = (["format"], ["check", "-q", "--fix", "--output-format", "concise"])
    if edits is not None:
        # Use the real file name for Ruff's import grouping and per-file rules.
        # Keep the resulting text for both Python and the module compiler.
        for file in files:
            key = str(file.resolve())
            data = edits[key].encode() if key in edits else file.read_bytes()
            for step in steps:
                formatted = subprocess.run(
                    [*ruff, *step, "--stdin-filename", file, "-"], input=data, capture_output=True
                )
                if formatted.returncode:
                    error = formatted.stderr.decode().removeprefix("error: Failed to parse ")
                    if str(file) not in error:
                        raise SchemaError(error.strip() or f"Ruff failed with exit {formatted.returncode}")
                    print(error, file=sys.stderr, end="")
                    return formatted.returncode
                data = formatted.stdout
            edits[key] = data.decode()
        return 0
    what = files[0] if len(files) == 1 else f"{len(files)} files"
    print(
        f"Ruff may rewrite {what} to format it and apply lint fixes, including removing unused imports.",
        file=sys.stderr,
        flush=True,
    )
    for step in steps:
        result = subprocess.run([*ruff, *step, *files], capture_output=True, text=True)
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
            print(result.stdout + result.stderr, file=sys.stderr, end="")
            return result.returncode
    return 0


def _compile(
    use: Path, file: Path, base: Path, module: Path, lines: bool, *, explain: bool = False, coverage: bool = False
) -> int:
    if not lines and (status := _validate([file])):
        return status
    loaded = Use(use, file)
    one = loaded.rule(str(file))
    said = Path(f"{base}.said.json")
    said.write_text(one.said(loaded.schema) + "\n", encoding="utf-8")
    flags = ["--explain"] if explain else ["--lines"] if lines or coverage else []
    return core.command("compile", [*flags, str(file), str(said), str(module), str(one.times)])


def _profile(args: argparse.Namespace, use: Path, base: Path, flags: list[str]) -> int:
    flags.extend(["--source", str(use), "--out", str(base)])
    if args.against is None:
        for suffix in ("wasm", "json"):
            last = Path(f"{base}.last.{suffix}")
            if last.is_file():
                flags.extend(["--against", str(last)])
    elif args.against != "clean":
        flags.extend(["--against", args.against])
    status = core.command("profile", flags)
    if not status:
        for suffix in ("wasm", "json"):
            shutil.copyfile(f"{base}.{suffix}", f"{base}.last.{suffix}")
    return status


def _make(target: str, *variables: str, private: Path | None = None) -> None:
    env = dict(os.environ, preview_build=str(private)) if private else None
    subprocess.run(["make", "-s", "--no-print-directory", target, *variables], check=True, env=env)
