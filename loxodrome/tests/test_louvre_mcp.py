"""A loopback MCP server with invented parks and tokens. No Louvre installation."""

from __future__ import annotations

import asyncio
import json
import ssl
import sys
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, override
from unittest.mock import patch

import pytest
from test_louvre import park, playground
from test_report import command

from loxodrome.rules.command import main
from loxodrome.rules.keep import replay
from loxodrome.rules.report import louvre, page, read_snapshot
from loxodrome.rules.report.data import KEEP, Record, sample

pytestmark = pytest.mark.skipif(not louvre._has_client(), reason="install loxodrome[louvre]")
TOKEN = "invented-park-token"


def test_trusts_certifi() -> None:
    import certifi

    from loxodrome.rules.report import _mcp

    with patch("httpx2.AsyncClient", side_effect=RuntimeError) as client:
        asyncio.run(_mcp._publish("https://park.invalid/mcp", {}, TOKEN))
    context = client.call_args.kwargs["verify"]
    expected = ssl.create_default_context(cafile=certifi.where())
    assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
    assert context.get_ca_certs(binary_form=True) == expected.get_ca_certs(binary_form=True)


class Louvre:
    def __init__(self) -> None:
        self.address = ""
        self.mode = "new"
        self.initialized_status = 202
        self.calls: list[Record] = []
        self.paths: list[str] = []
        self.release = threading.Event()
        self.origin: Record = {"type": "string"}

    def answer(self, message: Record) -> Record:
        method = message["method"]
        if method == "initialize":
            return dict(
                protocolVersion=message["params"]["protocolVersion"],
                capabilities={"tools": {}},
                serverInfo=dict(name="park", version="1"),
            )
        if method == "tools/list":
            if self.mode == "text":
                cursor = message.get("params", {}).get("cursor")
                if cursor is None:
                    return {"tools": [], "nextCursor": "more"}
                assert cursor == "more"
            properties = {k: {"type": "string"} for k in ("title", "content", "content_type", "artifact_id")}
            properties["origin"] = self.origin
            if self.mode == "no versions":
                del properties["artifact_id"]
            return {"tools": [dict(name="artifact_publish", inputSchema=dict(type="object", properties=properties))]}
        assert method == "tools/call"
        assert message["params"]["name"] == "artifact_publish"
        args = message["params"]["arguments"]
        self.calls.append(args)
        if self.mode == "gone":
            return dict(isError=True, content=[dict(type="text", text=f"Unknown artifact for {TOKEN}")])
        reply: Record = dict(artifact_id="park-7", version=len(self.calls), url=self.address + "/a/park-7")
        if self.mode == "echo":
            reply["url"] += "?token=" + TOKEN
        if self.mode == "nonsense":
            return dict(content=[dict(type="text", text="not JSON " + TOKEN)])
        if self.mode == "text":
            return dict(content=[dict(type="text", text=json.dumps(reply))])
        return dict(structuredContent=reply, content=[])


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Iterator[Louvre]:
    park = Louvre()
    monkeypatch.setenv("LOUVRE_TOKEN", TOKEN)
    monkeypatch.delenv("LOUVRE_TOKEN_FILE", raising=False)

    class Handler(BaseHTTPRequestHandler):
        @override
        def log_message(self, format: str, *args: Any) -> None:
            pass

        def do_GET(self) -> None:
            self.send_error(405)

        def do_POST(self) -> None:
            park.paths.append(self.path)
            message = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if self.headers.get("Authorization") != f"Bearer {TOKEN}":
                self.send_error(401, "Wrong " + self.headers.get("Authorization", ""))
                return
            if park.mode == "redirect":
                self.send_response(307)
                self.send_header("Location", park.address.replace("127.0.0.1", "localhost") + "/away")
                self.end_headers()
                return
            if park.mode == "hang":
                park.release.wait(30)
                return
            if message["method"] == "notifications/initialized":
                self.send_response(park.initialized_status)
                self.end_headers()
                return
            result = park.answer(message)
            body = json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result})
            self.send_response(200)
            if park.mode == "text":
                self.send_header("Content-Type", "text/event-stream")
                body = "event: message\ndata: " + body + "\n\n"
            else:
                self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body.encode())

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as httpd:
        park.address = f"http://127.0.0.1:{httpd.server_port}"
        worker = threading.Thread(target=httpd.serve_forever, args=(0.02,))
        worker.start()
        try:
            yield park
        finally:
            park.release.set()
            httpd.shutdown()
            worker.join()


