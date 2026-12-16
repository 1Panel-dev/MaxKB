"""Forward MCP messages without converting tools, results or notifications."""

from contextlib import asynccontextmanager
import json
import logging
import os
import socket
import ssl
import sys

import anyio
import httpx
from mcp.client.sse import sse_client
from mcp.client.streamable_http import streamable_http_client
from mcp.server.stdio import stdio_server
from mcp.shared._httpx_utils import create_mcp_http_client
from mcp.types import CONNECTION_CLOSED, ErrorData, JSONRPCError, JSONRPCNotification, JSONRPCRequest, JSONRPCResponse


class _InitializedHTTPError(Exception):
    """Keep only the status code of a failed initialization notification."""


def sandbox_failure_message(error):
    # SDK exception groups and chained HTTP errors can embed credentials. Only
    # report numeric HTTP statuses or fixed descriptions, never exception text.
    errors, pending, seen = [], [error], set()
    while pending:
        current = pending.pop()
        if id(current) in seen:
            continue
        seen.add(id(current))
        errors.append(current)
        if isinstance(current, BaseExceptionGroup):
            pending.extend(current.exceptions)
        if current.__cause__ is not None:
            pending.append(current.__cause__)
    for current in errors:
        if isinstance(current, httpx.HTTPStatusError):
            return f"MCP endpoint returned HTTP {current.response.status_code}; check endpoint and credentials"
        if isinstance(current, _InitializedHTTPError):
            return f"MCP initialized notification returned HTTP {current.args[0]}"
    for exception_type, message in (
        (ssl.SSLCertVerificationError, "MCP TLS certificate verification failed"),
        (socket.gaierror, "MCP hostname resolution failed; check container DNS"),
        (PermissionError, "MCP access denied; check sandbox file and network policy"),
        ((httpx.TimeoutException, TimeoutError), "MCP connection timed out"),
        (httpx.TooManyRedirects, "MCP endpoint returned too many redirects"),
        (httpx.ConnectError, "MCP connection failed; check container connectivity and sandbox network policy"),
    ):
        if any(isinstance(current, exception_type) for current in errors):
            return message
    return "MCP session failed; check endpoint, sandbox setup and network policy"


class PipeInput:
    """Cancellable pipe reads; a blocked readline thread would delay shutdown."""

    def __init__(self):
        self.fd = sys.stdin.fileno()
        os.set_blocking(self.fd, False)
        self.buffer = b""

    def __aiter__(self):
        return self

    async def __anext__(self):
        while b"\n" not in self.buffer:
            await anyio.wait_readable(self.fd)
            try:
                chunk = os.read(self.fd, 65536)
            except BlockingIOError:
                continue
            if not chunk:
                raise StopAsyncIteration
            self.buffer += chunk
            if len(self.buffer) > 32 * 1024 * 1024:
                raise ValueError("MCP message exceeds sandbox limit")
        line, self.buffer = self.buffer.split(b"\n", 1)
        return line.decode("utf-8")


class PipeOutput:
    def __init__(self):
        self.fd = sys.stdout.fileno()
        os.set_blocking(self.fd, False)

    async def write(self, value):
        remaining = value.encode("utf-8")
        while remaining:
            await anyio.wait_writable(self.fd)
            try:
                written = os.write(self.fd, remaining)
            except BlockingIOError:
                continue
            remaining = remaining[written:]

    async def flush(self):
        pass


def extract_bootstrap(message):
    request = message.message.root
    if not isinstance(request, JSONRPCRequest) or request.method != "initialize":
        raise ValueError("MCP sandbox requires initialize first")
    params = dict(request.params or {})
    client_info = dict(params.get("clientInfo") or {})
    bootstrap = client_info.pop("maxkbSandbox", None)
    if not isinstance(bootstrap, dict):
        raise ValueError("Missing MCP sandbox bootstrap")
    params["clientInfo"] = client_info
    request.params = params
    return bootstrap


