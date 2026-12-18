import json
from unittest.mock import patch
from uuid import uuid4

from django.test import TestCase
from langchain_core.messages import AIMessageChunk

from application import long_term_memory
from application.models import (
    Application,
    ApplicationAccessToken,
    ApplicationFolder,
    ApplicationLongTermMemory,
    ApplicationVersion,
    ChatRecord,
)
from application.serializers.application import ApplicationOperateSerializer
from application.workflow.nodes.search_knowledge_node import SearchKnowledgeNode
from application.workflow.workflow_manage import WorkflowManage
from chat.serializers.chat import ChatSerializers
from models_provider.models import Model
from users.models import User


class LongTermMemoryTests(TestCase):
    questions = [f"For future answers, remember preference {i}." for i in range(1, 8)]

    def setUp(self):
        self.folder = ApplicationFolder.objects.create(id="memory-tests", name="Memory tests")
        self.chat_id = str(uuid4())
        self.user_id = str(uuid4())
        self.model = self.enterContext(patch.object(long_term_memory, "get_model_instance_by_model_workspace_id"))
        self.model.return_value.stream.return_value = [AIMessageChunk(content="Saved preferences")]
        self.enterContext(patch.object(WorkflowManage, "_run_async", WorkflowManage._run))
        self.enterContext(patch("chat.serializers.chat.get_message_queue"))
        self.enterContext(patch("chat.serializers.chat.resolve_chat_user", return_value={"username": "tester"}))
        self.enterContext(patch("chat.serializers.chat.resolve_chat_user_group", return_value=[]))
        self.dispatch = self.enterContext(patch.object(long_term_memory.extract_long_term_memory, "apply_async"))
        self.dispatch.side_effect = lambda args, kwargs: long_term_memory.extract_long_term_memory(*args, **kwargs)

    def create_workflow(self):
        self.settings = {
            "long_term_enable": True,
            "long_term_trigger_type": "ROUND",
            "long_term_trigger_setting": {"rounds": 5},
            "long_term_model_id": str(uuid4()),
        }
        workflow = {
            "nodes": [
                self.node("base-node", self.settings),
                self.node("start-node", {}),
                self.node(
                    "reply-node", {"reply_type": "referencing", "fields": ["start-node", "memory"], "is_result": True}
                ),
            ],
            "edges": [
                {
                    "id": "edge",
                    "type": "edge",
                    "sourceNodeId": "start-node",
                    "targetNodeId": "reply-node",
                    "sourceAnchorId": "start-node_right",
                    "targetAnchorId": "reply-node_left",
                }
            ],
        }
        self.app = Application.objects.create(name="Memory", folder=self.folder, type="WORK_FLOW", work_flow=workflow)
        ApplicationVersion.objects.create(application=self.app, type=self.app.type, work_flow=workflow)
        ApplicationAccessToken.objects.create(application=self.app, access_token=str(uuid4()), access_num=100)

    def publish_simple(self, *, designated_answer=False, enabled=True, trigger_type="ROUND"):
        user = User.objects.create(username="memory-editor")
        self.app = Application(
            name="Simple",
            folder=self.folder,
            type="SIMPLE",
            model=Model.objects.create(name="Chat"),
            long_term_enable=enabled,
            long_term_model=Model.objects.create(name="Memory"),
            long_term_model_params_setting={"temperature": 0.2},
            long_term_trigger_type=trigger_type,
            long_term_trigger_setting=(
                {"rounds": 5} if trigger_type == "ROUND" else {"schedule_type": "daily", "time": ["12:00"]}
            ),
        )
        self.app.model_setting["system"] = "Preferences: {memory}"
        if designated_answer:
            self.app.knowledge_setting["no_references_setting"] = {"status": "designated_answer", "value": "{memory}"}
        self.app.save()
        serializer = ApplicationOperateSerializer(
            data={"user_id": str(user.pk), "workspace_id": self.app.workspace_id, "application_id": str(self.app.pk)}
        )
        with patch.object(serializer, "list_knowledge", return_value=[]):
            serializer.publish({"publish_name": "v1"})

    @staticmethod
    def node(node_type, data):
        return {
            "id": node_type,
            "type": node_type,
            "x": 0,
            "y": 0,
            "properties": {"stepName": node_type, "node_data": data},
        }

    def ask(self, question, **options):
        serializer = ChatSerializers(
            data={
                "application_id": str(self.app.id),
                "chat_id": self.chat_id,
                "chat_user_id": self.user_id,
                "chat_user_type": "CHAT_USER",
                "ip_address": "127.0.0.1",
                "source": {"type": "ONLINE"},
            }
        )
        with self.captureOnCommitCallbacks(execute=True):
            response = serializer.chat({"stream": False, "message": {"content": question}, **options})
        return json.loads(response.content)["data"]["content"]

    def test_published_simple_agent_extracts_after_five_rounds_and_replies_with_memory(self):
        self.publish_simple(designated_answer=True)
        self.assert_fifth_round_memory()
        self.model.assert_called_once_with(self.app.long_term_model_id, self.app.workspace_id, temperature=0.2)

    @patch("application.workflow.nodes.ai_chat_node.ai_chat_node.get_model_instance_by_model_workspace_id")
    def test_simple_system_prompt_uses_memory_with_and_without_knowledge_hits(self, get_model):
        async def echo_system(messages):
            yield AIMessageChunk(content=messages[0].content)

        def knowledge_hit(node):
            node.write_context("is_hit_handling_method_list", [])
            node.write_context("paragraph_list", [{"content": "Match"}])
            node.write_context("data", "Retrieved text")

        self.publish_simple(trigger_type="SCHEDULED")
        ApplicationLongTermMemory.objects.create(application=self.app, chat_user_id=self.user_id, memory="Be concise")
        get_model.return_value.astream.side_effect = echo_system
        self.assertEqual(self.ask("No match"), "Preferences: Be concise")
        with patch.object(SearchKnowledgeNode, "execute", knowledge_hit):
            self.assertEqual(self.ask("Match"), "Preferences: Be concise")
        self.assertIn("Retrieved text", get_model.return_value.astream.call_args.args[0][-1].text)
        self.dispatch.assert_not_called()

    def test_disabled_simple_agent_does_not_reveal_saved_memory(self):
        self.publish_simple(designated_answer=True, enabled=False)
        ApplicationLongTermMemory.objects.create(application=self.app, chat_user_id=self.user_id, memory="Be concise")
        self.assertEqual(self.ask("Hello"), "")
        self.dispatch.assert_not_called()

    def test_fifth_round_generates_memory_for_subsequent_replies(self):
        self.create_workflow()
        self.assert_fifth_round_memory()

    def assert_fifth_round_memory(self):
        for question in self.questions[:5]:
            self.assertEqual(self.ask(question), "")
        self.model.assert_called_once()
        prompt = self.model.return_value.stream.call_args.args[0][0].content
        for question in self.questions[:5]:
            self.assertIn(question, prompt)
        for question in self.questions[5:7]:
            self.assertEqual(self.ask(question), "Saved preferences")
        self.assertEqual(
            ApplicationLongTermMemory.objects.get(application=self.app, chat_user_id=self.user_id).memory,
            "Saved preferences",
        )

    def test_scheduled_memory_reads_structured_and_legacy_messages(self):
        self.create_workflow()
        self.settings.update(
            long_term_trigger_type="SCHEDULED",
            long_term_trigger_setting={"schedule_type": "interval", "interval_unit": "minutes", "interval_value": 2},
            long_term_model_id_type="default",
        )
        default_model_id = str(uuid4())
        self.app.default_model_setting = {
            "LLM": {"model_id": default_model_id, "model_params_setting": {"temperature": 0}}
        }
        self.app.save(update_fields=["work_flow", "default_model_setting"])
        ApplicationVersion.objects.filter(application=self.app).update(work_flow=self.app.work_flow)
        self.ask("Use concise answers.")
        self.dispatch.assert_not_called()
        record = ChatRecord.objects.get(chat_id=self.chat_id)
        record.messages = [
            {"type": "REASONING", "content": "internal reasoning"},
            {"type": "TEXT", "content": "Understood."},
        ]
        record.save(update_fields=["messages"])
        ChatRecord.objects.create(
            chat_id=self.chat_id, problem_text="Legacy question", answer_text="Legacy answer", index=0
        )
        long_term_memory._execute_scheduled_extract("default", self.app.id)
        self.model.assert_called_once_with(default_model_id, self.app.workspace_id, temperature=0)
        prompt = self.model.return_value.stream.call_args.args[0][0].content
        self.assertIn("用户：Use concise answers.\nAI：Understood.", prompt)
        self.assertIn("用户：Legacy question\nAI：Legacy answer", prompt)
        self.assertNotIn("internal reasoning", prompt)

    def test_delayed_fifth_round_uses_its_own_history(self):
        self.create_workflow()
        self.dispatch.side_effect = None
        for question in self.questions[:6]:
            self.ask(question)
        fifth, sixth = self.dispatch.call_args_list[-2:]
        for call in (fifth, sixth):
            args, kwargs = call.args
            long_term_memory.extract_long_term_memory(*args, **kwargs)
        self.model.assert_called_once()
        prompt = self.model.return_value.stream.call_args.args[0][0].content
        self.assertIn(self.questions[0], prompt)
        self.assertIn(self.questions[4], prompt)
        self.assertNotIn(self.questions[5], prompt)
        self.assertEqual(self.ask(self.questions[6]), "Saved preferences")
