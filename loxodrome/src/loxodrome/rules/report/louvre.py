"""Publish an inspection only on request. Reading and rendering need no MCP client."""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
import subprocess
import sys
from dataclasses import dataclass
from enum import IntEnum
from importlib.metadata import PackageNotFoundError, version
from ipaddress import ip_address
from pathlib import Path
from typing import TypeGuard
from urllib.parse import urljoin, urlsplit

from loxodrome.rules.errors import SchemaError

from . import read_snapshot
from .data import Record
from .limited import fit

LOCAL = "http://127.0.0.1:8437"
LIMIT = 2_000_000
_TIMEOUT = 20


class PublishError(Exception):
    """Louvre did not confirm publication. A version may already exist."""


@dataclass(frozen=True)
class Published:
    """Keep artifact_id with the map to add another version."""

    artifact_id: str
    version: int
    url: str


def publish(
    report: Path | str,
    *,
    address: str = LOCAL,
    title: str | None = None,
    artifact_id: str | None = None,
    allow_http: bool = False,
    dry_run: bool = False,
) -> Published | None:
    """Send a trusted inspection file to Louvre and return its receipt.

    Give the HTML report path and server address. Supply an existing
    `artifact_id` to add a version, or omit it to create a new artifact.
    The optional title replaces the default. Keep `allow_http` off for
    remote destinations. A dry run describes the page and returns None
    without contacting the server.

    A live request needs the Louvre extra and a token in LOUVRE_TOKEN
    or LOUVRE_TOKEN_FILE. PublishError means confirmation failed. Check
    for an existing version before retrying.
    """
    try:
        data = read_snapshot(Path(report))
    except (OSError, SchemaError, ValueError):
        raise PublishError("Give a readable HTML file written by lox report.") from None
    return _publish(data, address, title, artifact_id, allow_http=allow_http, dry_run=dry_run)


def arguments(parser: argparse.ArgumentParser) -> None:
    """Offer publication alongside the local report."""
    group = parser.add_argument_group("Publish a copy")
    group.add_argument("--to", choices=["louvre"], help="also publish the inspection (default: file only)")
    group.add_argument("--address", help=f"Louvre address (default: {LOCAL})")
    group.add_argument("--title", help="page title (default: map name and Inspection)")
    group.add_argument("--artifact", metavar="ID", help="add a version to this artifact (default: create one)")
    group.add_argument("--allow-http", action="store_true", help="allow plain HTTP beyond this machine")
    group.add_argument("--dry-run", action="store_true", help="show destination and size without contacting Louvre")
    parser.epilog = (parser.epilog or "") + " A failed publish gives 5 and keeps the file."


def check_options(args: argparse.Namespace) -> None:
    """Reject misplaced options before writing a file."""
    if not args.to and any(
        (args.address is not None, args.title is not None, args.artifact is not None, args.allow_http, args.dry_run)
    ):
        raise SchemaError("Use publishing options with --to louvre.")
    token_file = os.environ.get("LOUVRE_TOKEN_FILE")
    if args.to and token_file and args.out.exists() and Path(token_file).exists() and args.out.samefile(token_file):
        raise SchemaError("Choose a separate output file for the report and the Louvre token.")


def send(args: argparse.Namespace, data: Record, status: int) -> int:
    """Keep the judgement's exit code unless publication fails."""
    try:
        # Another inspection may already be writing to the same output path.
        result = _publish(
            data,
            address=LOCAL if args.address is None else args.address,
            title=args.title,
            artifact_id=args.artifact,
            allow_http=args.allow_http,
            dry_run=args.dry_run,
        )
    except PublishError as error:
        print(f"lox: {error} The inspection is in {args.out}.", file=sys.stderr)
        return 5
    if result:
        args.result["publication"] = vars(result)
        print(f"{result.url} (artifact {result.artifact_id}, version {result.version})")
    return status


def _publish(
    data: Record, address: str, title: str | None, artifact_id: str | None, *, allow_http: bool, dry_run: bool
) -> Published | None:
    endpoint = _endpoint(address, allow_http)
    try:
        content, kept = fit(data, LIMIT)
    except SchemaError as error:
        raise PublishError(str(error)) from None
    except (KeyError, TypeError, ValueError):
        raise PublishError("Could not prepare this inspection for Louvre.") from None
    if title is None:
        title = data["name"] + " · Inspection"
    if not title.strip() or not title.isprintable():
        raise PublishError("Give the inspection a title on one line.")
    arguments = {"title": title, "content": content, "content_type": "text/html"}
    target = "a new artifact"
    if artifact_id is not None:
        if not _identifier(artifact_id):
            raise PublishError("Give an artifact ID or omit it to start a new artifact.")
        arguments["artifact_id"] = artifact_id
        target = f"another version of {artifact_id}"
    run = kept["run"]
    omitted = run["omitted"] + run["tried"]["omitted"]
    action = "Would publish" if dry_run else "Publishing"
    print(
        f'{action} "{title}" to {endpoint} as {target} '
        f"({len(content)} characters of HTML, {omitted} results and {kept['omittedDrawings']} drawings omitted).",
        file=sys.stderr,
        flush=True,
    )
    if dry_run:
        return None
    try:
        release = re.match(r"(\d+)\.(\d+)\.(\d+)", version("mcp"))
    except PackageNotFoundError:
        release = None
    if not release or not (2, 4, 1) <= tuple(map(int, release.groups())) < (3,):
        raise PublishError("Install 'loxodrome[louvre]' to publish to Louvre.")
    token = _token()
    result = _send(endpoint, arguments, token)
    return _receipt(result, endpoint, artifact_id, token)


