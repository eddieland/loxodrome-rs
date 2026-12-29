"""Build from a private snapshot. Keep only the results of closed compilations."""

from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import sys
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from loxodrome.rules import core
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.fuzz.builds import Builds
from loxodrome.rules.load import printed
from loxodrome.rules.watch_python import Python
from loxodrome.rules.watch_rust import Rust


@dataclass(frozen=True)
class Module:
    """The exact output of one settled build, independent of the open map."""

    layout: str
    measures: tuple[bytes, ...]
    wasm: bytes
    source: str
    times: int
    section: str

    def same_code(self, other: Module) -> bool:
        """Only the rule declaration may differ when replaying settings."""
        if self.layout != other.layout or self.measures != other.measures or self.times != other.times:
            return False
        if self.source != other.source:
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
    """Control the compilers and isolate the inputs of each turn."""

    def __init__(self, work: Path, file: Path) -> None:
        self.work, self.file = work, file
        self.python = Python()
        self.rust = Rust()
        self.guarded = False
        self.why = ""
        self.reads: set[Path] = set()
        self.search: set[Path] = set()
        self.worker: subprocess.Popen[bytes] | None = None

    def close(self) -> None:
        """Cancel the build and its descendants on interruption."""
        self.python.close()
        self.rust.close()
        if (proc := self.worker) is not None:
            self.worker = None
            with suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                with suppress(ProcessLookupError):
                    os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()

    def build(self, observe: bool) -> Module:
        """Never infer the compiler inputs from a previous successful import."""
        self.reads.clear()
        self.search.clear()
        if self.file.suffix == ".rs":
            if not self.guarded:
                self.rust.close()
                if observe and not self.why:
                    self.why = "no SDK monitor"
                    print(f"Rust build reuse off for {self.file} — {self.why}.", file=sys.stderr, flush=True)
            with TemporaryDirectory(dir=self.work) as tmp:
                work = Path(tmp)
                reason = self.rust.build(work, self.file)
                if not reason:
                    self.why = ""
                    return self._result(work)
                if observe and self.why != reason:
                    self.why = reason
                    print(f"Rust build reuse off for {self.file} — {reason}.", file=sys.stderr, flush=True)
        if observe and self.file.suffix == ".py":
            with TemporaryDirectory(dir=self.work) as tmp:
                work = Path(tmp)
                reason = self.python.build(work, self.file)
                if not reason:
                    self.why = ""
                    return self._result(work)
                if self.why != reason:
                    self.why = reason
                    print(f"Python build reuse off for {self.file} — {reason}.", file=sys.stderr, flush=True)
        with TemporaryDirectory(dir=self.work) as tmp:
            work = Path(tmp)
            try:
                if observe and self.file.suffix == ".ts":
                    if self.why != "declarations can read outside the project":
                        self.why = "declarations can read outside the project"
                        print(f"TypeScript rebuilds every save — {self.why}.", file=sys.stderr, flush=True)
                    if sys.platform == "linux" and self.python.run(work, self.file):
                        return self._result(work)
                return self._build(work, observe)
            finally:
                if observe:
                    self._dependencies(work)

    def _dependencies(self, work: Path) -> None:
        # Keep failed lookups too. Adding the missing file can fix a build.
        for name, paths in (("reads", self.reads), ("search", self.search)):
            listing = work / name
            if listing.is_file():
                paths.update(Path(p) for p in json.loads(listing.read_bytes()) if os.path.isabs(p))
        # Cargo's top-level Make dep-info includes the local crates and
        # include! inputs, including files outside the workspace.
        for info in (work / "cargo").glob("**/*.d"):
            if info.parent.name in ("debug", "rule"):
                _, _, deps = info.read_text(encoding="utf-8").partition(": ")
                for path in re.split(r"(?<!\\) ", deps.strip()):
                    self.reads.add(Path(os.path.abspath(path.replace(r"\ ", " "))))

    def _build(self, work: Path, observe: bool) -> Module:
        # -B alone still reads time-based pycs, even during site initialization.
        cmd = [
            sys.executable,
            "-B",
            *(["-P"] if sys.version_info >= (3, 11) else []),
            "-X",
            f"pycache_prefix={work / 'bytecode'}",
            "-m",
            __name__,
            str(work),
            str(self.file),
        ]
        env = dict(
            os.environ, TMPDIR=str(work), NODE_DISABLE_COMPILE_CACHE="1", CARGO_BUILD_BUILD_DIR=str(work / "cargo")
        )
        if observe:
            cmd.append("observe")
        log = work / "diagnostics"
        with log.open("wb") as stream:
            self.worker = subprocess.Popen(
                cmd, env=env, start_new_session=True, stdin=subprocess.DEVNULL, stdout=stream, stderr=stream
            )
            try:
                failed = self.worker.wait() != 0
                self.worker = None
            finally:
                self.close()
        output = work / "rule.wasm"
        if failed or not output.exists():
            message = log.read_text(encoding="utf-8", errors="replace").strip()
            raise SchemaError(message.replace(str(work / "source") + "/", "") or f"could not build {self.file}")
        return self._result(work)

    def _result(self, work: Path) -> Module:
        output = work / "rule.wasm"
        folder = work / "source" / self.file.parent.parent
        layout = printed("layout", folder / "schema.toml")
        measures = tuple(p.read_bytes() for p in sorted((folder / "measures").glob("*.wasm")))
        wasm = output.read_bytes()
        section = core.rule_section(wasm)
        name = json.loads(section)["rule"]["id"]
        times = core.budgets(str(folder / "budgets.toml")).get(name, (1, ""))[0]
        source = core.digest((work / "source" / self.file).read_bytes())
        return Module(layout, measures, wasm, source, times, section)