@asynccontextmanager
async def remote_transport(bootstrap):
    config = bootstrap["connection"]
    if config.get("transport") not in ("sse", "streamable_http"):
        raise ValueError("Unsupported external MCP transport")
    timeout = config.get("timeout", 5 if config["transport"] == "sse" else 30)
    read_timeout = config.get("sse_read_timeout", 300)
    if config["transport"] == "sse":
        async with sse_client(
            config["url"],
            headers=config.get("headers"),
            timeout=timeout,
            sse_read_timeout=read_timeout,
        ) as streams:
            yield streams
    else:
        async with create_mcp_http_client(
            headers=config.get("headers"),
            timeout=httpx.Timeout(timeout, read=read_timeout),
        ) as client:
            # The SDK can swallow an initialized notification's HTTP failure and
            # close both streams. Retain only that failure for this transport.
            failed_status = None

            async def observe_response(response):
                nonlocal failed_status
                if response.request.method != "POST":
                    return
                failed_status = None
                if response.is_server_error:
                    try:
                        rpc = json.loads(response.request.content)
                    except (httpx.RequestNotRead, ValueError):
                        return
                    if isinstance(rpc, dict) and rpc.get("method") == "notifications/initialized" and "id" not in rpc:
                        failed_status = response.status_code

            client.event_hooks["response"].append(observe_response)
            try:
                async with streamable_http_client(
                    config["url"],
                    http_client=client,
                    terminate_on_close=config.get("terminate_on_close", True),
                ) as (read, write, _):
                    yield read, write
            except* (anyio.EndOfStream, anyio.ClosedResourceError, anyio.BrokenResourceError):
                if failed_status is not None:
                    raise _InitializedHTTPError(failed_status) from None
                raise


class _PendingRequests:
    def __init__(self):
        self.ids = {}
        self.integer_ids_only = True

    def track(self, rpc):
        if isinstance(rpc, JSONRPCRequest):
            self.ids[rpc.id] = None
            if isinstance(rpc.id, str):
                self.integer_ids_only = False
        elif isinstance(rpc, JSONRPCNotification) and rpc.method == "notifications/cancelled":
            request_id = (rpc.params or {}).get("requestId")
            if type(request_id) in (int, str):
                self.ids.pop(request_id, None)

    def match(self, response_id):
        # Some servers echo integer IDs as strings. Never alias 1 and "1" for a mixed-ID client.
        if self.integer_ids_only and isinstance(response_id, str):
            try:
                response_id = int(response_id)
            except ValueError:
                return None
        return response_id if response_id in self.ids else None


async def forward_responses(remote_read, local_write, pending):
    async for message in remote_read:
        if isinstance(message, Exception):
            raise message
        response = message.message.root
        if isinstance(response, (JSONRPCResponse, JSONRPCError)):
            request_id = pending.match(response.id)
            if request_id is None:
                continue  # Late response after cancellation or completion.
            await local_write.send(message)
            pending.ids.pop(request_id, None)
        else:
            await local_write.send(message)
    # A remote EOF must also stop the SDK reader waiting for the next stdin line.
    raise anyio.EndOfStream


async def proxy():
    output = PipeOutput()
    pending = _PendingRequests()
    try:
        # Close the send stream before stdio_server waits for its stdout writer.
        async with stdio_server(stdin=PipeInput(), stdout=output) as (local_read, local_write), local_write:
            with anyio.fail_after(30):
                first = await local_read.receive()
                bootstrap = extract_bootstrap(first)
            pending.track(first.message.root)
            async with remote_transport(bootstrap) as (remote_read, remote_write):
                async with anyio.create_task_group() as tasks:
                    tasks.start_soon(forward_responses, remote_read, local_write, pending)
                    await remote_write.send(first)
                    async for message in local_read:
                        if isinstance(message, Exception):
                            raise message
                        pending.track(message.message.root)
                        await remote_write.send(message)
                    tasks.cancel_scope.cancel()
    except Exception as exc:
        # The stdio writer has stopped. Reply only to outstanding client requests,
        # without exposing HTTP headers, URLs or the original exception text.
        error = ErrorData(code=CONNECTION_CLOSED, message=sandbox_failure_message(exc))
        with anyio.move_on_after(1):
            for request_id in pending.ids:
                response = JSONRPCError(jsonrpc="2.0", id=request_id, error=error)
                await output.write(response.model_dump_json(exclude_none=True) + "\n")
        raise


def run():
    # Remote SDK exceptions may contain authorization headers or URL parameters.
    logging.disable(logging.CRITICAL)
    anyio.run(proxy)
