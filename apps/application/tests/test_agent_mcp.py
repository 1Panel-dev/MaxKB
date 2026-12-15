"""Exercise the agent's MCP session lifetime with the real SDK and in-memory HTTP."""

import asyncio
import json
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from django.test import SimpleTestCase

from application.workflow.common import CancelledException
from application.workflow.nodes.ai_chat_node import agent
from common.mcp.client import create_mcp_client
from maxkb.const import CONFIG


class AgentMCPTests(SimpleTestCase):
    def setUp(self):
        self.clients = []
        self.methods = []
        self.servers = {"library": {"transport": "streamable_http", "url": "http://testserver/library"}}
        self.enterContext(patch.dict(CONFIG, SANDBOX=0, MCP_MAX_CONCURRENT_CALLS=2))
        self.enterContext(patch("langchain_mcp_adapters.sessions.create_mcp_http_client", self.new_client))

    def new_client(self, **kwargs):
        client = httpx.AsyncClient(transport=httpx.MockTransport(self.dispatch), **kwargs)
        self.clients.append(client)
        return client

    async def dispatch(self, request):
        data = json.loads(request.content)
        method = data["method"]
        self.methods.append(method)
        name = request.url.path.strip("/")
        if method == "initialize":
            result = {
                "protocolVersion": data["params"]["protocolVersion"],
                "capabilities": {"tools": {}},
                "serverInfo": {"name": name, "version": "1"},
            }
        elif method == "notifications/initialized":
            return httpx.Response(202)
        elif method == "tools/list":
            schema = {"type": "object", "properties": {"query": {"type": "string"}}}
            result = {"tools": [{"name": name, "inputSchema": schema}]}
        else:
            self.assertEqual(method, "tools/call")
            result = await self.retrieve(data["params"]["arguments"]["query"])
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": data["id"], "result": result})

    async def retrieve(self, query):
        return {"content": [{"type": "text", "text": query}]}

    def test_agent_reuses_session_until_stream_ends_and_preserves_cancellation(self):
        errors = []
        cancelled = CancelledException()

        def build_agent(*, tools, **kwargs):
            async def stream(*args, **kwargs):
                for query in ("first", "second", "third"):
                    result = await tools[0].ainvoke({"query": query})
                    yield result[0]["text"], {}

            return SimpleNamespace(astream=stream)

        for cancel in (False, True):
            messages = []

            def on_next(message):
                messages.append(message)
                if cancel:
                    raise cancelled

            with TemporaryDirectory() as directory, patch.object(agent, "create_deep_agent", build_agent):
                agent.create_agent(
                    None,
                    "system",
                    [],
                    json.dumps(self.servers),
                    SimpleNamespace(on_next=on_next, on_complete=errors.append),
                    chat_id=directory,
                    async_runner=SimpleNamespace(run_async=lambda fn: asyncio.run(fn())),
                )
            self.assertEqual(messages, ["first"] if cancel else ["first", "second", "third"])
            self.assertTrue(all(client.is_closed for client in self.clients))
        self.assertEqual(errors, [None, cancelled])
        self.assertEqual(len(self.clients), 2)
        discovery = ["initialize", "notifications/initialized", "tools/list"]
        self.assertEqual(self.methods, discovery + ["tools/call"] * 3 + discovery + ["tools/call"])

    async def test_parallel_calls_share_server_limit_and_match_replies(self):
        active = peak = 0
        started = asyncio.Event()
        release = asyncio.Event()

        async def retrieve(query):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            if active == 2:
                started.set()
            await release.wait()
            active -= 1
            return {"content": [{"type": "text", "text": query}]}

        self.retrieve = retrieve
        async with asyncio.timeout(3), create_mcp_client(self.servers).agent_tools() as tools:
            calls = asyncio.gather(*(tools[0].ainvoke({"query": str(i)}) for i in range(5)))
            await started.wait()
            release.set()
            results = await calls
        self.assertEqual([result[0]["text"] for result in results], list("01234"))
        self.assertEqual(peak, 2)
        self.assertEqual(len(self.clients), 1)
        self.assertTrue(self.clients[0].is_closed)

    async def test_discovery_failure_releases_other_sessions(self):
        self.servers["another"] = {"transport": "streamable_http", "url": "http://testserver/another"}
        dispatch = self.dispatch
        listed = asyncio.Event()

        async def fail_second(request):
            if request.url.path == "/another":
                await listed.wait()
                return httpx.Response(503)
            if json.loads(request.content)["method"] == "tools/list":
                listed.set()
            return await dispatch(request)

        self.dispatch = fail_second
        async with asyncio.timeout(3):
            with self.assertRaises(ExceptionGroup) as raised:
                async with create_mcp_client(self.servers).agent_tools():
                    self.fail("The agent cannot start with incomplete discovery")
        self.assertIsNotNone(raised.exception.subgroup(httpx.HTTPStatusError))
        self.assertEqual(len(self.clients), 2)
        self.assertTrue(all(client.is_closed for client in self.clients))

    async def test_cancelling_in_flight_call_closes_all_servers(self):
        self.servers["another"] = {"transport": "streamable_http", "url": "http://testserver/another"}
        started = asyncio.Event()

        async def retrieve(query):
            started.set()
            await asyncio.Future()

        async def run():
            async with create_mcp_client(self.servers).agent_tools() as tools:
                self.assertEqual([tool.name for tool in tools], ["library", "another"])
                await tools[0].ainvoke({"query": "waiting"})

        self.retrieve = retrieve
        async with asyncio.timeout(3):
            task = asyncio.create_task(run())
            await started.wait()
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        self.assertEqual(len(self.clients), 2)
        self.assertTrue(all(client.is_closed for client in self.clients))
