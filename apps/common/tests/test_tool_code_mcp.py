"""MCP server code generation from custom tool source (ToolExecutor)."""

import asyncio
import sys
import types
from unittest.mock import patch

from django.test import SimpleTestCase

from common.utils.tool_code import ToolExecutor


class _FakeBaseModel:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


def _run_generated(code, params=None, name="tool", description="desc", tool_id="tid"):
    """Generate MCP server code and exec it with FastMCP/pydantic stubbed out."""
    generated = ToolExecutor()._generate_mcp_server_code(code, params or {}, name, description, tool_id)
    registered = {}

    class FakeFastMCP:
        def __init__(self, *args, **kwargs):
            pass

        def tool(self, description=None):
            def decorator(func):
                registered[func.__name__] = func
                return func

            return decorator

        def run(self, *args, **kwargs):
            pass

    fastmcp_module = types.ModuleType("mcp.server.fastmcp")
    fastmcp_module.FastMCP = FakeFastMCP
    pydantic_module = types.ModuleType("pydantic")
    pydantic_module.BaseModel = _FakeBaseModel
    namespace = {}
    with patch.dict(
        sys.modules,
        {"mcp.server.fastmcp": fastmcp_module, "pydantic": pydantic_module},
    ):
        exec(compile(generated, "<generated-mcp>", "exec"), namespace)
    return registered, namespace


class GenerateMcpServerCodeTests(SimpleTestCase):
    def test_async_tool_function_is_registered(self):
        tools, _ = _run_generated("async def fetch(x):\n    return x + 1\n")
        self.assertIn("fetch", tools)
        result = asyncio.run(tools["fetch"](41))
        self.assertEqual(result.result, 42)
        self.assertEqual(result.tool_id, "tid")

    def test_nested_helper_return_is_not_wrapped(self):
        code = "def outer(x):\n    def helper(y):\n        return y + 1\n    return helper(x) * 2\n"
        tools, _ = _run_generated(code)
        self.assertEqual(tools["outer"](10).result, 22)

    def test_nested_class_method_return_is_not_wrapped(self):
        code = (
            "def outer(x):\n"
            "    class Calc:\n"
            "        def double(self, y):\n"
            "            return y * 2\n"
            "    return Calc().double(x)\n"
        )
        tools, _ = _run_generated(code)
        self.assertEqual(tools["outer"](21).result, 42)

    def test_list_and_dict_param_defaults_keep_their_type(self):
        code = "def collect(items=None, opts=None):\n    return (items, opts)\n"
        tools, _ = _run_generated(code, params={"items": [1, 2], "opts": {"a": 1}})
        self.assertEqual(tools["collect"]().result, ([1, 2], {"a": 1}))

    def test_existing_defaults_are_not_replaced_with_none(self):
        tools, _ = _run_generated("def add(a=5, b=6):\n    return a + b\n", params={"b": 7})
        self.assertEqual(tools["add"]().result, 12)

    def test_keyword_only_param_default_is_applied(self):
        tools, _ = _run_generated(
            "def scale(a, *, factor=2):\n    return a * factor\n",
            params={"factor": 3},
        )
        self.assertEqual(tools["scale"](4).result, 12)

    def test_positional_only_param_default_is_applied(self):
        tools, _ = _run_generated(
            "def add(a=1, /, b=2):\n    return a + b\n",
            params={"a": 10},
        )
        self.assertEqual(tools["add"]().result, 12)

    def test_keyword_only_unsafe_annotation_is_sanitized(self):
        code = "def handle(a, *, resp: SomeUndefinedType = None):\n    return a\n"
        tools, _ = _run_generated(code)
        self.assertEqual(tools["handle"](3).result, 3)

    def test_description_with_quote_and_backslash_generates_valid_code(self):
        tools, _ = _run_generated(
            "def ping():\n    return 'pong'\n",
            name="it's a tool",
            description="ends with backslash \\",
        )
        self.assertEqual(tools["ping"]().result, "pong")
