import asyncio
import json
from unittest.mock import AsyncMock, patch

import anyio
import httpx
from django.test import SimpleTestCase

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

    async def test_remote_eof_releases_stdin_reader(self):
        async def dispatch(request):
            method = json.loads(request.content)["method"]
            if method == "initialize":
                return httpx.Response(200, json={"jsonrpc": "2.0", "id": 0, "result": {}})
            return httpx.Response(503)

        replies = await self.run_proxy(
            dispatch,
            fail=True,
            followups=[{"method": "notifications/initialized"}, {"method": "tools/list", "id": 1}],
        )
        self.assertEqual([reply["id"] for reply in replies], [0])
