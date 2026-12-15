"""MCP backend honoring the application's sandbox switch."""

import asyncio
from contextlib import asynccontextmanager

from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools
from mcp.types import CallToolResult

from common.mcp.config import InternalMCPConfig, remote_connection, validate_mcp_servers
from common.mcp.sandbox import sandbox_connection
from maxkb.const import CONFIG


class SandboxMCPBackend(MultiServerMCPClient):
    """Provide MCP tools and sessions using the configured sandbox mode.

    Use agent_tools() for one agent run. Inherited get_tools() remains available
    for independent discovery without retaining sessions or sandbox workers.
    """

    def __init__(self, servers: dict):
        super().__init__(connections=self._build_connections(servers))

    @staticmethod
    def _build_connections(servers: dict) -> dict:
        if not isinstance(servers, dict):
            raise ValueError("MCP servers must be an object")
        connections = {}
        for name, config in servers.items():
            if not isinstance(config, dict):
                raise ValueError("MCP server configuration must be an object")
            internal = isinstance(config, InternalMCPConfig)
            if internal and config.get("transport") == "stdio":
                connections[name] = dict(config)
                continue
            validate_mcp_servers({name: config})
            if internal:
                connections[name] = dict(config)
            elif bool(int(CONFIG.get("SANDBOX", 1))):
                connections[name] = sandbox_connection(config)
            else:
                connections[name] = remote_connection(config)
        return connections

    @asynccontextmanager
    async def agent_tools(self):
        """Discover servers in parallel and keep their sessions local to this run."""
        if not self.connections:
            yield []
            return

        limit = max(1, int(CONFIG.get("MCP_MAX_CONCURRENT_CALLS", 4)))
        tools_by_server = {}
        ready = asyncio.Event()
        finished = asyncio.Event()

        async def serve(name):
            # The SDK's AnyIO cancel scopes must open and close in the same task.
            slots = asyncio.Semaphore(limit)

            async def limit_calls(request, handler):
                async with slots:
                    return await handler(request)

            async with self.session(name) as session:
                tools_by_server[name] = await load_mcp_tools(
                    session,
                    server_name=name,
                    callbacks=self.callbacks,
                    tool_interceptors=[limit_calls, *self.tool_interceptors],
                    tool_name_prefix=self.tool_name_prefix,
                    handle_tool_errors=self.handle_tool_errors,
                )
                if len(tools_by_server) == len(self.connections):
                    ready.set()
                await finished.wait()

        async with asyncio.TaskGroup() as tasks:
            for name in self.connections:
                tasks.create_task(serve(name))
            await ready.wait()
            try:
                yield [tool for name in self.connections for tool in tools_by_server[name]]
            finally:
                finished.set()

    async def call_tool(self, server_name: str, tool_name: str, arguments: dict | None = None) -> CallToolResult:
        """Call one tool and close its session/worker, preserving the MCP result."""
        async with self.session(server_name) as session:
            return await session.call_tool(tool_name, arguments)
