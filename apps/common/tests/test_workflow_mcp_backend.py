import asyncio
import json
from unittest.mock import AsyncMock, patch

import anyio
import httpx
from django.test import SimpleTestCase
from mcp.shared.message import SessionMessage
from mcp.types import JSONRPCMessage

from application.mcp_tools import get_mcp_tools
from common.mcp import sandbox_proxy
from common.mcp.client import create_mcp_client


class WorkflowMcpBackendTests(SimpleTestCase):
    def test_sandbox_mode_routes_remote_config_through_worker(self):
        config = {"transport": "sse", "url": "https://example.com/mcp"}
        worker = {"transport": "stdio", "command": "worker", "args": []}
        module = "application.workflow.backend.sandbox_mcp"
        with (
            patch(module + ".CONFIG.get", return_value=1),
            patch(module + ".sandbox_connection", return_value=worker) as build,
        ):
            client = create_mcp_client({"library": config})
        self.assertEqual(client.connections["library"], worker)
        build.assert_called_once_with(config)

    async def test_tool_discovery_uses_the_configured_backend(self):
        backend = AsyncMock()
        backend.get_tools.return_value = ["result"]
        with patch("application.mcp_tools.create_mcp_client", return_value=backend) as factory:
            self.assertEqual(await get_mcp_tools({}), ["result"])
        factory.assert_called_once_with({})