def _compile(work: Path, file: Path, observe: bool) -> int:
    builds = Builds(work)
    reads: set[str] = set()
    original_stat = os.stat
    if observe and file.suffix == ".ts":
        os.environ["LOX_WATCH_INPUTS"] = str(work / "reads")
    if observe and file.suffix == ".py":
        # Observe source, data and import attempts in this disposable process.
        def opened(event: str, args: tuple[object, ...]) -> None:
            if event == "open" and isinstance(args[0], (str, bytes)) and args[1] in ("r", "r+", None):
                reads.add(os.path.abspath(os.fsdecode(args[0])))

        # CPython has no audit event for a failed exists()/is_file()
        # check. Keep the wrapper local to this single-use interpreter.
        def probed(path: Any, *args: Any, **kwargs: Any) -> os.stat_result:
            if kwargs.get("dir_fd") is None and isinstance(path, (str, bytes, Path)):
                reads.add(os.path.abspath(os.fsdecode(path)))
            return original_stat(path, *args, **kwargs)

        sys.addaudithook(opened)
        os.stat = probed
    try:
        builds.stage(file.parent.parent)
        # Rust uses the ordinary judge module even on a full checkout build.
        wasm = builds.plain(file, 1) if file.suffix == ".rs" else builds.module(file)
        (work / "rule.wasm").write_bytes(wasm)
    except (SchemaError, OSError, ValueError, subprocess.CalledProcessError) as problem:
        print(problem, file=sys.stderr)
        return 1
    finally:
        if observe and file.suffix == ".py":
            os.stat = original_stat
            (work / "reads").write_text(json.dumps(sorted(reads)), encoding="utf-8")
            (work / "search").write_text(json.dumps(sys.path), encoding="utf-8")
    return 0


if __name__ == "__main__":
    # Resolve compiler imports before making checkout helpers available.
    # A local typing.py or loxodrome package is not the tool we launched.
    sys.path.insert(0, str(Path.cwd()))
    sys.exit(_compile(Path(sys.argv[1]), Path(sys.argv[2]), "observe" in sys.argv[3:]))
