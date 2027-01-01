"""Build in a private tree, retaining the author's relative import paths."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from loxodrome.rules import build, core
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.fuzz.maps import Record
from loxodrome.rules.load import copies, printed


class Builds:
    """One command owns the temporary tree, even if a worker must be killed."""

    def __init__(self, work: Path) -> None:
        self.work = work
        self.origin = Path.cwd()
        self.root = work / "source"
        self.out = work / "modules"
        self.out.mkdir(exist_ok=True)
        self.prepared: set[Path] = set()

    def stage(
        self, use: Path, source_folder: Path | None = None, *, measures: bool | None = None, partial: bool = False
    ) -> None:
        """Copy inputs once and generate kinds out of the source tree.

        With `partial` leave out a rule that may not be read. The caller has to name it.
        """
        if use in self.prepared:
            return
        self.prepared.add(use)
        folder = self.root / use
        folder.mkdir(parents=True, exist_ok=True)
        original = source_folder or use
        home = original.resolve()
        for part in reversed(use.parts):
            home = home.parent if home.name == part else home
        copies[self.root.resolve()] = home
        for parent in use.parents if original == use else ():
            init = parent / "__init__.py"
            if init.is_file():
                shutil.copyfile(init, self.root / init)
        for source in original.iterdir():
            if source.is_file() and (
                source.name.startswith("words.")
                or (source.suffix in (".py", ".ts", ".toml", ".rs") and source.stem != "kinds")
            ):
                shutil.copyfile(source, folder / source.name)
        for sub in ("rules", "measures"):
            for source in (original / sub).rglob("*"):
                if source.suffix in (".py", ".ts", ".rs", ".toml", ".wasm") and source.is_file():
                    dest = folder / source.relative_to(original)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    try:
                        shutil.copyfile(source, dest)
                    except PermissionError:
                        if not partial or sub != "rules":
                            raise
        # A wheel uses the supplied modules. A checkout can ask for a fresh
        # edition. All later readers, including the judge, need the same copy.
        if measures is None:
            measures = not any((folder / "measures").glob("*.wasm"))
        if measures and (folder / "measures/Cargo.toml").is_file():
            self._make("own-measures", folder)
        # The compiler follows Python imports on disk as well as loading
        # their declarations. Both must see the same generated definitions.
        (folder / "kinds.py").write_text(printed("python", folder / "schema.toml"), encoding="utf-8")

    @contextmanager
    def inside(self) -> Generator[None]:
        """Load Python modules from the copy without caching a changed file."""
        before = sys.dont_write_bytecode
        sys.dont_write_bytecode = True
        os.chdir(self.root)
        sys.path.insert(0, str(self.root))
        try:
            yield
        finally:
            sys.dont_write_bytecode = before
            sys.path.remove(str(self.root))
            os.chdir(self.origin)

    def _make(self, target: str, path: Path, *, out: Path | None = None, explain: bool = False) -> None:
        if not re.fullmatch(r"[a-zA-Z0-9_./-]+", path.as_posix()):
            raise SchemaError(f"cannot build this path with make {path}")
        if not (self.origin / "Makefile").is_file():
            raise SchemaError("use a loxodrome checkout for Rust and custom measurements")
        cargo = self.work / "cargo"
        args = ["make", "-s", "--no-print-directory", target, f"WASM={cargo}/wasm32-unknown-unknown/small"]
        if target == "own-measures":
            args.append(f"use={path}")
        else:
            args.extend(
                [
                    f"rule={path}",
                    f"use={path.parent.parent}",
                    f"profiling={out or self.out}",
                    f"lines_target={cargo}",
                ]
            )
            if explain:
                args.append("explain=1")
        subprocess.run(
            args, cwd=self.origin, env=dict(os.environ, CARGO_TARGET_DIR=str(cargo)), stdout=sys.stderr, check=True
        )

    def module(self, file: Path, *, use: Path | None = None, explain: bool = False) -> bytes:
        """Read a module or build it with line information."""
        if file.suffix == ".wasm":
            return file.read_bytes()
        if file.parent.name != "rules" or not file.is_file() or file.suffix not in (".rs", ".py", ".ts"):
            raise SchemaError(f"give a rule under rules/ beside schema.toml, got {file}")
        if use is None:
            file = build._relative(file)
            self.stage(file.parent.parent)
        else:
            self.stage(use, file.parent.parent)
            file = use / "rules" / file.name
        base = self.out / file.name
        module = Path(f"{base}.wasm")
        if file.suffix == ".rs":
            self._make("foreign-lines", self.root / file, explain=explain)
        else:
            with self.inside():
                _compile(self.origin, file, base, module, explain=explain)
        return module.read_bytes()

    def plain(self, file: Path, times: int) -> bytes:
        """Build the ordinary module from the same staged inputs as the explanation."""
        base = self.out / file.name
        if file.suffix == ".rs":
            plain = self.out / "plain"
            plain.mkdir(exist_ok=True)
            self._make("foreign-plain", self.root / file, out=plain)
            return (plain / f"{file.name}.wasm").read_bytes()
        module = Path(f"{base}.plain.wasm")
        inputs = ["--kinds", ".".join((*file.parent.parent.parts, "kinds")), str(file)]
        if file.suffix == ".ts":
            inputs = [f"{base}.tree.json", str(file.parent.parent / "kinds.py")]
        with self.inside():
            if core.command("compile", [*inputs, f"{base}.said.json", str(module), str(times)]):
                raise SchemaError(f"could not build {file}")
        return module.read_bytes()

    def variant(self, file: Path, number: Record, other: float) -> bytes | None:
        """Re-import the edited source so declarations and judge change together."""
        if file.suffix not in (".py", ".ts"):
            return None
        source = self.root / number["file"]
        if file.suffix == ".ts":
            source = self.root / file.parent.parent / number["file"]
        if not source.resolve().is_relative_to(self.root) or not source.is_file():
            return None
        text = source.read_text(encoding="utf-8")
        lines = text.splitlines(keepends=True)
        row, col = number["line"] - 1, number["column"] - 1
        if not 0 <= row < len(lines):
            return None
        line = lines[row]
        token = re.match(r"-?(?:[0-9][0-9_]*(?:\.[0-9_]*)?|\.[0-9_]+)(?:[eE][+-]?[0-9_]+)?", line[col:])
        if not token or float(token[0]) != number["count"]:
            return None
        value = str(int(other)) if other.is_integer() and not re.search(r"[.eE]", token[0]) else repr(other)
        lines[row] = line[:col] + value + line[col + len(token[0]) :]
        out = self.out / "variant.wasm"
        source.write_text("".join(lines), encoding="utf-8")
        try:
            # A fresh interpreter also reloads constants imported from helpers.
            proc = subprocess.run(
                [sys.executable, "-B", "-m", __name__, str(self.origin), str(file), str(out)],
                cwd=self.root,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return out.read_bytes() if proc.returncode == 0 else None
        finally:
            source.write_text(text, encoding="utf-8")


def _compile(origin: Path, file: Path, base: Path, module: Path, *, explain: bool = False) -> None:
    folder = file.parent.parent
    if file.suffix == ".py":
        status = build._compile(folder, file, base, module, True, explain=explain)
    else:
        origin = _typescript(origin, base.parent.parent)
        schema = folder / "schema.toml"
        (folder / "kinds.ts").write_text(printed("typescript", schema), encoding="utf-8")
        layout = printed("layout", schema)
        data = Path(f"{base}.schema.json")
        data.write_text(layout, encoding="utf-8")
        result = subprocess.run(
            ["node", "typescript/build.mjs", data, folder.resolve(), file.resolve(), base],
            cwd=origin,
            stdout=sys.stderr,
            stderr=subprocess.PIPE,
            text=True,
        )
        if result.returncode:
            prefix = os.path.relpath(Path.cwd(), origin) + os.sep
            raise SchemaError(result.stderr.strip().replace(prefix, "") or f"could not build {file}")
        said = Path(f"{base}.said.json")
        filled = core.fill_for_compiler(str(schema), said.read_text(encoding="utf-8"), str(file.with_suffix(".toml")))
        said.write_text(filled, encoding="utf-8")
        times = core.budgets(str(folder / "budgets.toml")).get(json.loads(filled)["rule"]["id"], (1, ""))[0]
        status = core.command(
            "compile",
            [
                "--explain" if explain else "--lines",
                f"{base}.tree.json",
                str(folder / "kinds.py"),
                str(said),
                str(module),
                str(times),
            ],
        )
    if status:
        raise SchemaError(f"could not build {file}")


def _typescript(origin: Path, work: Path) -> Path:
    # Keep the checkout's installed tools read-only. A cold checkout
    # needs the same locked compiler as make types, once per command.
    if not (origin / "typescript/build.mjs").is_file():
        raise SchemaError("use a loxodrome checkout for TypeScript")
    if (origin / "node_modules/typescript").is_dir():
        return origin
    tools = work / "typescript-tools"
    if not (tools / "node_modules/.modules.yaml").is_file():
        shutil.copytree(origin / "typescript", tools / "typescript", dirs_exist_ok=True)
        for name in ("tsconfig.json", "package.json", "pnpm-lock.yaml"):
            shutil.copyfile(origin / name, tools / name)
        # On another disk pnpm would start an empty store and leave it behind. Name the checkout's.
        store = subprocess.check_output(["pnpm", "store", "path"], cwd=origin, text=True).strip()
        install = ["pnpm", "install", "--frozen-lockfile", "--silent", "--store-dir", store]
        subprocess.run(install, cwd=tools, stdout=sys.stderr, check=True)
    return tools


def _module(file: Path) -> bytes:
    """Build a single module for callers that do not need the working tree."""
    with TemporaryDirectory(prefix="lox_fuzz_") as temp:
        return Builds(Path(temp)).module(file)


if __name__ == "__main__":
    _compile(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]).with_suffix(""), Path(sys.argv[3]))
