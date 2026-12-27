"""Run a reference inside the fuzz worker's process group."""

from __future__ import annotations

import json
import os
import select
import shlex
import subprocess
import sys
from time import monotonic
from uuid import uuid4

from loxodrome.rules.errors import SchemaError
from loxodrome.rules.fuzz import compare
from loxodrome.rules.fuzz.maps import Record


class Reference:
    """One command for the search and its reductions. Only one map can be outstanding."""

    def __init__(self, args: list[str], stream: bool, seconds: float | None) -> None:
        self.args = args
        self.name = ("stream:" if stream else "cmd:") + shlex.join(args)
        self.stream = stream
        self.seconds = seconds if seconds is not None or stream else 3.0
        self.process: subprocess.Popen[bytes] | None = None
        self.restarted = False

    def ask(self, data: Record, deadline: float, unit: str) -> Record:
        """Include starting, writing and any retry in this call's allowance."""
        end = self._end(deadline)
        try:
            if self.stream:
                reply = self._exchange(data, end)
            else:
                result = subprocess.run(
                    self.args,
                    input=json.dumps(data, sort_keys=True) + "\n",
                    text=True,
                    capture_output=True,
                    timeout=_remaining(end),
                    check=True,
                )
                reply = json.loads(result.stdout)
            return compare.findings(reply, unit)
        except (subprocess.TimeoutExpired, TimeoutError):
            self.close()
            raise SchemaError(f"{self.name} timed out") from None
        except subprocess.CalledProcessError as error:
            raise SchemaError(f"{self.name} exited {error.returncode} {error.stderr.strip()}") from None
        except (ValueError, RecursionError) as error:
            self.close()
            raise SchemaError(f"{self.name} did not return valid JSON ({error})") from None
        except (SchemaError, OSError) as error:
            self.close()
            raise SchemaError(f"{self.name} {error}") from None

    def finish(self, deadline: float) -> None:
        """Require a clean exit and catch even a delayed extra line after the last map."""
        process = self.process
        if process is None:
            return
        end = self._end(deadline)
        assert process.stdin and process.stdout
        try:
            process.stdin.close()
            if _read(process.stdout.fileno(), end):
                raise SchemaError(f"{self.name} unexpected output after the last reply")
            status = process.wait(timeout=_remaining(end))
            if status:
                raise SchemaError(f"{self.name} exited {status}")
        except (subprocess.TimeoutExpired, TimeoutError):
            raise SchemaError(f"{self.name} timed out waiting for exit") from None
        except OSError as error:
            raise SchemaError(f"{self.name} {error}") from None

    def close(self) -> None:
        """Discard both pipes before a restart, including any partial answer."""
        if self.process:
            with self.process as process:
                process.kill()
            self.process = None

    def _end(self, deadline: float) -> float:
        return min(deadline, monotonic() + self.seconds) if self.seconds else deadline

    def _exchange(self, data: Record, end: float) -> Record:
        while True:
            _remaining(end)
            if self.process is None:
                self.process = subprocess.Popen(self.args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
            process = self.process
            assert process.stdin and process.stdout
            # A case number repeats during reduction. Even a late duplicate
            # on the next read must never be used for a different drawing.
            token = uuid4().hex
            request = json.dumps({"id": token, "map": data}, sort_keys=True) + "\n"
            try:
                _write(process.stdin.fileno(), request.encode(), end)
                line = _line(process.stdout.fileno(), end)
            except (BrokenPipeError, EOFError):
                status = process.poll()
                reason = "closed the pipe" if status is None else f"exited {status}"
                self.close()
                if self.restarted:
                    raise SchemaError(f"{reason} without a reply after one restart") from None
                print(f"{self.name} {reason} without a reply, restarting once", file=sys.stderr, flush=True)
                self.restarted = True
                continue
            reply = json.loads(line.decode())
            if not isinstance(reply, dict) or reply.get("id") != token:
                raise SchemaError("missing or wrong reply id, echo the id of the current map")
            return reply


def _remaining(end: float) -> float:
    seconds = end - monotonic()
    if seconds <= 0:
        raise TimeoutError
    return seconds


def _write(fd: int, request: bytes, end: float) -> None:
    # Readiness promises space for only part of a large map.
    os.set_blocking(fd, False)
    pending = memoryview(request)
    while pending:
        if not select.select([], [fd], [], _remaining(end))[1]:
            raise TimeoutError
        pending = pending[os.write(fd, pending) :]


def _read(fd: int, end: float) -> bytes:
    if not select.select([fd], [], [], _remaining(end))[0]:
        raise TimeoutError
    return os.read(fd, 65536)


def _line(fd: int, end: float) -> bytes:
    # Avoid a buffered readline: a partial line can block past the deadline.
    line = bytearray()
    while chunk := _read(fd, end):
        text, newline, extra = chunk.partition(b"\n")
        line.extend(text)
        if extra:
            raise SchemaError("expected one reply line per map, got extra output")
        if newline:
            return bytes(line)
    if line:
        raise SchemaError("incomplete reply, expected one JSON line ending in a newline")
    raise EOFError
