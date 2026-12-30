"""Compile simple declarations in a private tree from a clean interpreter.

Only the declaration executes in Python. The judge body goes to the Wasm
compiler. When the declaration needs general Python, run the normal builder
instead. Successful imports and file notifications cannot prove this property.
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from contextlib import suppress
from importlib.machinery import all_suffixes
from pathlib import Path

from loxodrome import _loxodrome_rs, rules
from loxodrome.rules import build, watch_process
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.load import printed

_CONSTRUCTORS = {
    "Above",
    "AtLeast",
    "AtMost",
    "Band",
    "Below",
    "Example",
    "also",
    "draw",
    "fails",
    "meters",
    "mm",
    "no_verdict",
}
_TOOLS = Path(rules.__file__).parent.parent
_BINARY = Path(_loxodrome_rs.__file__)


def _literal(node: ast.expr, names: set[str]) -> bool:
    """A literal tree may call only the imported declaration constructors."""
    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, ast.Name):
        return node.id in names
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        return isinstance(node.operand, ast.Constant)
    if isinstance(node, (ast.List, ast.Tuple)):
        return all(_literal(e, names) for e in node.elts)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        return node.func.id in _CONSTRUCTORS & names and _arguments(node, names)
    return False


def _arguments(call: ast.Call, names: set[str]) -> bool:
    return all(_literal(a, names) for a in call.args) and all(
        k.arg is not None and _literal(k.value, names) for k in call.keywords
    )


def _closed(source: bytes, folder: Path) -> str:
    # Parse the same encoding Python will execute. Do not load user codecs.
    if re.search(rb"coding[:=]", b"\n".join(source.splitlines()[:2])):
        return "source encoding declaration"
    try:
        tree = ast.parse(source.decode("utf-8"))
    except (SyntaxError, ValueError, RecursionError):
        return "incomplete Python source"
    kinds = ".".join((*folder.parts, "kinds"))
    imported: set[str] = set()
    constants: set[str] = set()
    judge = ""
    for statement in tree.body:
        if isinstance(statement, ast.ImportFrom) and not statement.level and not judge and not constants:
            if statement.module not in ("loxodrome.rules", kinds):
                return f"import of {statement.module} can read outside the private build"
            for alias in statement.names:
                name = alias.name
                if alias.asname or name.startswith("_") or name == "*" or name in imported:
                    return "dynamic or overlapping imports"
                if statement.module == kinds:
                    if name in _CONSTRUCTORS or name == "rule":
                        return "shadowed constructor"
                elif name not in rules.__all__:
                    return "non-public import"
                imported.add(name)
        elif isinstance(statement, ast.FunctionDef) and not judge:
            args = statement.args
            if (
                len(statement.decorator_list) != 1
                or not isinstance(decorator := statement.decorator_list[0], ast.Call)
                or not isinstance(decorator.func, ast.Name)
                or decorator.func.id != "rule"
                or "rule" not in imported
                or not _arguments(decorator, imported)
                or statement.name in imported | constants
                or statement.name.startswith("__")
                or getattr(statement, "type_params", None)
                or args.defaults
                or args.kwonlyargs
                or args.vararg
                or args.kwarg
                or args.posonlyargs
                or not all(isinstance(a.annotation, ast.Name) and a.annotation.id in imported for a in args.args)
                or not isinstance(statement.returns, ast.Name)
                or statement.returns.id not in imported
            ):
                return "executable decorator, annotation or default"
            judge = statement.name
        elif isinstance(statement, ast.Assign) and len(statement.targets) == 1:
            target = statement.targets[0]
            if (
                not isinstance(target, ast.Name)
                or not target.id.isupper()
                or target.id in imported
                or target.id == judge
                or not _literal(statement.value, imported | constants)
            ):
                return "executable module expression can read outside the private build"
            constants.add(target.id)
        elif isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant):
            continue
        else:
            return "module code can read outside the private build"
    return "" if judge else "no decorated judge"


def _tools() -> bytes:
    """Bind the parent and every version of its worker to the same tool bytes."""
    digest = hashlib.sha256(sys.version.encode())
    for path in [Path(sys.executable), _BINARY, *sorted(_TOOLS.rglob("*.py"))]:
        digest.update(os.fsencode(path) + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.digest()


def _shadows(file: Path) -> str:
    # The cold build adds its staged directory in front of the checkout.
    # A regular package (even one installed later) can take precedence
    # over a namespace. Do not ask Python to execute a finder to check.
    suffixes = [*all_suffixes(), ".pyi"]

    def module(p: Path) -> bool:
        return any(p.with_suffix(ext).is_file() for ext in suffixes)

    if (
        os.environ.get("PYTHONPATH")
        or os.environ.get("MYPYPATH")
        or "sitecustomize" in sys.modules
        or "usercustomize" in sys.modules
    ):
        return "custom Python startup"
    if module(Path("sitecustomize")) or module(Path("usercustomize")) or module(Path("loxodrome")):
        return "local Python startup or compiler"
    # A checkout can also shadow the checker's built-in types.
    if any(
        p.stem in sys.stdlib_module_names and (p.suffix in (".py", ".pyi") or module(p / "__init__"))
        for p in Path.cwd().iterdir()
    ):
        return "local module may shadow library types"
    for parent in file.parents:
        if module(parent / "__init__") or (parent.name and module(parent)):
            return "project package initializer or shadowing module"
    if module(Path("loxodrome/__init__")) or (file.parent.parent / "kinds.pyi").exists():
        return "local type or library overrides"
    if module(file.with_suffix("") / "__init__"):
        return "a package shadows the rule file"
    head = file.parts[0]
    for entry in sys.path[1:]:
        path = Path(entry)
        if path.is_file():
            return "archive on the import path"
        if path.is_dir() and path.resolve() != Path.cwd():
            if (path / head).exists() or module(path / head):
                return "another package on the import path"
            if path.name in ("site-packages", "dist-packages"):
                for pth in path.glob("*.pth"):
                    if pth.read_bytes().strip() != os.fsencode(_TOOLS.parent):
                        return "custom package search path"
    return ""


def _inputs(file: Path) -> tuple[dict[Path, bytes], str]:
    folder = file.parent.parent
    if (
        sys.version_info < (3, 11)
        or sys.platform != "linux"
        or not all(part.isidentifier() for part in file.with_suffix("").parts)
    ):
        return {}, "requires Linux and a regular module path"
    if not file.is_file():
        return {}, "missing rule"
    source = file.read_bytes()
    if why := _closed(source, folder):
        return {}, why
    if why := _shadows(file):
        return {}, why
    measures = folder / "measures"
    binaries = sorted(measures.glob("*.wasm"))
    if not binaries and (measures / "Cargo.toml").is_file():
        return {}, "custom measures require a build"
    paths = [folder / "schema.toml", file.with_suffix(".toml"), folder / "budgets.toml", *binaries]
    paths.extend(p for p in folder.glob("words.*") if p.is_file())
    files = {file: source, **{path: path.read_bytes() for path in paths if path.is_file()}}
    if paths[0] not in files:
        return {}, "missing schema"
    return files, ""


class Python:
    """One interpreter with no project imports. Fork a disposable child per build."""

    def __init__(self) -> None:
        self.worker: subprocess.Popen[bytes] | None = None
        self.tool: bytes | None = None
        self.key: bytes | None = None
        self.wasm = b""

    def close(self) -> None:
        """Drop the one-entry cache and terminate the template and its child."""
        self.key = self.tool = None
        self.wasm = b""
        if (proc := self.worker) is not None:
            self.worker = None
            if proc.stdin:
                with suppress(BrokenPipeError):
                    proc.stdin.close()
            watch_process.stop(proc)
            if proc.stdout:
                proc.stdout.close()

    def build(self, work: Path, file: Path) -> str:
        """Return a reason for a fresh build, or write the completed module."""
        files, why = _inputs(file)
        if why:
            self.close()
            return why
        # This identity lives only as long as the loaded compiler. Inputs
        # watches the interpreter and installed package and requires a
        # restart on replacement. No cache survives a worker restart.
        if self.tool is None:
            self.tool = _tools()
        folder = file.parent.parent
        root = work / "source"
        (root / file.parent).mkdir(parents=True)
        for path, contents in files.items():
            dest = root / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(contents)
        kinds = folder / "kinds.py"
        try:
            files[kinds] = printed("python", root / folder / "schema.toml").encode()
        except SchemaError as problem:
            self.close()
            raise SchemaError(str(problem).replace(str(root) + "/", "")) from None
        (root / kinds).write_bytes(files[kinds])
        digest = hashlib.sha256(self.tool)
        for path, contents in sorted(files.items()):
            digest.update(os.fsencode(path) + b"\0")
            digest.update(hashlib.sha256(contents).digest())
        output = work / "rule.wasm"
        if self.key == digest.digest():
            output.write_bytes(self.wasm)
            return ""
        self.key = None
        if self.run(work, file):
            (root / file).write_bytes(files[file])
            self.wasm = output.read_bytes()
            self.key = digest.digest()
            return ""
        return "private compiler stopped"

    def run(self, work: Path, file: Path) -> bool:
        """Compile once in a new process, sharing only the imported tools."""
        if self.worker is None:
            # The parent watcher may already have Wasmtime threads. Fork only
            # in a separate, single-threaded process without site or .pth files.
            script = (
                "import sys; sys.path.insert(0,sys.argv[1]); from loxodrome.rules.watch_python import serve; serve()"
            )
            self.worker = watch_process.start(
                [
                    sys.executable,
                    "-I",
                    "-S",
                    "-B",
                    "-X",
                    f"pycache_prefix={work.parent / 'empty'}",
                    "-c",
                    script,
                    str(_TOOLS.parent),
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
        proc = self.worker
        assert proc.stdin and proc.stdout
        try:
            proc.stdin.write(json.dumps([str(work), str(file)]).encode() + b"\n")
            proc.stdin.flush()
            result = proc.stdout.read(1)
            if result == b"+" and (work / "rule.wasm").is_file():
                return True
            if result == b"-":
                message = (work / "diagnostics").read_text(encoding="utf-8", errors="replace").strip()
                raise SchemaError(message.replace(str(work / "source") + "/", "") or f"could not build {file}")
        except BrokenPipeError:
            pass
        self.close()
        return False


def serve() -> None:
    """The process that holds the imported compiler never loads a rule."""
    seed: Path | None = None
    for line in sys.stdin.buffer:
        work, file = map(Path, json.loads(line))
        # Seed mypy with the installed library alone in an empty directory.
        # Every project file (including kinds) is checked in a disposable
        # copy, so a same-size edit within one second cannot hit its cache.
        if seed is None:
            seed = work.parent / "types"
            seed.mkdir(exist_ok=True)
            subprocess.run(
                [*build._mypy(), "-c", "import loxodrome.rules"],
                cwd=seed,
                env=dict(os.environ, MYPY_CACHE_DIR=str(seed)),
                stdout=subprocess.DEVNULL,
            )
        pid = os.fork()
        if pid == 0:
            try:
                with (work / "diagnostics").open("wb") as log:
                    os.dup2(log.fileno(), 2)
                    os.dup2(2, 1)
                with open(os.devnull) as empty:
                    os.dup2(empty.fileno(), 0)
                shutil.copytree(seed, work / "types")
                os.environ["MYPY_CACHE_DIR"] = str(work / "types")
                os.chdir(work / "source")
                sys.path.insert(0, str(Path.cwd()))
                status = build._compile(
                    file.parent.parent, file, work / "module", work / "rule.wasm", False, coverage=True
                )
                sys.stderr.flush()
            except BaseException as problem:
                print(problem, file=sys.stderr, flush=True)
                os._exit(1)
            os._exit(status)
        _, code = os.waitpid(pid, 0)
        os.write(1, b"+" if code == 0 else b"-")