class _Failure(IntEnum):
    SESSION = 1
    ACCESS = 3
    REDIRECT = 4
    SCHEMA = 5
    REFUSED = 6


def _endpoint(address: str, allow_http: bool) -> str:
    try:
        parts = urlsplit(address)
        host = parts.hostname
        if (
            parts.scheme not in ("https", "http")
            or not host
            or parts.username is not None
            or parts.port == 0
            or re.search(r"[\\?#\s]", address)
            or not address.isprintable()
        ):
            raise ValueError
    except ValueError:
        raise PublishError("Give the Louvre HTTP or HTTPS address without credentials, query or fragment.") from None
    try:
        local = ip_address(host).is_loopback
    except ValueError:
        local = host == "localhost"
    if parts.scheme == "http" and not local and not allow_http:
        raise PublishError("Use HTTPS for a remote Louvre or explicitly allow plain HTTP with --allow-http.")
    return address.rstrip("/") + "/mcp"


def _token() -> str:
    token = os.environ.get("LOUVRE_TOKEN", "")
    path = os.environ.get("LOUVRE_TOKEN_FILE")
    if path:
        if token:
            raise PublishError("Set just one of LOUVRE_TOKEN and LOUVRE_TOKEN_FILE.")
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "r", encoding="ascii") as source:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                    raise PublishError("Use a token file you own with permissions 600 or 400.")
                token = source.read().strip()
        except (OSError, ValueError):
            raise PublishError("Could not read LOUVRE_TOKEN_FILE.") from None
    if not token:
        raise PublishError("Set LOUVRE_TOKEN or LOUVRE_TOKEN_FILE to publish.")
    if not token.isascii() or not token.isprintable() or " " in token:
        raise PublishError("Give one Louvre token without spaces.")
    return token


def _send(endpoint: str, arguments: dict[str, str], token: str) -> Record:
    # The SDK can log malformed replies, including a reflected Authorization
    # header. Isolate its diagnostics and put a deadline on the whole session.
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "loxodrome.rules.report._mcp"],
            input=json.dumps([endpoint, arguments, token]).encode(),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        raise PublishError("Louvre timed out. Check for a new version before trying again.") from None
    except OSError:
        raise PublishError("Could not start the MCP client.") from None
    if proc.returncode == _Failure.ACCESS:
        raise PublishError("Louvre refused the token or access to this artifact.")
    if proc.returncode == _Failure.REDIRECT:
        raise PublishError("Louvre redirected the request. Give its direct address.")
    if proc.returncode == _Failure.SCHEMA:
        raise PublishError("This server does not offer a compatible artifact_publish tool.")
    if proc.returncode == _Failure.REFUSED:
        raise PublishError("Louvre declined the report. Check the artifact ID and the token's namespace.")
    if not proc.returncode:
        try:
            reply = json.loads(proc.stdout)
            if isinstance(reply, dict):
                return reply
        except ValueError:
            pass
    raise PublishError("No confirmation from Louvre. Check the address and look for a new version before retrying.")


def _identifier(value: object) -> TypeGuard[str]:
    return isinstance(value, str) and bool(re.fullmatch(r"[A-Za-z0-9._~-]+", value))


def _receipt(reply: Record, endpoint: str, expected: str | None, token: str) -> Published:
    artifact, version, url = (reply.get(k) for k in ("artifact_id", "version", "url"))
    try:
        if (
            _identifier(artifact)
            and (expected is None or artifact == expected)
            and type(version) is int
            and version > 0
            and isinstance(url, str)
            and url.isprintable()
            and not re.search(r"[\\\s]", url)
            and (url.startswith("/") or url.startswith(("http://", "https://")))
            and token not in artifact
            and token not in url
        ):
            absolute = urljoin(endpoint, url)
            parts = urlsplit(absolute)
            if parts.hostname and parts.username is None and parts.port != 0:
                return Published(artifact, version, absolute)
    except ValueError:
        pass
    raise PublishError("Louvre gave an unexpected reply. Check for a new version before trying again.")
