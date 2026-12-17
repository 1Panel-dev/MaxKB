from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase

from application.models import ChatRecord
from application.serializers.application_chat_record import (
    ApplicationChatRecordQuerySerializers,
    _extract_legacy_paragraph_list,
)


def paragraph(paragraph_id):
    return {"id": paragraph_id, "document_id": "document-1", "knowledge_id": "knowledge-1"}


def search_node(*paragraph_ids, show_knowledge=True):
    return {
        "type": "search-knowledge-node",
        "show_knowledge": show_knowledge,
        "paragraph_list": [paragraph(paragraph_id) for paragraph_id in paragraph_ids],
    }


def ids(paragraph_list):
    return [item["id"] for item in paragraph_list]


class ExtractParagraphListTests(SimpleTestCase):
    """v3 写入：details 为节点列表，循环节点迭代在 children。"""

    def test_empty_details(self):
        self.assertEqual(ChatRecord.extract_paragraph_list([]), [])

    def test_hidden_sources_are_skipped(self):
        details = [search_node("p1"), search_node("p2", show_knowledge=False)]

        self.assertEqual(ids(ChatRecord.extract_paragraph_list(details)), ["p1"])

    def test_reranker_and_dedupe(self):
        details = [
            search_node("p1", "p2"),
            {
                "type": "reranker-node",
                "show_knowledge": True,
                "result_list": [
                    {"metadata": paragraph("p2")},
                    {"metadata": paragraph("p3")},
                    {"metadata": {"id": "x"}},
                ],
            },
        ]

        self.assertEqual(ids(ChatRecord.extract_paragraph_list(details)), ["p1", "p2", "p3"])

    def test_loop_children_including_nested_loop(self):
        nested_loop = {"type": "loop-node", "children": [[search_node("p3")]]}
        details = [{"type": "loop-node", "children": [[search_node("p1")], [search_node("p2"), nested_loop]]}]

        self.assertEqual(ids(ChatRecord.extract_paragraph_list(details)), ["p1", "p2", "p3"])


class ExtractLegacyParagraphListTests(SimpleTestCase):
    """升级前历史记录回退：兼容 v1/v2 格式与 v3 格式。"""

    def test_empty_details(self):
        self.assertEqual(_extract_legacy_paragraph_list({}), [])
        self.assertEqual(_extract_legacy_paragraph_list(None), [])

    def test_simple_application_search_step(self):
        details = {"search_step": {"paragraph_list": [paragraph("p1")]}, "problem_padding": {}}

        self.assertEqual(ids(_extract_legacy_paragraph_list(details)), ["p1"])

    def test_workflow_dict_keyed_by_node_id(self):
        details = {"node-1": search_node("p1"), "node-2": search_node("p2", show_knowledge=False)}

        self.assertEqual(ids(_extract_legacy_paragraph_list(details)), ["p1"])

    def test_loop_node_data(self):
        details = [
            {"type": "loop-node", "loop_node_data": [{"inner": search_node("p1")}, {"inner": search_node("p2")}]}
        ]

        self.assertEqual(ids(_extract_legacy_paragraph_list(details)), ["p1", "p2"])

    def test_v3_details_match_write_extractor(self):
        details = [search_node("p1"), {"type": "loop-node", "children": [[search_node("p2")]]}]

        self.assertEqual(_extract_legacy_paragraph_list(details), ChatRecord.extract_paragraph_list(details))


class PageParagraphColumnTests(SimpleTestCase):
    def setUp(self):
        serializer = patch("application.serializers.application_chat_record.ChatRecordSerializerModel")
        serializer.start().return_value.data = {}
        self.addCleanup(serializer.stop)

    @patch("knowledge.services.multimodal_retrieval.QuerySet")
    def test_page_reads_column_without_details(self, query_set):
        query_set.return_value.filter.return_value.values_list.return_value = []

        class Record(SimpleNamespace):
            @property
            def details(self):
                raise AssertionError("分页不应读取 details")

        record = Record(paragraph_list=[paragraph("p1")], improve_paragraph_id_list=[])

        result = ApplicationChatRecordQuerySerializers.to_page_record(record, True)

        self.assertEqual(ids(result["paragraph_list"]), ["p1"])
        self.assertNotIn("execution_details", result)
        self.assertNotIn("padding_problem_text", result)

    @patch("application.serializers.application_chat_record.ChatRecord.objects.bulk_update")
    @patch("application.serializers.application_chat_record.QuerySet")
    def test_fill_paragraph_list_backfills_null_rows_in_one_query(self, query_set, bulk_update):
        filled = SimpleNamespace(id="record-1", paragraph_list=[paragraph("p0")])
        legacy = SimpleNamespace(id="record-2", paragraph_list=None)
        values_list = query_set.return_value.filter.return_value.values_list
        values_list.return_value.iterator.return_value = iter(
            [("record-2", {"search_step": {"paragraph_list": [paragraph("p1")]}})]
        )

        ApplicationChatRecordQuerySerializers.fill_paragraph_list([filled, legacy])

        self.assertEqual(ids(legacy.paragraph_list), ["p1"])
        self.assertEqual(ids(filled.paragraph_list), ["p0"])
        self.assertEqual(list(query_set.return_value.filter.call_args.kwargs["id__in"]), ["record-2"])
        values_list.assert_called_once_with("id", "details")
        self.assertEqual(list(bulk_update.call_args.args[0]), [legacy])
        self.assertEqual(bulk_update.call_args.args[1], ["paragraph_list"])

    @patch("application.serializers.application_chat_record.QuerySet")
    def test_fill_paragraph_list_skips_when_all_filled(self, query_set):
        ApplicationChatRecordQuerySerializers.fill_paragraph_list([SimpleNamespace(id="record-1", paragraph_list=[])])

        query_set.assert_not_called()
