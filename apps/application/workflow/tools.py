# coding=utf-8
"""
@project: MaxKB
@Author：虎虎虎
@file： tools.py
@date：2026/6/29 18:44
@desc:
"""

from collections.abc import Callable

from langchain_core.messages import AIMessageChunk, BaseMessage

from application.workflow.message.struct.content import Content, NodeInfo, Position
from application.workflow.message.struct.reasoning_content import ReasoningContent
from application.workflow.message.struct.text_content import TextContent
from application.workflow.status import Status

REASONING_KEYS = ("reasoning_content", "reasoning", "reasoning_text", "thinking")


def _metadata_reasoning(chunk: BaseMessage) -> tuple[str | None, str | None]:
    """优先使用模型显式返回的字段，避免同一段思考在元数据和内容块中重复出现。"""
    for key in REASONING_KEYS:
        value = chunk.additional_kwargs.get(key)
        if isinstance(value, str) and value:
            return key, value
    value = chunk.response_metadata.get("reasoning_content")
    if isinstance(value, str) and value:
        return "reasoning_content", value
    return None, None


def _block_reasoning(block: dict) -> str:
    kind = block.get("type")
    if kind in ("thinking", "reasoning"):
        value = block.get(kind) or block.get("text")
        if isinstance(value, str):
            return value
    return ""


def to_reasoning_chunk(chunk: BaseMessage) -> tuple[str | None, str | None]:
    """保留模型元数据的字段名，缺失时读取 LangChain 标准思考块。"""
    key, value = _metadata_reasoning(chunk)
    if value or not isinstance(chunk.content, list):
        return key, value
    # 纯文本分片无需转换。部分供应商的转换器会从原始块中移除 index，使用副本保护历史消息。
    if all(isinstance(block, str) or block.get("type") == "text" for block in chunk.content):
        return None, None
    blocks = chunk.model_copy(deep=True).content_blocks
    # 不展开 non_standard 块，避免把未识别的供应商数据展示给用户。
    reasoning = "".join(_block_reasoning(block) for block in blocks if isinstance(block, dict))
    return ("reasoning", reasoning) if reasoning else (None, None)


class Reasoning:
    def __init__(self, reasoning_content_start, reasoning_content_end):
        self.content = ""
        self.reasoning_content = ""
        # 匹配时会忽略模型输出的前导空白，标签自身的前导空白也要去掉，否则永远匹配不上
        self._start = (reasoning_content_start or "").lstrip()
        self._end = reasoning_content_end
        self._in_reasoning = False
        self._in_answer = not self._start
        self._pending = ""
        self._before_end = ""
        self._has_reasoning_metadata = False

    @classmethod
    def from_setting(cls, setting):
        setting = setting or {}
        return cls(setting.get("reasoning_content_start", "<think>"), setting.get("reasoning_content_end", "</think>"))

    def _record(self, text: str, reasoning: str) -> dict[str, str]:
        self.content += text
        self.reasoning_content += reasoning
        return {"content": text, "reasoning_content": reasoning}

    def get_end_reasoning_content(self) -> dict[str, str]:
        pending = self._before_end + self._pending
        self._before_end = self._pending = ""
        if self._in_reasoning:
            return self._record("", "" if self._has_reasoning_metadata else pending)
        return self._record(pending, "")

    def get_reasoning_content(self, chunk: BaseMessage) -> dict[str, str]:
        if not isinstance(chunk, BaseMessage):
            chunk = AIMessageChunk(
                content=chunk.content or "",
                additional_kwargs=getattr(chunk, "additional_kwargs", {}),
                response_metadata=getattr(chunk, "response_metadata", {}),
            )

        content = chunk.content
        if isinstance(content, list) and any(isinstance(block, dict) and _block_reasoning(block) for block in content):
            # 保留原生块的相对位置，合并后的 chunk.text 已无法判断内联思考和显式思考的先后。
            _, metadata = _metadata_reasoning(chunk)
            if not metadata:
                return self._parse_blocks(content)
        else:
            _, metadata = to_reasoning_chunk(chunk)

        text, inline = self._parse_text(chunk.text)
        if metadata:
            # 同一分片的思考已用元数据输出，跨分片的结束标签仍需继续识别。
            self._before_end = ""
            self._has_reasoning_metadata = True
        return self._record(text, metadata or inline)

    def _parse_blocks(self, blocks):
        answer = []
        reasoning = []
        for block in blocks:
            if isinstance(block, dict):
                if value := _block_reasoning(block):
                    # 结束标签还没收齐时，标签之前的文字仍在本次显式思考之前。
                    reasoning.extend((self._before_end, value))
                    self._before_end = ""
                    continue
                if block.get("type") != "text":
                    continue
                block = block.get("text")
            if isinstance(block, str):
                text, inline = self._parse_text(block)
                answer.append(text)
                reasoning.append(inline)
        return self._record("".join(answer), "".join(reasoning))

    def _parse_text(self, text: str) -> tuple[str, str]:
        if self._in_answer:
            return text, ""
        if not self._end:
            return "", text

        text = self._pending + text
        self._pending = ""
        if not self._in_reasoning:
            # 模型可能在思考标签前输出换行或空格；不是思考内容时仍原样返回这些空白
            stripped = text.lstrip()
            if len(stripped) < len(self._start):
                self._pending = text
                return "", ""
            if not stripped.startswith(self._start):
                self._in_answer = True
                return text, ""
            self._in_reasoning = True
            text = stripped[len(self._start) :]

        inline, end, answer = text.partition(self._end)
        if end:
            self._in_reasoning = False
            self._in_answer = True
        else:
            # 只缓存可能跨分片的结束标签，普通的 "<" 不会吞掉后续正文。
            for length in range(min(len(text), len(self._end) - 1), 0, -1):
                if text.endswith(self._end[:length]):
                    self._before_end += text[:-length]
                    self._pending = text[-length:]
                    return "", ""
        reasoning = self._before_end + inline
        self._before_end = ""
        return answer, reasoning


class ReasoningStream:
    """三个对话类节点共用解析器和输出顺序，展示开关由各节点的 write 处理。"""

    def __init__(self, setting, write: Callable[[Content], None], node_info: NodeInfo, reasoning_id: str, text_id: str):
        self.parser = Reasoning.from_setting(setting)
        self.write = write
        self.node_info = node_info
        self.position = Position(node_info.id)
        self.reasoning_id = reasoning_id
        self.text_id = text_id
        self._reasoning_open = False

    def feed(self, chunk: BaseMessage):
        self._emit(self.parser.get_reasoning_content(chunk))

    def finish(self):
        self._emit(self.parser.get_end_reasoning_content())
        self._close_reasoning()

    def _emit(self, result):
        if reasoning := result["reasoning_content"]:
            self._reasoning_open = True
            self.write(ReasoningContent(self.reasoning_id, reasoning, Status.RUNNING, self.node_info, self.position))
        if text := result["content"]:
            self._close_reasoning()
            self.write(TextContent(self.text_id, text, Status.RUNNING, self.node_info, self.position))

    def _close_reasoning(self):
        if self._reasoning_open:
            self._reasoning_open = False
            self.write(ReasoningContent(self.reasoning_id, "", Status.SUCCESS, self.node_info, self.position))