@pytest.fixture
def report(tmp_path: Path) -> Path:
    file = tmp_path / "inspection.html"
    file.write_bytes(page(park(3)))
    return file


@pytest.mark.parametrize("metadata", [b"Name: mcp\n", b"\xff"])
def test_leftover_metadata_does_not_block_publish(
    server: Louvre, report: Path, monkeypatch: pytest.MonkeyPatch, metadata: bytes
) -> None:
    leftover = report.parent / "mcp-1.30.0.dist-info"
    leftover.mkdir()
    (leftover / "METADATA").write_bytes(metadata)
    monkeypatch.syspath_prepend(report.parent)
    assert louvre.publish(report, address=server.address)
    assert len(server.calls) == 1


def test_publish_and_version(server: Louvre, report: Path) -> None:
    first = louvre.publish(report, address=server.address + "/")
    assert first == louvre.Published("park-7", 1, server.address + "/a/park-7")
    server.mode = "text"
    server.origin = {"type": "object"}
    second = louvre.publish(report, address=server.address, artifact_id=first.artifact_id)
    assert second == louvre.Published("park-7", 2, first.url)
    one, two = server.calls
    assert one["title"] == "Willow Park · Inspection"
    assert one["content_type"] == "text/html"
    assert one["origin"] == "loxodrome" and "origin" not in two
    assert "artifact_id" not in one and two["artifact_id"] == first.artifact_id
    assert one["content"] == two["content"]
    assert "window.print()" not in one["content"] and TOKEN not in one["content"]
    assert "window.print()" in report.read_text()
    assert set(server.paths) == {"/mcp"}


