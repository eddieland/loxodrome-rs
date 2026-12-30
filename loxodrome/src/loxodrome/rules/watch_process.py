"""Keep the owner of a compiler group alive long enough to collect it."""

from __future__ import annotations

import fcntl
import os
import select
import signal
import stat
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from types import FrameType
from typing import IO

_STOP = {signal.SIGINT, signal.SIGHUP, signal.SIGTERM, signal.SIGQUIT}
_MARK = ".lox-watch"


@contextmanager
def workspace() -> Iterator[Path]:
    """Reclaim only marked, unlocked workspaces belonging to this user."""
    from tempfile import TemporaryDirectory

    with TemporaryDirectory(prefix="lox_watch_") as tmp:
        work = Path(tmp).resolve()
        # Write the identifying name only after locking. A simultaneous
        # startup sees either an empty marker or a live lock. A kill
        # releases the lock even when no cleanup code can run.
        with (work / _MARK).open("xb") as owner:
            fcntl.flock(owner, fcntl.LOCK_EX)
            owner.write(work.name.encode())
            owner.flush()
            for old in work.parent.glob("lox_watch_*"):
                if old == work:
                    continue
                with suppress(OSError):
                    _reclaim(old)
            yield work


def _reclaim(old: Path) -> None:
    import shutil

    info = old.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        return
    flags = os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(old / _MARK, flags), "rb") as mark:
        marker = os.fstat(mark.fileno())
        if not stat.S_ISREG(marker.st_mode) or marker.st_uid != info.st_uid or marker.st_nlink != 1:
            return
        fcntl.flock(mark, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if mark.read(256) == os.fsencode(old.name) and os.path.samestat(info, old.lstat()):
            shutil.rmtree(old)


def start(
    command: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    stdin: int = subprocess.DEVNULL,
    stdout: int | IO[bytes] = subprocess.DEVNULL,
    stderr: int | IO[bytes] = subprocess.DEVNULL,
) -> subprocess.Popen[bytes]:
    """Launch a guardian outside the compiler group. Only it may kill that group."""
    # Defer cancellation until there is a process we can wait for.
    before = signal.pthread_sigmask(signal.SIG_BLOCK, _STOP)
    proc = None
    try:
        try:
            proc = subprocess.Popen(
                [sys.executable, "-ISB", __file__, str(os.getpid()), *command],
                cwd=cwd,
                env=env,
                stdin=stdin,
                stdout=stdout,
                stderr=stderr,
                start_new_session=True,
            )
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, before)
    except BaseException:
        if proc is not None:
            stop(proc)
        raise
    return proc


def stop(proc: subprocess.Popen[bytes]) -> None:
    """Ask the guardian to stop all work, including children of Make or Cargo."""
    proc.terminate()
    proc.wait()


def output(command: list[str]) -> bytes:
    """Guard short tool probes too. A wrapper can start children or hang."""
    proc = start(command, stdout=subprocess.PIPE)
    try:
        data, _ = proc.communicate()
        if proc.returncode:
            raise subprocess.CalledProcessError(proc.returncode, command)
        return data
    finally:
        stop(proc)


def _guard(parent: int, command: list[str]) -> int:
    # No site startup, rule imports or interpreter threads here. On Linux
    # collect orphaned grandchildren ourselves, even inside a container
    # without a reaping init. On macOS launchd collects adopted processes.
    if sys.platform == "linux":
        import ctypes

        libc = ctypes.CDLL(None, use_errno=True)
        # PR_SET_CHILD_SUBREAPER and PR_SET_PDEATHSIG.
        if libc.prctl(36, 1, 0, 0, 0) or libc.prctl(1, signal.SIGTERM, 0, 0, 0):
            raise OSError(ctypes.get_errno(), "cannot supervise the compiler")

    stopping = False

    def receive(number: int, frame: FrameType | None) -> None:
        nonlocal stopping
        if number in _STOP:
            stopping = True

    # Wake on completion or cancellation even if it comes between checking
    # the child and blocking. getppid covers both the prctl startup race
    # and parent death on systems without a parent-death signal.
    read, write = os.pipe()
    os.set_blocking(write, False)
    signal.set_wakeup_fd(write)
    for sig in _STOP | {signal.SIGCHLD}:
        signal.signal(sig, receive)
    signal.pthread_sigmask(signal.SIG_UNBLOCK, _STOP)
    if stopping or os.getppid() != parent:
        return 1
    proc = subprocess.Popen(command, start_new_session=True)
    try:
        while not stopping and os.getppid() == parent:
            # A warm interpreter may outlive many declaration subprocesses.
            while (exit := os.waitpid(-1, os.WNOHANG))[0]:
                if exit[0] == proc.pid:
                    proc.returncode = os.waitstatus_to_exitcode(exit[1])
                    return proc.returncode
            if select.select([read], [], [], 0.2)[0]:
                os.read(read, 4096)
        return 1
    finally:
        # The leader can already be dead while a compiler is still working.
        with suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()
        if sys.platform == "linux":
            _collect()


def _collect() -> None:
    """Drain each generation of children adopted by the Linux subreaper."""
    parent = str(os.getpid())
    with suppress(ChildProcessError):
        while True:
            if os.waitpid(-1, os.WNOHANG)[0]:
                continue
            # A tool can create a new session, escaping killpg. Wait only
            # for our own direct children, which cannot have their PIDs
            # reused until we reap them. /proc/.../children is optional.
            for entry in Path("/proc").glob("[0-9]*/stat"):
                with suppress(OSError, IndexError):
                    fields = entry.read_bytes().rsplit(b")", 1)[1].split()
                    if fields[1] == parent.encode():
                        os.kill(int(entry.parent.name), signal.SIGKILL)
            time.sleep(0.01)


if __name__ == "__main__":
    sys.exit(_guard(int(sys.argv[1]), sys.argv[2:]))
