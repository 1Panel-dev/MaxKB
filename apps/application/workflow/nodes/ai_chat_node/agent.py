# coding=utf-8
"""
@project: MaxKB
@Author:虎虎虎
@file:  agent.py
@date:  2026/9/14 16:59
@desc:  AI 对话节点的 Agent（MCP / deepagents）执行逻辑。

从 application/flow/tools.py 抽离，供新工作流引擎的 ai_chat_node 使用，
避免新引擎反向依赖旧引擎的 flow.tools 模块。
"""

import json
import os
import re
import shutil

import langchain_core.messages.ai as _lc_ai_module
import uuid_utils.compat as uuid
from deepagents import create_deep_agent
from langchain.agents.middleware import AgentMiddleware
from langchain_core.utils._merge import merge_lists as _original_merge_lists
from common.mcp.client import create_mcp_client
from langgraph.checkpoint.memory import MemorySaver

from application.workflow.backend.sandbox_shell import SandboxShellBackend
from application.workflow.common import CancelledException
from application.workflow.nodes.ai_chat_node.tools.skill import init_skills
from maxkb.const import CONFIG


# ---------------------------------------------------------------------------
# Fix: qwen's OpenAI-compatible streaming sends id='' (empty string) for
# intermediate tool_call_chunks while only the first chunk carries the real
# id ('call_xxx...'). langchain-core's merge_lists treats '' != 'call_xxx' as
# an ID conflict and _appends_ instead of merging → the accumulated AIMessage
# ends up with two separate tool_calls (one with empty args, one with empty
# id) instead of one correct entry. This causes the Qwen API to reject the
# next request with "function.arguments must be in JSON format".
#
# Patch: normalise id='' → None for items that have an 'index' key
# (i.e. tool_call_chunk dicts). merge_lists treats None as "no id" and will
# merge with any existing entry, keeping the real id from the first chunk.
# ---------------------------------------------------------------------------
def _merge_lists_normalize_empty_tool_chunk_ids(left, *others):
    """Wrapper around merge_lists that normalises empty-string IDs to None in
    tool_call_chunk items (those with an 'index' key) so that qwen streaming
    chunks with id='' are merged correctly by index."""

    def _norm(lst):
        if lst is None:
            return lst
        result = []
        for item in lst:
            if isinstance(item, dict) and "index" in item and item.get("id") == "":
                item = {**item, "id": None}
            result.append(item)
        return result

    return _original_merge_lists(
        _norm(left),
        *[_norm(o) for o in others],
    )


# Replace the module-level reference used by add_ai_message_chunks in ai.py
_lc_ai_module.merge_lists = _merge_lists_normalize_empty_tool_chunk_ids


def _get_tool_call_id(raw_id):
    if not raw_id:
        return None
    if not isinstance(raw_id, str):
        raw_id = str(raw_id)

    s = raw_id
    prefix = "call_"
    positions = [m.start() for m in re.finditer(re.escape(prefix), s)]
    if not positions:
        return raw_id

    # 取最后一个前缀位置，截到下一个前缀或结尾
    start = positions[-1]
    end = len(s)
    for pos in positions:
        if pos > start:
            end = pos
            break

    tool_id = s[start:end]
    return tool_id or raw_id


class ToolCallStreamManagement:
    def __init__(self):
        self.index_id_map = {}
        self.id_name_map = {}
        self.tool_uuid_map = {}
        self.use_tool_id_list = set()

    @staticmethod
    def get_fallback_tool_calls(msg):
        source = msg.tool_calls or msg.invalid_tool_calls
        if source:
            return [(tc.get("index"), tc.get("id"), tc.get("name"), tc.get("args", "")) for tc in source]
        result = []
        for tc in msg.additional_kwargs.get("tool_calls", []):
            func = tc.get("function")
            if isinstance(func, dict):
                result.append((tc.get("index"), tc.get("id"), func.get("name"), func.get("arguments", "")))
            else:
                result.append((tc.get("index"), tc.get("id"), tc.get("name"), tc.get("arguments", "")))
        return result

    def get_tool_id(self, index, raw_id):
        if raw_id and str(raw_id).strip():
            tool_id = _get_tool_call_id(str(raw_id).strip())
            if index is not None:
                self.index_id_map[index] = tool_id
            return tool_id
        if index is not None:
            return self.index_id_map.get(index)
        return None

    def get_tool_name(self, tool_id, default=None):
        return self.id_name_map.get(tool_id, default)

    def add_tool_id(self, tool_id):
        self.use_tool_id_list.add(tool_id)

    def get_tool_uuid(self, tool_id):
        if tool_id not in self.tool_uuid_map:
            self.tool_uuid_map[tool_id] = str(uuid.uuid7())
        return self.tool_uuid_map.get(tool_id)

    def tool_id_is_used(self, tool_id):
        return tool_id in self.use_tool_id_list

    def set_tool_id_name(self, tool_id, name):
        self.id_name_map[tool_id] = name


