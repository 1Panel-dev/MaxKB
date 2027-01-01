"""MCP server code generation from custom tool source (ToolExecutor)."""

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
    descriptions = {}

    class FakeFastMCP:
        def __init__(self, *args, **kwargs):
            pass

        def tool(self, description=None):
            def decorator(func):
                registered[func.__name__] = func
                descriptions[func.__name__] = description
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
    return registered, descriptions


class GenerateMcpServerCodeTests(SimpleTestCase):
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

    def test_name_and_description_with_quotes_and_backslash(self):
        tools, descriptions = _run_generated(
            "def outer(x):\n    return x\n",
            name="it's a \\ tool",
            description='say "hi" \\',
        )
        self.assertEqual(tools["outer"](1).result, 1)
        self.assertIn("it's a", descriptions["outer"])
        self.assertIn('say "hi"', descriptions["outer"])

    def test_none_name_and_description_do_not_crash(self):
        tools, descriptions = _run_generated(
            "def outer(x):\n    return x\n",
            name=None,
            description=None,
        )
        self.assertEqual(tools["outer"](1).result, 1)
        self.assertIsInstance(descriptions["outer"], str)

    def test_keyword_only_unsafe_annotation_is_cleaned(self):
        code = "def outer(x, *, resp: requests.Response = None):\n    return x\n"
        tools, _ = _run_generated(code)
        self.assertEqual(tools["outer"](3).result, 3)

    def test_positional_only_and_vararg_unsafe_annotations_are_cleaned(self):
        code = (
            "def outer(a: requests.Response, /, *args: requests.Response, **kwargs: requests.Response):\n    return a\n"
        )
        tools, _ = _run_generated(code)
        self.assertEqual(tools["outer"](4).result, 4)
