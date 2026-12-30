"""Watch must stop the whole build, even if the parent never runs its cleanup."""

import ctypes
import os
import select
import signal
import subprocess
import sys
import tempfile
import time
from contextlib import suppress
from pathlib import Path

import pytest
from loxodrome.rules import watch_process

from tests.test_watch import LOX, MAP, RULE, park

pytestmark = pytest.mark.skipif(sys.platform not in ("linux", "darwin"), reason="Unix process supervision")

# The marker lives outside the watched tree. Removing it releases the
# fixture if a regression leaves the slow build running.
_SLOW = """
import os
import time
from pathlib import Path

started = Path(os.environ["STARTED"])
started.write_text(str(os.getpid()))
while started.exists():
    time.sleep(0.02)
"""


def _drain() -> list[int]:
    """Collect any orphans adopted by this test alone, counting even zombies."""
    adopted: list[int] = []
    deadline = time.monotonic() + 5
    while True:
        try:
            pid, _ = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            return adopted
        if pid:
            adopted.append(pid)
        else:
            assert time.monotonic() < deadline, "still running after the watch exited"
            time.sleep(0.02)


def _run(folder: Path, build: str, stop: str) -> None:
    if sys.platform == "linux":
        # PR_SET_CHILD_SUBREAPER. Do this only in the isolated test process.
        assert ctypes.CDLL(None).prctl(36, 1, 0, 0, 0) == 0
    root = folder / "park"
    scratch = folder / "scratch"
    scratch.mkdir()
    started = folder / "started"
    source = RULE.with_suffix(".rs") if build == "cargo" else RULE
    park(root, source)
    env = dict(os.environ, TMPDIR=str(scratch), STARTED=str(started))
    if build in ("cargo", "detached"):
        (root / "slow.py").write_text(_SLOW)
    if build == "cargo":
        # Exercise the full Make path. The stand-in Cargo starts another
        # process and waits, just as it would for a busy compiler.
        (root / "Makefile").write_text("foreign-plain:\n\t@cargo build\n")
        cargo = root / "cargo"
        cargo.write_text('#!/bin/sh\n"$PYTHON" slow.py &\nwait\n')
        cargo.chmod(0o755)
        env.update(PATH=str(root) + os.pathsep + env["PATH"], PYTHON=sys.executable)
    elif build == "detached":
        (root / source).write_text(
            'import subprocess, sys\nsubprocess.run([sys.executable, "slow.py"], start_new_session=True)\n'
        )
    elif build == "python":
        (root / source).write_text(_SLOW)

    command: list[str | Path] = [LOX, "watch", source, "--map", MAP, "--json"]
    # No controlling terminal. Closing the PTY master must stop work even
    # when no shell sends SIGHUP to the watcher.
    reader, writer = os.openpty() if stop == "pty" else os.pipe()
    with (
        os.fdopen(reader, "rb") as output,
        os.fdopen(writer, "wb") as stream,
        subprocess.Popen(command, cwd=root, env=env, stdout=stream, start_new_session=True) as proc,
    ):
        try:
            stream.close()
            if build == "idle":
                assert select.select([output], [], [], 30)[0] and b'"judge"' in output.readline()
            else:
                deadline = time.monotonic() + 30
                while not (started.exists() and started.stat().st_size):
                    assert proc.poll() is None and time.monotonic() < deadline, "build did not start"
                    time.sleep(0.02)
            if stop in ("pipe", "pty"):
                output.close()
            else:
                proc.send_signal(signal.Signals[stop])
            proc.wait(timeout=5)
            adopted = _drain()
            # SIGKILL prevents the parent from waiting for its guardian.
            assert len(adopted) <= int(stop == "SIGKILL"), f"orphaned children {adopted}"
            if build != "idle":
                worker = int(started.read_text())
                assert worker not in adopted
                deadline = time.monotonic() + 5
                with suppress(ProcessLookupError):
                    while True:
                        os.kill(worker, 0)
                        assert time.monotonic() < deadline, f"worker {worker} outlived watch"
                        time.sleep(0.02)
        finally:
            started.unlink(missing_ok=True)
            proc.kill()
            proc.wait()
            _drain()

    if stop == "SIGQUIT":
        assert not list(scratch.glob("lox_watch_*"))
    if stop == "SIGKILL":
        # The next invocation must collect this watch's whole tree without
        # removing the files of a second invocation or following any links.
        [left] = scratch.glob("lox_watch_*")
        outside = folder / "flowers"
        outside.mkdir()
        (left / "plants").symlink_to(outside)
        other = folder / "another"
        park(other)
        subprocess.run(
            [LOX, "watch", RULE, "--map", MAP, "--once", "--json"],
            cwd=other,
            env=env,
            stdout=subprocess.DEVNULL,
            check=True,
            timeout=30,
        )
        assert not left.exists() and outside.is_dir()


def test_workspace_cleanup_preserves_live_and_unknown_trees(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    unknown = tmp_path / "lox_watch_unknown"
    unknown.mkdir(mode=0o700)
    alias = tmp_path / "lox_watch_link"
    alias.symlink_to(unknown)
    forged = tmp_path / "lox_watch_marker"
    forged.mkdir(mode=0o700)
    outside = tmp_path / "other"
    outside.write_text(forged.name)
    (forged / ".lox-watch").symlink_to(outside)
    with watch_process.workspace() as live, watch_process.workspace():
        assert all(path.is_dir() for path in (live, unknown, alias, forged))
        assert outside.read_text() == forged.name
    assert not live.exists()


@pytest.mark.parametrize("build", ["python", "cargo"])
@pytest.mark.parametrize("stop", ["SIGINT", "SIGTERM", "SIGKILL", "SIGQUIT", "SIGHUP", "pipe", "pty"])
def test_stop_during_build(tmp_path: Path, build: str, stop: str) -> None:
    subprocess.run([sys.executable, "-m", "tests.test_watch_exit", tmp_path, build, stop], check=True, timeout=60)


@pytest.mark.skipif(sys.platform != "linux", reason="Linux adopts even detached compiler descendants")
def test_adopted_child_in_another_session(tmp_path: Path) -> None:
    subprocess.run(
        [sys.executable, "-m", "tests.test_watch_exit", tmp_path, "detached", "SIGTERM"], check=True, timeout=60
    )


def test_close_between_saves(tmp_path: Path) -> None:
    subprocess.run([sys.executable, "-m", "tests.test_watch_exit", tmp_path, "idle", "pipe"], check=True, timeout=60)


if __name__ == "__main__":
    _run(Path(sys.argv[1]), sys.argv[2], sys.argv[3])
