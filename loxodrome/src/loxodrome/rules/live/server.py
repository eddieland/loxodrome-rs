"""A read-only loopback view. Only the watch thread touches the selected map."""

from __future__ import annotations

import json
import re
import secrets
import sys
import threading
import webbrowser
from collections import OrderedDict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

Record = dict[str, Any]


class Board:
    """One version of the list and a bounded cache of its requested decisions."""

    def __init__(self, file: str, rows: str) -> None:
        self.changed = threading.Condition()
        self.stopped = False
        self.pending: dict[int, None] = {}
        self.cache: OrderedDict[int, bytes] = OrderedDict()
        self.version = 0
        self.answer: Record = {"file": file, "map": rows, "changes": []}
        self.publish("checking")

    def publish(
        self, state: str, answer: Record | None = None, error: str = "", settled: Callable[[], bool] | None = None
    ) -> bool:
        """Invalidate requests and publish a coherent state, including the last good list."""
        with self.changed:
            version = self.version + 1
            snapshot = self.answer if answer is None else dict(self.answer, **answer, edition=version)
            data = _json(dict(snapshot, version=version, state=state, error=error))
            # A big list may have crossed another save while being encoded.
            if settled and not settled():
                return False
            self.version = version
            self.pending.clear()
            if answer is not None:
                self.cache.clear()
            self.ready = state == "ready"
            self.answer = snapshot
            self.event = b"data: " + data + b"\n\n"
            self.changed.notify_all()
            return True

    def requested(self, timeout: float) -> int | None:
        """Wake the watch thread for a decision or its next file poll."""
        with self.changed:
            self.changed.wait_for(lambda: bool(self.pending), timeout)
            # Arrow repeats can overtake a slow replay. Serve the user's
            # latest choice first, even on a return to a pending key.
            return next(reversed(self.pending), None)

    def provide(self, index: int, data: Record) -> None:
        """Finish on the watch thread before polling for another save."""
        with self.changed:
            self.cache[index] = _json(data)
            if len(self.cache) > 12:
                self.cache.popitem(last=False)
            self.pending.pop(index, None)
            self.changed.notify_all()

    def get(self, version: int, index: int) -> bytes | None:
        """A superseded or disconnected request never receives another edition's evidence."""
        with self.changed:
            if version != self.version or index >= len(self.answer["changes"]):
                return None
            if not self.ready:
                return self.cache.get(index)
            if index not in self.cache:
                self.pending.pop(index, None)
                self.pending[index] = None
                self.changed.notify_all()
                self.changed.wait_for(lambda: self.stopped or self.version != version or index in self.cache, 60)
            return self.cache.get(index) if version == self.version else None


def _json(data: Record) -> bytes:
    return json.dumps(data, allow_nan=False, separators=(",", ":")).encode()


@contextmanager
def serve(board: Board) -> Iterator[str]:
    """Serve only built-in assets, state events and numbered results until watch exits."""
    directory = Path(__file__).parent
    assets = {
        name: (typ, (directory / (name or "index.html")).read_bytes())
        for name, typ in (("", "text/html"), ("live.js", "text/javascript"), ("live.css", "text/css"))
    }
    prefix = "/" + secrets.token_urlsafe(32) + "/"

    class Handler(BaseHTTPRequestHandler):
        timeout = 5

        def log_message(self, format: str, *args: Any) -> None:
            # Request paths carry the session secret.
            pass

        def do_GET(self) -> None:
            """Never decode a path, follow a file name or accept a command."""
            try:
                if (
                    self.headers.get_all("Host") != [authority]
                    or self.headers.get("Origin", origin) != origin
                    or not self.path.startswith(prefix)
                ):
                    self.send_error(404)
                    return
                name = self.path[len(prefix) :]
                if name == "events":
                    self._headers("text/event-stream")
                    self._stream()
                    return
                if name in assets:
                    typ, body = assets[name]
                elif match := re.fullmatch(r"detail/([0-9]{1,12})/([0-9]{1,9})", name):
                    reply = board.get(int(match[1]), int(match[2]))
                    if reply is None:
                        self.send_error(410)
                        return
                    typ, body = "application/json", reply
                else:
                    self.send_error(404)
                    return
                self._headers(typ)
                self.wfile.write(body)
            except OSError:
                pass  # The tab closed, or the user chose another verdict.

        def _headers(self, typ: str) -> None:
            self.send_response(200)
            self.send_header("Content-Type", f"{typ}; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                "base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
            )
            self.end_headers()

        def _stream(self) -> None:
            sent = 0
            while True:
                with board.changed:
                    board.changed.wait_for(lambda: board.stopped or board.version != sent, 1)
                    if board.stopped:
                        return
                    event = board.event if sent != board.version else b"event: tick\ndata: 1\n\n"
                    sent = board.version
                self.wfile.write(event)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        authority = f"127.0.0.1:{server.server_port}"
        origin = f"http://{authority}"
        thread = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        try:
            yield origin + prefix
        finally:
            with board.changed:
                board.stopped = True
                board.changed.notify_all()
            server.shutdown()
            thread.join()


def launch(url: str) -> None:
    """Also print the address for editors on machines without a default browser."""
    print(url, file=sys.stderr, flush=True)
    threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
