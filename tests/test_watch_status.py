"""Terminal feedback for a slow build and a repair with an unchanged verdict."""

import os
import select
import signal
import subprocess
import time
from pathlib import Path
from typing import IO

from tests.test_watch import LOX, MAP, RULE, park


def _through(stream: IO[bytes], text: bytes) -> bytes:
    output = b""
    deadline = time.monotonic() + 20
    while text not in output:
        assert b"No change." not in output
        assert select.select([stream], [], [], max(0, deadline - time.monotonic()))[0], output
        chunk = os.read(stream.fileno(), 65536)
        assert chunk, output
        output += chunk
    return output


def test_repair_after_syntax_error(tmp_path: Path) -> None:
    park(tmp_path)
    command: list[str | Path] = [LOX, "watch", RULE, "--map", MAP]
    with subprocess.Popen(command, cwd=tmp_path, stdout=subprocess.PIPE) as proc:
        assert proc.stdout
        try:
            _through(proc.stdout, b"post.clear/P")
            (tmp_path / RULE).write_text("def broken(")
            _through(proc.stdout, b"build failed")
            (tmp_path / RULE).write_text(RULE.read_text())
            assert RULE.name.encode() in _through(proc.stdout, b"running again")
            (tmp_path / MAP).write_bytes(MAP.read_bytes() + b" ")
            _through(proc.stdout, b"No change.")
        finally:
            proc.send_signal(signal.SIGINT)
            assert proc.wait(timeout=10) == 130


def test_build_reports_elapsed_time(tmp_path: Path) -> None:
    source = RULE.with_suffix(".rs")
    park(tmp_path, source)
    (tmp_path / "Makefile").write_text("foreign-plain:\n\t@sleep 60\n")
    command: list[str | Path] = [LOX, "watch", source, "--map", MAP]
    with subprocess.Popen(command, cwd=tmp_path, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        assert proc.stderr
        try:
            line = _through(proc.stderr, b"s elapsed.")
            assert f"Building {source}".encode() in line
            assert b"0 s elapsed." not in line
        finally:
            proc.send_signal(signal.SIGINT)
            assert proc.wait(timeout=10) == 130


def test_terminal_listener_finishes_before_exit(tmp_path: Path) -> None:
    """An interpreter exiting inside poll can abort an otherwise successful --once."""
    import threading
    from unittest.mock import patch

    from loxodrome.rules import watch

    entered, finished = threading.Event(), threading.Event()

    def polling(timeout: int) -> list[int]:
        entered.set()
        time.sleep(0.15)
        finished.set()
        return []

    with patch.object(select, "poll") as poll:
        poll.return_value.poll.side_effect = polling
        with watch._terminal(watch._Watch(tmp_path, RULE, MAP, None), True):
            assert entered.wait(3)
        assert finished.is_set()