class SandboxProxyTests(SimpleTestCase):
    async def run_proxy(self, dispatch, *, fail=False, followups=()):
        # Use the real SDK stdio reader and writer with in-memory pipes.
        sender, stdin = anyio.create_memory_object_stream(8)
        stdout = AsyncMock()
        replies = []

        async def write(line):
            replies.append(json.loads(line))
            if len(replies) == 1:
                for message in followups:
                    await sender.send(json.dumps({"jsonrpc": "2.0", **message}))
            if not fail:
                await sender.aclose()

        stdout.write.side_effect = write
        config = {"transport": "streamable_http", "url": "http://testserver/mcp?key=private"}
        params = {"clientInfo": {"maxkbSandbox": {"connection": config}}}
        await sender.send(json.dumps({"jsonrpc": "2.0", "method": "initialize", "id": 0, "params": params}))
        client = httpx.AsyncClient(transport=httpx.MockTransport(dispatch))
        with (
            patch.object(sandbox_proxy, "PipeInput", return_value=stdin),
            patch.object(sandbox_proxy, "PipeOutput", return_value=stdout),
            patch.object(sandbox_proxy, "create_mcp_http_client", return_value=client),
        ):
            async with sender, stdin, asyncio.timeout(2):
                if fail:
                    with self.assertRaises(ExceptionGroup):
                        await sandbox_proxy.proxy()
                else:
                    await sandbox_proxy.proxy()
        self.assertTrue(client.is_closed)
        return replies

    async def test_stdin_eof_releases_stdout_writer(self):
        async def dispatch(request):
            self.assertNotIn(b"maxkbSandbox", request.content)
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": 0, "result": {}})

        self.assertEqual(await self.run_proxy(dispatch), [{"jsonrpc": "2.0", "id": 0, "result": {}}])

    async def test_transport_failures_return_sanitized_rpc_errors(self):
        for error, expected in (
            (httpx.ReadTimeout("private"), "timed out"),
            (httpx.ConnectError("private"), "connection failed"),
            (None, "HTTP 503"),
        ):
            with self.subTest(expected=expected):

                async def dispatch(request):
                    if error:
                        raise error
                    return httpx.Response(503)

                (reply,) = await self.run_proxy(dispatch, fail=True)
                self.assertEqual(reply["id"], 0)
                self.assertIn(expected, reply["error"]["message"])
                self.assertNotIn("private", str(reply))

    async def test_session_failure_only_answers_pending_calls(self):
        started = asyncio.Event()

        async def dispatch(request):
            rpc = json.loads(request.content)
            if rpc["method"] == "initialize":
                return httpx.Response(200, json={"jsonrpc": "2.0", "id": "0", "result": {}})
            if "id" not in rpc:
                return httpx.Response(202)
            if rpc["id"] == 1:
                started.set()
                await asyncio.Future()
            await started.wait()
            raise httpx.ReadTimeout("private")

        replies = await self.run_proxy(
            dispatch,
            fail=True,
            followups=[
                {"method": "notifications/initialized"},
                {"method": "tools/call", "id": 1},
                {"method": "tools/call", "id": "second"},
            ],
        )
        self.assertEqual([reply["id"] for reply in replies], ["0", 1, "second"])
        for reply in replies[1:]:
            self.assertIn("timed out", reply["error"]["message"])

    async def test_concurrent_integer_and_string_ids_and_cancellation(self):
        for cancelled_id, expected in ((None, [0, 1, "1", 2]), (1, [0, "1", 2]), ("1", [0, 1, 2])):
            with self.subTest(cancelled_id=cancelled_id):
                started = {1: asyncio.Event(), "1": asyncio.Event()}
                cancelled = []

                async def dispatch(request):
                    rpc = json.loads(request.content)
                    if rpc["method"] == "initialize":
                        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 0, "result": {}})
                    if rpc["method"] == "notifications/cancelled":
                        cancelled.append(rpc["params"]["requestId"])
                    if "id" not in rpc:
                        return httpx.Response(202)
                    if rpc["id"] in started:
                        started[rpc["id"]].set()
                        await asyncio.Future()
                    for event in started.values():
                        await event.wait()
                    raise httpx.ReadTimeout("private")

                followups = [
                    {"method": "notifications/initialized"},
                    {"method": "tools/call", "id": 1},
                    {"method": "tools/call", "id": "1"},
                ]
                if cancelled_id is not None:
                    followups.append({"method": "notifications/cancelled", "params": {"requestId": cancelled_id}})
                followups.append({"method": "tools/call", "id": 2})
                replies = await self.run_proxy(dispatch, fail=True, followups=followups)
                self.assertEqual(cancelled, [] if cancelled_id is None else [cancelled_id])
                self.assertEqual([reply["id"] for reply in replies], expected)
                for reply in replies[1:]:
                    self.assertIn("timed out", reply["error"]["message"])

    async def test_late_response_to_cancelled_string_id_does_not_complete_integer_request(self):
        def message(**fields):
            return SessionMessage(JSONRPCMessage.model_validate({"jsonrpc": "2.0", **fields}))

        pending = sandbox_proxy._PendingRequests()
        for request_id in (1, "1"):
            pending.track(message(method="tools/call", id=request_id).message.root)
        pending.track(message(method="notifications/cancelled", params={"requestId": "1"}).message.root)
        remote_write, remote_read = anyio.create_memory_object_stream(2)
        local_write, local_read = anyio.create_memory_object_stream(2)
        async with remote_write:
            await remote_write.send(message(id="1", error={"code": -32000, "message": "cancelled"}))
            await remote_write.send(message(id=1, result={}))
        async with remote_read, local_write, local_read:
            with self.assertRaises(anyio.EndOfStream):
                await sandbox_proxy.forward_responses(remote_read, local_write, pending)
            self.assertEqual(local_read.receive_nowait().message.root.id, 1)
            with self.assertRaises(anyio.WouldBlock):
                local_read.receive_nowait()
        self.assertFalse(pending.ids)

    async def test_initialized_notification_failure_without_a_pending_request_has_no_rpc_reply(self):
        async def dispatch(request):
            if json.loads(request.content)["method"] == "initialize":
                return httpx.Response(200, json={"jsonrpc": "2.0", "id": 0, "result": {}})
            return httpx.Response(503, text="private")

        replies = await self.run_proxy(dispatch, fail=True, followups=[{"method": "notifications/initialized"}])
        self.assertEqual(replies, [{"jsonrpc": "2.0", "id": 0, "result": {}}])

    async def test_initialized_notification_error_only_reaches_the_affected_request(self):
        for status, expected in ((503, "HTTP 503"), (404, "timed out")):
            with self.subTest(status=status):
                methods = []

                async def dispatch(request):
                    rpc = json.loads(request.content)
                    methods.append(rpc["method"])
                    if rpc["method"] == "initialize":
                        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 0, "result": {}})
                    if rpc["method"] == "notifications/initialized":
                        return httpx.Response(status, text="private")
                    # The SDK ignores 404 on notifications. The following request fails independently.
                    raise httpx.ReadTimeout("private")

                replies = await self.run_proxy(
                    dispatch,
                    fail=True,
                    followups=[{"method": "notifications/initialized"}, {"method": "tools/list", "id": 1}],
                )
                expected_methods = ["initialize", "notifications/initialized"]
                if status == 404:
                    expected_methods.append("tools/list")
                self.assertEqual(methods, expected_methods)
                self.assertEqual([reply["id"] for reply in replies], [0, 1])
                self.assertIn(expected, replies[1]["error"]["message"])
                self.assertNotIn("private", str(replies))
