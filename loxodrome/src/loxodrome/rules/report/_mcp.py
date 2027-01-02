"""One isolated Streamable HTTP session. Only the tool answer goes back to the caller."""

from __future__ import annotations

import asyncio
import json
import ssl
import sys
from typing import Any

import certifi
import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.types import PaginatedRequestParams, TextContent

from .louvre import _Failure


async def _publish(endpoint: str, arguments: dict[str, str], token: str) -> int:
    failure = _Failure.SESSION

    async def check(response: httpx2.Response) -> None:
        nonlocal failure
        # The SDK can follow redirects itself, even with follow_redirects off.
        if response.is_redirect:
            failure = _Failure.REDIRECT
            response.raise_for_status()
        if response.status_code in (401, 403):
            failure = _Failure.ACCESS
        # MCP 2 otherwise drops HTTP errors on notifications/initialized.
        if response.request.method == "POST" and response.is_error and response.status_code != 404:
            response.raise_for_status()

    try:
        async with (
            httpx2.AsyncClient(
                headers={"Authorization": f"Bearer {token}"},
                follow_redirects=False,
                event_hooks={"response": [check]},
                trust_env=False,
                verify=ssl.create_default_context(cafile=certifi.where()),
            ) as client,
            streamable_http_client(endpoint, http_client=client) as (reader, writer),
            ClientSession(reader, writer) as session,
        ):
            await session.initialize()
            schema = await _schema(session)
            if schema is None:
                return _Failure.SCHEMA
            # Never risk creating a new artifact on a server without versioning.
            if "artifact_id" in arguments and "artifact_id" not in schema:
                return _Failure.SCHEMA
            if _accepts_origin(schema.get("origin")):
                arguments["origin"] = "loxodrome"
            result = await session.call_tool("artifact_publish", arguments)
            if result.is_error:
                return _Failure.REFUSED
            if result.structured_content is not None:
                print(json.dumps(result.structured_content))
            elif len(result.content) == 1 and isinstance(result.content[0], TextContent):
                print(json.dumps(json.loads(result.content[0].text)))
            else:
                return _Failure.SESSION
            return 0
    except Exception:
        return failure


def _accepts_origin(schema: Any) -> bool:
    # Optional. Leave structured or constrained provenance to the server.
    if not isinstance(schema, dict):
        return False
    if "anyOf" in schema:
        return any(_accepts_origin(option) for option in schema["anyOf"])
    return (
        schema.get("type") == "string"
        and schema.keys() <= {"type", "title", "description", "default", "enum"}
        and "loxodrome" in schema.get("enum", ["loxodrome"])
    )


async def _schema(session: ClientSession) -> dict[str, Any] | None:
    params = None
    while True:
        page = await session.list_tools(params=params)
        for tool in page.tools:
            if tool.name == "artifact_publish":
                properties = tool.input_schema.get("properties")
                if isinstance(properties, dict) and {"title", "content", "content_type"} <= properties.keys():
                    return properties
                return None
        if not page.next_cursor:
            return None
        params = PaginatedRequestParams(cursor=page.next_cursor)


if __name__ == "__main__":
    sys.exit(asyncio.run(_publish(*json.load(sys.stdin))))
