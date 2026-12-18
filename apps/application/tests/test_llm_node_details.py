from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase
from langchain_core.messages import HumanMessage, SystemMessage

from application.workflow.i_node import INode
from application.workflow.nodes.llm_node.llm_node import LLMNode


def _llm_node():
    node = LLMNode.__new__(LLMNode)
    node.data = {}
    node.workflow_manage = MagicMock()
    node.workflow_manage.generate_prompt = lambda text: text
    node.get_workflow_parameters = MagicMock(return_value={})
    node.get_context = MagicMock(return_value=None)
    return node


def _llm_details(node, keep=20):
    """以固定的截尾条数取 LLM 节点详情,不依赖默认配置"""
    with (
        patch.object(INode, "get_details", return_value={}),
        patch("application.workflow.nodes.llm_node.llm_node.get_max_context_details_count", return_value=keep),
    ):
        return node.get_details()


class LLMNodeDetailsTests(SimpleTestCase):
    def test_details_store_context_tail_without_node_system(self):
        node = _llm_node()
        context = [{"role": "system", "content": "ctx-system"}] + [
            {"role": "user" if i % 2 == 0 else "assistant", "content": f"m{i}"} for i in range(29)
        ]
        node.workflow_manage.get_reference_field = MagicMock(return_value=context)

        messages = node._build_messages(
            {"enable_context": True, "context_variable": ["loop", "messages"], "system": "SYS", "prompt": "Q"}
        )

        # 模型输入完整:合并后的 system + 全部上下文 + prompt
        self.assertEqual(len(messages), 31)
        self.assertIsInstance(messages[0], SystemMessage)
        self.assertEqual(messages[0].content, "SYS\n\nctx-system")
        self.assertIsInstance(messages[-1], HumanMessage)
        # data 保存完整的上下文与 prompt,不含节点 system
        self.assertEqual(len(node.data["message_list"]), 31)
        self.assertEqual(node.data["message_list"][0], {"content": "ctx-system", "role": "system"})
        self.assertEqual(node.data["system"], "SYS")
        # 执行详情只输出最后 20 条
        details = _llm_details(node)
        self.assertEqual(len(details["message_list"]), 20)
        self.assertEqual(details["message_list_omitted"], 11)
        self.assertEqual(details["message_list"][-1], {"content": "Q", "role": "human"})
        self.assertTrue(all("SYS" not in str(m["content"]) for m in details["message_list"]))

    def test_short_context_keeps_its_own_system_unmerged(self):
        node = _llm_node()
        node.workflow_manage.get_reference_field = MagicMock(return_value=[{"role": "system", "content": "ctx"}])

        node._build_messages(
            {"enable_context": True, "context_variable": ["loop", "messages"], "system": "SYS", "prompt": "Q"}
        )

        details = _llm_details(node)
        self.assertEqual(
            details["message_list"], [{"content": "ctx", "role": "system"}, {"content": "Q", "role": "human"}]
        )
        self.assertNotIn("message_list_omitted", details)
