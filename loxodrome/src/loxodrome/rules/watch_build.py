"""Build from a private snapshot. Keep only the results of closed compilations."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from loxodrome.rules import build, core, watch_process
from loxodrome.rules.errors import SchemaError
from loxodrome.rules.fuzz.builds import Builds
from loxodrome.rules.load import _checked_kinds, printed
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
        self.slow = self.warned = False
        self.reads: set[Path] = set()
        self.search: set[Path] = set()
        self.directories: set[Path] = set()
        self.worker: subprocess.Popen[bytes] | None = None

    def close(self) -> None:
        """Cancel the build and its descendants on interruption."""
        self.python.close()
        self.rust.close()
        if (proc := self.worker) is not None:
            self.worker = None
            watch_process.stop(proc)

    def build(self, observe: bool) -> Module:
        """Never infer the compiler inputs from a previous successful import."""
        self.reads.clear()
        self.search.clear()
        self.directories.clear()
        if self.file.suffix == ".py":
            _checked_kinds(self.file.parent.parent)
        self.slow = not observe
        with TemporaryDirectory(dir=self.work) as tmp:
            work = Path(tmp)
            if self.file.suffix == ".rs":
                if not self.guarded:
                    self.rust.close()
                if not (reason := self.rust.build(work, self.file)):
                    return self._result(work)
                language = "Rust"
            elif observe and self.file.suffix == ".py":
                if not (reason := self.python.build(work, self.file)):
                    return self._result(work)
                language = "Python"
            else:
                reason = "declarations can read outside the project"
                language = "TypeScript"
            self.slow = True
            if observe and not self.warned:
                print(
                    f"{language} build reuse off for {self.file} — {reason}. Judging afresh on every save.",
                    file=sys.stderr,
                    flush=True,
                )
                self.warned = True
            try:
                return self._build(work, observe)
            finally:
                if observe:
                    self._dependencies(work)

    def _dependencies(self, work: Path) -> None:
        # Keep failed lookups too. Adding the missing file can fix a build.
        for name, paths in (
            ("reads", self.reads),
            ("reads.data", self.reads),
            ("search", self.search),
            ("reads.dirs", self.directories),
        ):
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
            self.worker = watch_process.start(cmd, env=env, stdin=subprocess.DEVNULL, stdout=stream, stderr=stream)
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
    directories: set[str] = set()
    original_stat = os.stat
    if observe and file.suffix == ".ts":
        os.environ["LOX_WATCH_INPUTS"] = str(work / "reads")
    if observe and file.suffix == ".py":
        # Observe source, data and import attempts in this disposable process.
        def opened(event: str, args: tuple[object, ...]) -> None:
            if event in {"os.listdir", "os.scandir"} and isinstance(args[0], (str, bytes)):
                directories.add(os.path.abspath(os.fsdecode(args[0])))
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
        if file.suffix == ".py":
            from functools import partial

            from loxodrome.rules.watch_project import project

            # Mypy can import project helpers. Keep its project cache local
            # to this turn and let Ruff edit only the copy.
            for variable in ("PYTHONPATH", "MYPYPATH"):
                if value := os.environ.get(variable):
                    os.environ[variable] = os.pathsep.join(os.path.abspath(p) for p in value.split(os.pathsep))
            paths = [p for p in os.getenv("MYPYPATH", "").split(os.pathsep) if p and p != str(builds.origin)]
            os.environ["MYPYPATH"] = os.pathsep.join([*paths, str(builds.root), str(builds.origin)])
            os.environ["MYPY_CACHE_DIR"] = os.devnull
            if not file.is_file():
                raise SchemaError(f"missing rule {file}")
            with builds.inside():
                source = file.read_bytes()
                status = build._compile(
                    file.parent.parent,
                    file,
                    work / "module",
                    work / "rule.wasm",
                    False,
                    coverage=True,
                    load=partial(project, builds.origin),
                )
                file.write_bytes(source)
                return status
        wasm = builds.plain(file, 1) if file.suffix == ".rs" else builds.module(file)
        (work / "rule.wasm").write_bytes(wasm)
    except (SchemaError, OSError, ValueError, subprocess.CalledProcessError) as problem:
        print(problem, file=sys.stderr)
        return 1
    finally:
        if observe and file.suffix == ".py":
            os.stat = original_stat
            (work / "reads").write_text(json.dumps(sorted(reads)), encoding="utf-8")
            (work / "reads.dirs").write_text(json.dumps(sorted(directories)), encoding="utf-8")
            (work / "search").write_text(json.dumps(sys.path), encoding="utf-8")
    return 0


if __name__ == "__main__":
    # Resolve compiler imports before making checkout helpers available.
    # A local typing.py or loxodrome package is not the tool we launched.
    sys.path.insert(0, str(Path.cwd()))
    sys.exit(_compile(Path(sys.argv[1]), Path(sys.argv[2]), "observe" in sys.argv[3:]))