# deepagents 内置的文件与 Shell 工具
_FILESYSTEM_TOOL_NAMES = frozenset({"ls", "read_file", "write_file", "edit_file", "delete", "glob", "grep", "execute"})


class HideFilesystemToolsMiddleware(AgentMiddleware):
    """
    未启用技能时隐藏 deepagents 内置的文件与 Shell 工具，模型只能使用节点配置的工具与 MCP，
    避免绕过 MCP 自己写文件或在服务器上执行命令。
    """

    @staticmethod
    def _filter(request):
        tools = [
            tool
            for tool in request.tools
            if (tool.get("name") if isinstance(tool, dict) else getattr(tool, "name", None))
            not in _FILESYSTEM_TOOL_NAMES
        ]
        return request.override(tools=tools) if len(tools) != len(request.tools) else request

    def wrap_model_call(self, request, handler):
        return handler(self._filter(request))

    async def awrap_model_call(self, request, handler):
        return await handler(self._filter(request))


def create_agent(
    chat_model,
    system_prompt,
    message_list,
    mcp_servers,
    call_back,
    chat_id=None,
    skill_tool_ids=None,
    extra_tools=None,
    async_runner=None,
):
    # 创建临时文件夹
    if chat_id:
        temp_dir = os.path.join("/tmp", chat_id)
    else:
        temp_dir = os.path.join("/tmp", str(uuid.uuid7()))
    skills_dir = os.path.join(temp_dir, "skills")
    os.makedirs(skills_dir, exist_ok=True)

    async def _run():
        servers = json.loads(mcp_servers)
        if servers == {}:
            return await _stream([])
        async with create_mcp_client(servers).agent_tools() as tools:
            await _stream(tools)

    async def _stream(tools):
        checkpointer = MemorySaver()
        for tool in tools:
            tool.handle_tool_error = True
        if extra_tools:
            for tool in extra_tools:
                tools.append(tool)

        # 只有技能需要读写技能文件并执行脚本，才挂载本机 Shell 后端与内置文件工具；
        # 仅 MCP/工具时使用默认的内存后端并隐藏内置文件工具，模型只能通过配置的工具完成任务
        agent = create_deep_agent(
            model=chat_model,
            backend=SandboxShellBackend(root_dir=temp_dir, virtual_mode=True) if skill_tool_ids else None,
            skills=["/skills"] if skill_tool_ids else None,
            middleware=() if skill_tool_ids else (HideFilesystemToolsMiddleware(),),
            tools=tools,
            system_prompt=system_prompt,
            interrupt_on={"write_file": False, "read_file": False, "edit_file": False},
            checkpointer=checkpointer,
        )
        recursion_limit = int(CONFIG.get("LANGCHAIN_GRAPH_RECURSION_LIMIT", "100"))
        response = agent.astream(
            {"messages": message_list},
            config={"recursion_limit": recursion_limit, "configurable": {"thread_id": chat_id}},
            stream_mode="messages",
        )

        # 取消:run_async 的 task.cancel() 会让 CancelledError 注入在途的 chunk await,
        # 从而打断正在运行的 MCP/工具调用。
        async for chunk in response:
            msg, metadata = chunk
            # Internal summaries share the model node; filter by source before forwarding any content or tool calls.
            if metadata.get("lc_source") == "summarization":
                continue
            call_back.on_next(msg)

    def _classify_error(e):
        # MCP 会话的 TaskGroup 也可能包裹回调抛出的节点取消异常。
        while isinstance(e, ExceptionGroup):
            e = e.exceptions[0]
        if isinstance(e, CancelledException):
            return e
        return RuntimeError(f"{type(e).__name__}: {str(e)}")

    error = None
    try:
        # 技能初始化含同步 ORM / 文件 IO,在当前工作线程执行,不进入事件循环
        init_skills(skill_tool_ids, temp_dir)
        async_runner.run_async(_run)
    except Exception as e:
        error = _classify_error(e)
    finally:
        # 清理临时文件夹
        shutil.rmtree(temp_dir, ignore_errors=True)
    call_back.on_complete(error)