@pytest.mark.parametrize("mode", ["gone", "no versions", "echo", "nonsense", "redirect", "hang", "bad token"])
def test_no_disclosure_or_retry(
    server: Louvre, report: Path, mode: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server.mode = mode
    if mode == "hang":
        monkeypatch.setattr(louvre, "_TIMEOUT", 3)
    if mode == "bad token":
        monkeypatch.setenv("LOUVRE_TOKEN", TOKEN + "-expired")
    with pytest.raises(louvre.PublishError) as error:
        louvre.publish(report, address=server.address, artifact_id="park-7")
    out, err = capsys.readouterr()
    assert TOKEN not in out + err + str(error.value)
    assert "Willow Park" in err and server.address in err
    assert set(server.paths) == {"/mcp"}
    if mode in ("gone", "nonsense", "echo"):
        assert len(server.calls) == 1 and server.calls[0]["artifact_id"] == "park-7"
    else:
        assert not server.calls
    if mode == "bad token":
        assert "token" in str(error.value)
    if mode == "redirect":
        assert "redirect" in str(error.value)
    if mode == "hang":
        assert "timed out" in str(error.value)


def test_initialized_404_still_publishes(server: Louvre, report: Path) -> None:
    server.initialized_status = 404
    assert louvre.publish(report, address=server.address) == louvre.Published("park-7", 1, server.address + "/a/park-7")
    assert len(server.calls) == 1


@pytest.mark.parametrize(("status", "message"), [(401, "refused the token"), (500, "No confirmation")])
def test_initialized_error_stops_publish(server: Louvre, report: Path, status: int, message: str) -> None:
    server.initialized_status = status
    with pytest.raises(louvre.PublishError, match=message):
        louvre.publish(report, address=server.address)
    assert not server.calls


def test_publish_at_limit(server: Louvre, report: Path) -> None:
    data = read_snapshot(report)
    data["time"] = "é" * (louvre.LIMIT - len(page(data, embedded=True).decode()))
    report.write_bytes(page(data))
    louvre.publish(report, address=server.address)
    assert len(server.calls[0]["content"]) == louvre.LIMIT


def test_token_file_and_dry_run(server: Louvre, report: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    token = report.with_suffix(".token")
    token.write_text(TOKEN + "\n")
    token.chmod(0o644)
    monkeypatch.setenv("LOUVRE_TOKEN_FILE", str(token))
    monkeypatch.delenv("LOUVRE_TOKEN")
    assert louvre.publish(report, address=server.address, dry_run=True) is None
    with pytest.raises(louvre.PublishError, match="600"):
        louvre.publish(report, address=server.address)
    assert not server.paths
    token.chmod(0o600)
    assert louvre.publish(report, address=server.address)
    assert len(server.calls) == 1


def test_only_publish_on_request(server: Louvre, tmp_path: Path) -> None:
    args = playground(tmp_path)
    command(tmp_path, 4, *args)
    file = tmp_path / "west.html"
    local = file.read_bytes()
    args += ["--to", "louvre", "--address", server.address, "--title", "West park"]
    dry = command(tmp_path, 4, *args, "--dry-run")
    assert not server.paths and "West park" in dry.stderr and server.address in dry.stderr
    first = command(tmp_path, 4, *args)
    assert "park-7" in first.stdout and "version 1" in first.stdout
    assert f"{len(server.calls[0]['content'])} characters" in dry.stderr
    assert server.calls[0]["title"] == "West park"
    assert TOKEN not in first.stdout + first.stderr
    args += ["--artifact", "park-7"]
    version = command(tmp_path, 4, *args)
    assert "version 2" in version.stdout and server.calls[1]["artifact_id"] == "park-7"
    server.mode = "gone"
    file.unlink()
    failure = command(tmp_path, 5, *args)
    assert "west.html" in failure.stderr and "namespace" in failure.stderr
    assert TOKEN not in failure.stdout + failure.stderr
    assert len(server.calls) == 3 and server.calls[2]["artifact_id"] == "park-7"
    assert file.read_bytes() == local


def test_saved_run_refusal_and_stop_keep_their_status(server: Louvre, tmp_path: Path) -> None:
    args = playground(tmp_path)
    args += ["--to", "louvre", "--address", server.address]
    rows = tmp_path / "willow.json"
    clean = '{"crs":"OGC:CRS84","swing":[]}'
    rows.write_text(clean)
    saved = command(tmp_path, 0, "judge", "example/playground", "--map", rows.name, "--json")
    (tmp_path / "run.json").write_text(saved.stdout)
    command(tmp_path, 0, *args, "--report", "run.json")
    rows.write_text('{"crs":"wrong"}')
    args += ["--artifact", "park-7"]
    command(tmp_path, 2, *args, "--report", "run.json")
    assert len(server.calls) == 1
    command(tmp_path, 3, *args)
    rows.write_text(clean)
    (tmp_path / "example/playground/rules/broken.wasm").write_bytes(b"bad module")
    command(tmp_path, 1, *args)
    assert len(server.calls) == 3


def test_louvre_omissions_leave_the_kept_answer_intact(
    server: Louvre, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    playground(tmp_path)
    rows = tmp_path / "willow.json"
    park = json.loads(rows.read_bytes())
    park["swing"].extend(dict(park["swing"][0], id=f"new-{i}") for i in range(KEEP + 10))
    rows.write_text(json.dumps(park))
    kept = tmp_path / "visit.lox"
    result = command(
        tmp_path, 4, "judge", "example/playground", "--map", rows.name, "--record-passes", "--keep", kept.name
    )
    original = kept.read_bytes()
    full = json.loads(result.stdout)

    command(tmp_path, 4, "report", kept.name)
    file = tmp_path / "report.html"
    local = file.read_bytes()
    data = read_snapshot(file)
    assert len(full["passed"]) > len(data["run"]["passed"]) == KEEP
    assert not server.paths

    # Force a smaller published page without building a multi-megabyte fixture.
    size = len(page(sample(data, 10), embedded=True, pack=True).decode())
    monkeypatch.setattr(louvre, "LIMIT", size)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["lox", "report", kept.name, "--to", "louvre", "--address", server.address])
    assert main() == 4
    [sent] = server.calls
    shared = tmp_path / "shared.html"
    shared.write_text(sent["content"], encoding="utf-8")
    limited = read_snapshot(shared)["run"]
    assert limited["omitted"] > data["run"]["omitted"] > 0
    assert limited["counts"] == data["run"]["counts"]
    assert file.read_bytes() == local
    assert kept.read_bytes() == original
    assert replay(kept) == full
