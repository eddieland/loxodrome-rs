"""Private builds for one watch. Keep the tools, never the imported project."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
from collections import OrderedDict
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

from loxodrome.rules import core
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.fuzz.builds import Builds, TreeReader
from loxodrome.rules.load import printed


def cargo_configs() -> list[Path]:
    """Cargo reads the checkout, every ancestor and its own home."""
    home = Path(os.environ.get("CARGO_HOME", Path.home() / ".cargo")).absolute()
    folders = [Path(".cargo"), *(path / ".cargo" for path in Path.cwd().parents), home]
    return [folder / name for folder in folders for name in ("config", "config.toml")]


def _custom_profile() -> bool:
    for path in cargo_configs():
        if not path.is_file():
            continue
        if sys.version_info >= (3, 11):
            import tomllib

            try:
                with path.open("rb") as stream:
                    config = tomllib.load(stream)
            except (OSError, ValueError):
                return True
            if "profile" in config or "include" in config:
                return True
        else:
            return True
    return False


@dataclass(frozen=True)
class Module:
    """The exact output of one settled build, independent of the open map."""

    layout: str
    measures: tuple[bytes, ...]
    wasm: bytes
    source: str
    times: int
    section: str
    preview: bool = False

    def same_code(self, other: Module) -> bool:
        """Only the rule declaration may differ when replaying settings."""
        if self.layout != other.layout or self.measures != other.measures or self.times != other.times:
            return False
        if self.preview != other.preview or self.source != other.source:
            return False
        before, after = self._parts(), other._parts()
        return before is not None and before == after

    def _parts(self) -> tuple[bytes, bytes] | None:
        # A Wasm custom section is zero, its unsigned LEB128 size, name and data.
        body = b"\x04rule" + self.section.encode()
        size = len(body)
        header = bytearray([0])
        while size >= 128:
            header.append((size & 127) | 128)
            size >>= 7
        header.append(size)
        left, found, right = self.wasm.partition(header + body)
        return (left, right) if found and found not in right else None


class Compiler:
    """One process group per watch. No builds survive a tool or workspace change."""

    def __init__(self, work: Path, file: Path) -> None:
        self.work, self.file = work, file
        self.live = False
        self.reusable = True
        self.staged: bytes | None = None
        self.imports: set[str] = set()
        self.files: dict[str, tuple[int, int, int]] = {}
        self.worker: subprocess.Popen[bytes] | None = None
        self.cache: OrderedDict[bytes, Module] = OrderedDict()

    def close(self) -> None:
        """Reap the compiler and cancel any work still in flight."""
        if (proc := self.worker) is not None:
            self.worker = None
            if proc.stdin:
                with suppress(BrokenPipeError):
                    proc.stdin.close()
            # Let an idle checker reap its child processes on EOF.
            if self.file.suffix == ".ts":
                with suppress(subprocess.TimeoutExpired):
                    proc.wait(timeout=0.25)
            if proc.poll() is None:
                with suppress(ProcessLookupError):
                    os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    with suppress(ProcessLookupError):
                        os.killpg(proc.pid, signal.SIGKILL)
            if proc.stdout:
                proc.stdout.close()
            proc.wait()

    def build(self, rebuild: bool, base: bytes, retire: Callable[[], None] | None = None) -> Module:
        """Run one clean import and return only a completed build."""
        if self.worker and self.worker.poll() is not None:
            self.close()
        typescript = (
            self.live and self.reusable and self.file.suffix == ".ts" and Path("node_modules/typescript").is_dir()
        )
        # The two profiles need the same overflow and assertion behaviour.
        # Encoded flags take precedence even over the recipe's RUSTFLAGS.
        preview = (
            self.live
            and self.file.suffix == ".rs"
            and "CARGO_ENCODED_RUSTFLAGS" not in os.environ
            and "CARGO_PROFILE_RELEASE_DEBUG_ASSERTIONS" not in os.environ
            and "CARGO_PROFILE_SMALL_DEBUG_ASSERTIONS" not in os.environ
            and not any(key.startswith(("CARGO_PROFILE_WATCH_", "CARGO_PROFILE_RULE_")) for key in os.environ)
            and not _custom_profile()
        )
        # Replace a checker when helpers change. A Cargo config edit
        # can also move a warm preview back to the ordinary build.
        if (typescript and base != self.staged) or (self.file.suffix == ".rs" and not preview):
            self.close()
        warm = typescript or (self.live and sys.platform == "linux" and (self.file.suffix == ".py" or preview))
        refresh = (
            not typescript
            and self.file.is_file()
            and self.staged == base
            and self.worker is not None
            and self.files == _snapshot(self.work / "source")
        )
        self.staged = None
        output = self.work / "rule.wasm"
        output.unlink(missing_ok=True)
        log = self.work / "diagnostics"
        if self.worker is None:
            mode = "warm" if warm else str(int(rebuild))
            cmd = [sys.executable, "-B", "-m", __name__, str(self.work), str(self.file), mode]
            if preview:
                cmd.append("--preview")
            env = dict(os.environ, TMPDIR=str(self.work), NODE_COMPILE_CACHE=str(self.work / "node-cache"))
            with log.open("wb") as stream:
                self.worker = subprocess.Popen(
                    cmd,
                    env=env,
                    start_new_session=True,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE if warm else stream,
                    stderr=stream,
                )
        proc = self.worker
        try:
            if warm:
                assert proc.stdin and proc.stdout
                proc.stdin.write(b"F" if refresh else b"1" if rebuild else b"0")
                proc.stdin.flush()
                if retire:
                    retire()
                status = proc.stdout.read(1)
                if not status:
                    self.close()
                failed = status not in (b"+", b"*")
                if status == b"+" and output.is_file():
                    if not typescript:
                        self.files = _snapshot(self.work / "source")
                    self.staged = base
            else:
                failed = proc.wait() != 0
                self.close()
        except BaseException:
            self.close()
            raise
        if failed or not output.exists():
            message = log.read_text(encoding="utf-8", errors="replace").strip()
            raise SchemaError(message.replace(str(self.work / "source") + "/", "") or f"could not build {self.file}")
        if self.file.suffix == ".py":
            self.imports.update(json.loads((self.work / "imports").read_bytes()))
        folder = self.work / "source" / self.file.parent.parent
        layout = printed("layout", folder / "schema.toml")
        measures = tuple(p.read_bytes() for p in sorted((folder / "measures").glob("*.wasm")))
        wasm = output.read_bytes()
        section = core.rule_section(wasm)
        name = json.loads(section)["rule"]["id"]
        times = core.budgets(str(folder / "budgets.toml")).get(name, (1, ""))[0]
        return Module(
            layout,
            measures,
            wasm,
            core.digest((self.work / "source" / self.file).read_bytes()),
            times,
            section,
            preview,
        )

    def keep(self, key: bytes, module: Module) -> None:
        """Bound undo history by count and size. Never keep map readings here."""
        self.cache[key] = module
        self.cache.move_to_end(key)
        size = sum(len(m.wasm) + len(m.layout) + sum(map(len, m.measures)) for m in self.cache.values())
        while len(self.cache) > 4 or size > 8 * 1024**2:
            _, m = self.cache.popitem(last=False)
            size -= len(m.wasm) + len(m.layout) + sum(map(len, m.measures))


def fingerprint(paths: list[str], rebuild: bool) -> bytes:
    """Include names, absences and file contents. The watcher separately guards the loaded tools."""
    digest = hashlib.sha256(bytes([rebuild]))
    for path in sorted(paths):
        digest.update(os.fsencode(path) + b"\0")
        try:
            data = Path(path).read_bytes()
        except FileNotFoundError:
            digest.update(b"-")
        else:
            digest.update(b"+" + hashlib.sha256(data).digest())
    return digest.digest()


def _snapshot(root: Path) -> dict[str, tuple[int, int, int]]:
    """Detect writes from an import, including new packages and helper files."""

    def files(folder: Path) -> dict[str, tuple[int, int, int]]:
        entries: dict[str, tuple[int, int, int]] = {}
        with os.scandir(folder) as children:
            for child in children:
                stat = child.stat(follow_symlinks=False)
                entries[child.path] = (stat.st_ino, stat.st_ctime_ns, stat.st_size)
                if child.is_dir(follow_symlinks=False):
                    entries.update(files(Path(child.path)))
        return entries

    return files(root)


def _compile(
    work: Path,
    file: Path,
    rebuild: bool,
    *,
    refresh: bool = False,
    warm: bool = False,
    preview: bool = False,
    reader: TreeReader | None = None,
) -> int:
    builds = Builds(work)
    builds.reader = reader
    try:
        if refresh:
            shutil.copyfile(file, builds.root / file)
            builds.prepared.add(file.parent.parent)
        else:
            if builds.root.exists():
                shutil.rmtree(builds.root)
            builds.stage(file.parent.parent, measures=True if rebuild else None)
        before = _snapshot(builds.root) if warm else {}
        # An example may import another package from the checkout. A
        # timestamp-based pyc can hide an edit within the same second.
        loaded = set(sys.modules)
        sys.pycache_prefix = str(work / "bytecode")
        (work / "rule.wasm").write_bytes(builds.module(file, preview=preview))
        if file.suffix == ".py":
            paths = []
            for name in sys.modules.keys() - loaded:
                filename = getattr(sys.modules[name], "__file__", None)
                if filename and Path(filename).is_absolute():
                    path = Path(filename)
                    if path.is_relative_to(builds.origin) and not path.is_relative_to(work):
                        paths.append(str(path.relative_to(builds.origin)))
            (work / "imports").write_text(json.dumps(paths), encoding="utf-8")
        if warm and before != _snapshot(builds.root):
            # Discard the private copy on the next request.
            return 2
    except (SchemaError, OSError, ValueError, subprocess.CalledProcessError) as problem:
        print(problem, file=sys.stderr)
        return 1
    return 0


def _serve(work: Path, file: Path, preview: bool) -> None:
    # Fork only in this clean, single-threaded Linux interpreter. The parent
    # running Wasmtime can have native worker threads. No rule, helper, map
    # or user code has been loaded here. Each child gets private imports.
    signal.signal(signal.SIGTERM, lambda *_: None)
    while request := os.read(0, 1):
        os.ftruncate(2, 0)
        os.lseek(2, 0, os.SEEK_SET)
        pid = os.fork()
        if pid == 0:
            signal.signal(signal.SIGTERM, signal.SIG_DFL)
            os.dup2(2, 1)
            with open(os.devnull) as empty:
                os.dup2(empty.fileno(), 0)
            status = _compile(work, file, request == b"1", refresh=request == b"F", warm=True, preview=preview)
            sys.stderr.flush()
            sys.stdout.flush()
            os._exit(status)
        _, code = os.waitpid(pid, 0)
        os.write(1, {0: b"+", 2: b"*"}.get(os.waitstatus_to_exitcode(code), b"-"))


if __name__ == "__main__":
    work, file = Path(sys.argv[1]), Path(sys.argv[2])
    preview = sys.argv[4:] == ["--preview"]
    if sys.argv[3] == "warm":
        if file.suffix == ".ts":
            from loxodrome.rules.watch_typescript import Reader

            with Reader() as read:
                reply = os.dup(1)
                os.dup2(2, 1)
                while request := os.read(0, 1):
                    os.ftruncate(2, 0)
                    os.lseek(2, 0, os.SEEK_SET)
                    status = _compile(work, file, request == b"1", reader=read)
                    sys.stderr.flush()
                    os.write(reply, b"+" if status == 0 else b"-")
        else:
            _serve(work, file, preview)
    else:
        sys.exit(_compile(work, file, sys.argv[3] == "1", preview=preview))
