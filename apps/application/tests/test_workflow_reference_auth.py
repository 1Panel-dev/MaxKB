import pickle
from unittest.mock import patch
from uuid import uuid4

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase

from application.models import Application, ApplicationFolder, ApplicationVersion
from application.serializers.application import (
    ApplicationOperateSerializer,
    ApplicationSerializer,
    ApplicationSerializerModel,
    MKInstance,
    validate_application_bindings,
)
from application.workflow.nodes.ai_chat_node.tools.application import get_application_tools
from common.auth.struct.auth import Auth
from common.database_model_manage.database_model_manage import DatabaseModelManage
from common.exception.app_exception import AppApiException
from knowledge.models import Knowledge, KnowledgeFolder
from models_provider.models import Model
from system_manage.models.resource_mapping import ResourceMapping
from tools.models import Tool, ToolFolder, ToolScope, ToolType, ToolWorkflow
from users.models import User


class ApplicationBindingTests(SimpleTestCase):
    @patch("application.serializers.application.get_authorized_application_ids", return_value=[])
    def test_nested_application_node_checks_single_reference(self, authorized):
        node = {"type": "application-node", "properties": {"node_data": {"application_id": "child"}}}
        loop = {"type": "loop-node", "properties": {"node_data": {"loop_body": {"nodes": [node]}}}}
        with self.assertRaises(AppApiException):
            validate_application_bindings("author", "workspace", {"work_flow": {"nodes": [loop]}})
        authorized.assert_called_once_with("author", "workspace", ["child"])


class ApplicationImportBindingTests(TestCase):
    def setUp(self):
        self.folder = ApplicationFolder.objects.create(id="import", name="Apps", workspace_id="target")
        user = User.objects.create(username="import-test")
        self.serializer = ApplicationSerializer(
            data={"user_id": str(user.id), "workspace_id": self.folder.workspace_id}
        )
        self.enterContext(patch("application.serializers.application.UserResourcePermissionSerializer.auth_resource"))

    def import_workflow(self, nodes, edges):
        parent = Application(name="Parent", type="WORK_FLOW", work_flow={"nodes": nodes, "edges": edges})
        package = MKInstance(ApplicationSerializerModel(parent).data, [], "v2", [])
        upload = SimpleUploadedFile("application.mk", pickle.dumps(package))
        return self.serializer.import_({"file": upload, "folder_id": self.folder.pk}, False)

    def test_import_keeps_child_nodes_as_unavailable_placeholders(self):
        def child(node_id):
            return {
                "id": node_id,
                "type": "application-node",
                "properties": {
                    "stepName": "Child",
                    "status": 200,
                    "node_data": {
                        "application_id": str(uuid4()),
                        "question_reference_address": ["start-node", "question"],
                    },
                },
            }

        nested = {"nodes": [child("nested")], "edges": []}
        loop = {"id": "loop", "type": "loop-node", "properties": {"node_data": {"loop_body": nested}}}
        edges = [{"sourceNodeId": "direct", "targetNodeId": "loop"}]
        result = self.import_workflow([child("direct"), loop], edges)

        imported = Application.objects.get(workspace_id=self.folder.workspace_id)
        self.assertEqual(result["work_flow"], imported.work_flow)
        self.assertEqual(imported.work_flow["edges"], edges)
        direct, loop = imported.work_flow["nodes"]
        nested = loop["properties"]["node_data"]["loop_body"]["nodes"][0]
        for node, node_id in ((direct, "direct"), (nested, "nested")):
            self.assertEqual(node["id"], node_id)
            self.assertEqual(node["type"], "application-node")
            properties = node["properties"]
            self.assertEqual(properties["stepName"], "Child")
            self.assertEqual(properties["status"], 500)
            self.assertFalse(properties["node_data"].get("application_id"))
            self.assertEqual(properties["node_data"]["question_reference_address"], ["start-node", "question"])

    def test_import_still_checks_ai_chat_application_bindings(self):
        agent = {"type": "ai-chat-node", "properties": {"node_data": {"application_ids": [str(uuid4())]}}}
        with self.assertRaises(AppApiException) as caught:
            self.import_workflow([agent], [])
        self.assertEqual(caught.exception.code, 403)
        self.assertFalse(Application.objects.filter(workspace_id=self.folder.workspace_id).exists())


class ApplicationWorkflowToolBindingTests(TestCase):
    def setUp(self):
        user = User.objects.create(username="workflow-editor")
        folder = ApplicationFolder.objects.create(id="team", name="Apps", workspace_id="team")
        self.app = Application.objects.create(name="Agent", type="WORK_FLOW", workspace_id="team", folder=folder)
        self.tool_folder = ToolFolder.objects.create(id="team", name="Tools", workspace_id="team")
        self.actor = {"user_id": str(user.id), "workspace_id": "team"}
        self.operate = ApplicationOperateSerializer(data={**self.actor, "application_id": str(self.app.id)})
        self.auth = self.enterContext(
            patch("common.utils.workflow_reference.get_auth", return_value=Auth({"WORKSPACE_MANAGE:w:team"}, {}))
        )
        self.enterContext(patch.object(self.operate, "list_knowledge", return_value=[]))
        self.enterContext(patch("application.serializers.application.schedule_extract_long_term_memory.delay"))

    def tool_id(self, tool_type, *, shared=False):
        tool = Tool.objects.create(
            name=tool_type,
            tool_type=tool_type,
            folder=self.tool_folder,
            workspace_id="None" if shared else "team",
            scope=ToolScope.SHARED if shared else ToolScope.WORKSPACE,
        )
        return str(tool.id)

    @staticmethod
    def graph(**data):
        agent = {"id": "agent", "type": "ai-chat-node", "properties": {"node_data": data}}
        return {"nodes": [agent], "edges": []}

    def tool_bindings(self):
        return {
            "tool_ids": [self.tool_id(ToolType.CUSTOM)],
            "mcp_tool_ids": [self.tool_id(ToolType.MCP)],
            "skill_tool_ids": [self.tool_id(ToolType.SKILL)],
        }

    def child_id(self):
        child = Application.objects.create(name="Child", workspace_id="team", folder=self.app.folder, is_publish=True)
        return str(child.pk)

    def all_skill_bindings(self):
        folder = KnowledgeFolder.objects.create(id="team", name="Knowledge", workspace_id="team")
        model = Model.objects.create(name="embedding", workspace_id="team")
        kb = Knowledge.objects.create(name="KB", workspace_id="team", folder=folder, embedding_model=model)
        self.operate.list_knowledge.return_value = [
            {"id": str(kb.id), "name": kb.name, "type": kb.type, "embedding_model_id": str(model.id)}
        ]
        return {**self.tool_bindings(), "application_ids": [self.child_id()], "skill_knowledge_ids": [str(kb.id)]}

    def assert_skill_mappings(self, bindings):
        mappings = ResourceMapping.objects.filter(source_id=self.app.pk)
        self.assertCountEqual(
            mappings.values_list("target_type", "target_id"),
            [
                ("TOOL", bindings["tool_ids"][0]),
                ("TOOL", bindings["mcp_tool_ids"][0]),
                ("TOOL", bindings["skill_tool_ids"][0]),
                ("APPLICATION", bindings["application_ids"][0]),
                ("KNOWLEDGE", bindings["skill_knowledge_ids"][0]),
            ],
        )

    def assert_edit_denied(self, **changes):
        with self.assertRaises(AppApiException) as error:
            self.operate.edit(changes)
        self.assertEqual(error.exception.code, 403)

    def test_open_and_resave_v2_draft_with_missing_mcp_and_skills(self):
        tool = self.tool_id(ToolType.CUSTOM)
        mcp = self.tool_id(ToolType.MCP)
        skill = self.tool_id(ToolType.SKILL)
        shared = self.tool_id(ToolType.SKILL, shared=True)
        revoked = self.tool_id(ToolType.SKILL, shared=True)
        self.enterContext(
            patch.dict(DatabaseModelManage.model_dict, {"get_authorized_tool": lambda qs, ws: qs.filter(id=shared)})
        )
        original = self.graph(
            mcp_tool_ids=[str(uuid4()), mcp], skill_tool_ids=[shared, revoked, str(uuid4()), skill], tool_ids=[tool]
        )
        Application.objects.filter(pk=self.app.pk).update(work_flow=original)

        draft = self.operate.one()["work_flow"]
        self.app.refresh_from_db()
        self.assertEqual(self.app.work_flow, original)
        self.operate.edit({"work_flow": draft})

        self.app.refresh_from_db()
        self.assertEqual(
            self.app.work_flow, self.graph(mcp_tool_ids=[mcp], skill_tool_ids=[shared, skill], tool_ids=[tool])
        )
        mappings = ResourceMapping.objects.filter(source_id=self.app.pk, target_type="TOOL")
        self.assertCountEqual(mappings.values_list("target_id", flat=True), [tool, mcp, skill, shared])

    def test_nested_legacy_mcp_id_does_not_block_saving_custom_servers(self):
        self.enterContext(patch.dict(DatabaseModelManage.model_dict, {"get_authorized_tool": None}))
        skill = self.tool_id(ToolType.SKILL)
        servers = '{"custom": {}}'
        body = self.graph(
            mcp_tool_id=str(uuid4()), mcp_source="custom", mcp_servers=servers, skill_tool_ids=["", skill, None]
        )
        loop = {"id": "loop", "type": "loop-node", "properties": {"node_data": {"loop_body": body}}}
        Application.objects.filter(pk=self.app.pk).update(work_flow={"nodes": [loop]})

        self.operate.edit({"work_flow": self.operate.one()["work_flow"]})

        self.app.refresh_from_db()
        saved = self.app.work_flow["nodes"][0]["properties"]["node_data"]["loop_body"]
        self.assertEqual(saved, self.graph(mcp_source="custom", mcp_servers=servers, skill_tool_ids=[skill]))

    def test_new_unauthorized_mcp_and_skill_bindings_are_rejected(self):
        for field in ("mcp_tool_ids", "skill_tool_ids"):
            with self.subTest(field=field):
                self.assert_edit_denied(work_flow=self.graph(**{field: [str(uuid4())]}))
        self.app.refresh_from_db()
        self.assertEqual(self.app.work_flow, {})

    def test_editor_can_resave_ai_chat_skills_without_tool_or_child_access(self):
        bindings = self.all_skill_bindings()
        original = self.graph(**bindings)
        Application.objects.filter(pk=self.app.pk).update(work_flow=original)
        self.auth.return_value = Auth({"USER:w:team"}, {})

        draft = self.operate.one()["work_flow"]
        self.assertEqual(draft, original)
        self.operate.edit({"work_flow": draft})
        draft["nodes"][0]["properties"]["node_data"]["prompt"] = "Updated prompt"
        self.operate.edit({"work_flow": draft})

        self.app.refresh_from_db()
        self.assertEqual(self.app.work_flow, draft)
        self.assert_skill_mappings(bindings)

    def test_editor_can_keep_and_remove_simple_agent_skills_without_tool_or_child_access(self):
        bindings = self.all_skill_bindings()
        Application.objects.filter(pk=self.app.pk).update(type="SIMPLE", **bindings)
        self.auth.return_value = Auth({"USER:w:team"}, {})

        detail = self.operate.one()
        self.assertEqual({key: detail[key] for key in bindings}, bindings)
        self.operate.edit({**bindings, "dialogue_number": 3})
        self.app.refresh_from_db()
        self.assertEqual(self.app.dialogue_number, 3)
        self.assertEqual({key: getattr(self.app, key) for key in bindings}, bindings)
        self.assert_skill_mappings(bindings)

        self.operate.edit({"tool_ids": [], "application_ids": []})
        mappings = ResourceMapping.objects.filter(source_id=self.app.pk, target_type="TOOL")
        self.assertCountEqual(
            mappings.values_list("target_id", flat=True), bindings["mcp_tool_ids"] + bindings["skill_tool_ids"]
        )
        self.assertFalse(ResourceMapping.objects.filter(source_id=self.app.pk, target_type="APPLICATION").exists())
        self.assert_edit_denied(tool_ids=bindings["tool_ids"])
        self.assert_edit_denied(application_ids=bindings["application_ids"])

    def test_simple_agent_cannot_swap_or_replace_unreadable_tools(self):
        bindings = self.tool_bindings()
        Application.objects.filter(pk=self.app.pk).update(type="SIMPLE", **bindings)
        self.auth.return_value = Auth({"USER:w:team"}, {})
        self.assert_edit_denied(tool_ids=bindings["skill_tool_ids"])
        self.assert_edit_denied(mcp_tool_ids=[self.tool_id(ToolType.MCP)])
        self.app.refresh_from_db()
        self.assertEqual({key: getattr(self.app, key) for key in bindings}, bindings)

    def test_simple_agent_creation_requires_personal_access_to_tools_and_children(self):
        self.auth.return_value = Auth({"USER:w:team"}, {})
        create = ApplicationSerializer(data=self.actor)
        payload = {
            "name": "New agent",
            "type": "SIMPLE",
            "desc": "Test agent",
            "prologue": "Hello",
            "folder_id": self.app.folder_id,
            "dialogue_number": 1,
            "knowledge_id_list": [],
            "knowledge_setting": self.app.knowledge_setting,
            "model_setting": self.app.model_setting,
            "problem_optimization": False,
        }
        for field, ids in {**self.tool_bindings(), "application_ids": [self.child_id()]}.items():
            with self.subTest(field=field):
                with self.assertRaises(AppApiException) as error:
                    create.insert_simple({**payload, field: ids})
                self.assertEqual(error.exception.code, 403)
        self.assertFalse(Application.objects.filter(name="New agent").exists())

    def test_adding_a_child_only_checks_personal_access_to_the_new_child(self):
        hidden, added = self.child_id(), self.child_id()
        Application.objects.filter(pk=self.app.pk).update(type="SIMPLE", application_ids=[hidden])
        self.auth.return_value = Auth({"USER:w:team"}, {})
        self.assert_edit_denied(application_ids=[added])
        self.assert_edit_denied(application_ids=[hidden, hidden])
        with patch("application.serializers.application.get_authorized_application_ids", return_value=[added]) as check:
            self.operate.edit({"application_ids": [added, hidden]})
        check.assert_called_once_with(self.actor["user_id"], "team", [added])
        self.app.refresh_from_db()
        self.assertEqual(self.app.application_ids, [added, hidden])

    def test_retained_child_cannot_be_copied_or_replaced_without_access(self):
        child = self.child_id()
        original = self.graph(application_ids=[child])
        Application.objects.filter(pk=self.app.pk).update(work_flow=original)
        self.auth.return_value = Auth({"USER:w:team"}, {})
        copied = self.graph(application_ids=[child])
        copied["nodes"].append({**original["nodes"][0], "id": "other"})
        self.assert_edit_denied(work_flow=copied)
        self.assert_edit_denied(work_flow=self.graph(application_ids=[self.child_id()]))
        self.app.refresh_from_db()
        self.assertEqual(self.app.work_flow, original)

    def test_nested_child_can_only_be_retained_in_the_same_loop(self):
        body = self.graph(application_ids=[self.child_id()])
        loop = {"id": "loop", "type": "loop-node", "properties": {"node_data": {"loop_body": body}}}
        Application.objects.filter(pk=self.app.pk).update(work_flow={"nodes": [loop]})
        self.auth.return_value = Auth({"USER:w:team"}, {})
        self.operate.edit({"work_flow": {"nodes": [loop]}})
        self.assert_edit_denied(work_flow={"nodes": [{**loop, "id": "other"}]})

    def test_standalone_application_node_still_requires_personal_access(self):
        node = {
            "id": "child",
            "type": "application-node",
            "properties": {"node_data": {"application_id": self.child_id()}},
        }
        Application.objects.filter(pk=self.app.pk).update(work_flow={"nodes": [node]})
        self.auth.return_value = Auth({"USER:w:team"}, {})
        self.assert_edit_denied(work_flow={"nodes": [node]})

    def test_saving_a_child_binding_does_not_grant_first_publish_or_runtime_access(self):
        child = self.child_id()
        original = self.graph(application_ids=[child])
        Application.objects.filter(pk=self.app.pk).update(work_flow=original)
        self.auth.return_value = Auth({"USER:w:team"}, {})
        self.operate.edit({"work_flow": original})
        with self.assertRaises(AppApiException) as error:
            self.operate.publish({"publish_name": "v1"})
        self.assertEqual(error.exception.code, 403)
        with self.assertRaises(AppApiException) as error:
            get_application_tools(
                "APPLICATION", str(self.app.pk), [child], "team", {"workflow_user_id": self.actor["user_id"]}, None
            )
        self.assertEqual(error.exception.code, 403)

    def publish_as_owner(self):
        owner = User.objects.create(username="owner")
        operate = ApplicationOperateSerializer(
            data={**self.actor, "user_id": str(owner.pk), "application_id": str(self.app.pk)}
        )
        with patch.object(operate, "list_knowledge", return_value=[]):
            operate.publish({"publish_name": "v1"})
        self.auth.return_value = Auth({"USER:w:team"}, {})

    def test_republish_keeps_the_same_ai_chat_child_but_not_a_moved_binding(self):
        child = self.child_id()
        graph = self.graph(application_ids=[child], prompt="Hello", dialogue_number=1, model_id_type="default")
        graph["nodes"][0].update(x=1, y=1)
        graph["nodes"][0]["properties"]["stepName"] = "Agent"
        graph["nodes"].append(
            {"id": "start-node", "type": "start-node", "x": 0, "y": 0, "properties": {"stepName": "Start"}}
        )
        Application.objects.filter(pk=self.app.pk).update(work_flow=graph)
        self.publish_as_owner()

        graph["nodes"][0]["properties"]["node_data"]["prompt"] = "Updated"
        self.operate.edit({"work_flow": graph})
        self.operate.publish({"publish_name": "v2"})
        version = ApplicationVersion.objects.get(application=self.app, name="v2")
        self.assertEqual(str(version.publish_user_id), self.actor["user_id"])
        self.assertEqual(version.work_flow, graph)

        # 其他编辑者已保存移动后的草稿，发布时仍需对照上一发布版本。
        graph["nodes"][0]["id"] = "another"
        Application.objects.filter(pk=self.app.pk).update(work_flow=graph)
        with self.assertRaises(AppApiException) as error:
            self.operate.publish({"publish_name": "v3"})
        self.assertEqual(error.exception.code, 403)
        self.assertEqual(ApplicationVersion.objects.filter(application=self.app).count(), 2)

    def test_simple_republish_checks_added_child_and_workspace_of_retained_child(self):
        existing, added = self.child_id(), self.child_id()
        Application.objects.filter(pk=self.app.pk).update(type="SIMPLE", application_ids=[existing])
        self.publish_as_owner()
        self.operate.edit({"application_ids": [existing], "dialogue_number": 3})
        self.operate.publish({"publish_name": "v2"})
        version = ApplicationVersion.objects.get(application=self.app, name="v2")
        self.assertEqual(version.application_ids, [existing])
        self.assertEqual(version.dialogue_number, 3)

        Application.objects.filter(pk=self.app.pk).update(application_ids=[existing, added])
        with self.assertRaises(AppApiException) as error:
            self.operate.publish({"publish_name": "v3"})
        self.assertEqual(error.exception.code, 403)
        with patch("application.serializers.application.get_authorized_application_ids", return_value=[added]) as check:
            self.operate.publish({"publish_name": "v3"})
        check.assert_called_once_with(self.actor["user_id"], "team", [added])
        Application.objects.filter(pk=existing).update(workspace_id="other")
        with self.assertRaises(AppApiException) as error:
            self.operate.publish({"publish_name": "v4"})
        self.assertEqual(error.exception.code, 403)
        self.assertEqual(ApplicationVersion.objects.filter(application=self.app).count(), 3)

    def test_retained_child_must_still_exist_in_the_workspace(self):
        child = self.child_id()
        Application.objects.filter(pk=child).update(workspace_id="other")
        for unavailable in (child, str(uuid4())):
            with self.subTest(child=unavailable):
                original = self.graph(application_ids=[unavailable])
                Application.objects.filter(pk=self.app.pk).update(work_flow=original)
                self.assert_edit_denied(work_flow=original)

    def test_adding_an_authorized_tool_does_not_require_access_to_a_retained_tool(self):
        hidden = self.tool_id(ToolType.CUSTOM)
        added = self.tool_id(ToolType.CUSTOM)
        Application.objects.filter(pk=self.app.pk).update(work_flow=self.graph(tool_ids=[hidden]))
        draft = self.graph(tool_ids=[added, hidden])

        with patch("application.serializers.application.get_authorized_tool_ids", return_value=[added]) as authorize:
            self.operate.edit({"work_flow": draft})
        authorize.assert_called_once_with(self.actor["user_id"], "team", [added])
        self.app.refresh_from_db()
        self.assertEqual(self.app.work_flow, draft)

    def test_existing_tool_cannot_be_rebound_to_a_different_node_or_field(self):
        tool = self.tool_id(ToolType.CUSTOM)
        original = self.graph(tool_ids=[tool])
        Application.objects.filter(pk=self.app.pk).update(work_flow=original)
        self.auth.return_value = Auth({"USER:w:team"}, {})
        copied = self.graph(tool_ids=[tool])
        copied["nodes"].append({**original["nodes"][0], "id": "other"})

        self.assert_edit_denied(work_flow=copied)
        self.assert_edit_denied(work_flow=self.graph(tool_ids=[tool, tool]))
        self.assert_edit_denied(work_flow=self.graph(skill_tool_ids=[tool]))
        self.assert_edit_denied(work_flow=self.graph(tool_ids=[self.tool_id(ToolType.CUSTOM)]))
        self.app.refresh_from_db()
        self.assertEqual(self.app.work_flow, original)

    def test_legacy_mcp_binding_can_be_normalized_only_in_the_same_loop(self):
        def loop(node_id, body):
            return {"nodes": [{"id": node_id, "type": "loop-node", "properties": {"node_data": {"loop_body": body}}}]}

        mcp = self.tool_id(ToolType.MCP)
        original = loop("loop", self.graph(mcp_tool_id=mcp))
        Application.objects.filter(pk=self.app.pk).update(work_flow=original)
        self.auth.return_value = Auth({"USER:w:team"}, {})
        normalized = self.graph(mcp_tool_ids=[mcp])
        self.operate.edit({"work_flow": loop("loop", normalized)})
        self.assert_edit_denied(work_flow=loop("other", normalized))

    def test_retained_tool_still_requires_workspace_access(self):
        shared = self.tool_id(ToolType.SKILL, shared=True)
        original = self.graph(skill_tool_ids=[shared])
        Application.objects.filter(pk=self.app.pk).update(work_flow=original)
        with patch.dict(DatabaseModelManage.model_dict, {"get_authorized_tool": lambda qs, ws: qs.none()}):
            self.assert_edit_denied(work_flow=original)
        self.app.refresh_from_db()
        self.assertEqual(self.app.work_flow, original)


class ToolBindingTests(SimpleTestCase):
    @patch("common.utils.workflow_reference.get_authorized_tool_ids", return_value=["shared"])
    def test_batch_requires_every_reference(self, authorized):
        from common.utils.workflow_reference import require_workflow_tools

        with self.assertRaises(AppApiException):
            require_workflow_tools(["shared", "restricted"], "actor", "workspace")
        authorized.assert_called_once_with("actor", "workspace", ["shared", "restricted"])


class McpBindingTests(SimpleTestCase):
    @patch(
        "application.workflow.nodes.ai_chat_node.tools.mcp.require_workflow_tools",
        side_effect=AppApiException(403, "denied"),
    )
    def test_resolving_mcp_config_requires_the_workflow_actor(self, authorize):
        from application.workflow.nodes.ai_chat_node.tools.mcp import get_referenced_mcp_tools

        with self.assertRaises(AppApiException):
            get_referenced_mcp_tools(["tool"], {"workflow_user_id": "actor", "workspace_id": "team"})
        authorize.assert_called_once_with(["tool"], "actor", "team")


class DatasourceAuthorizationTests(SimpleTestCase):
    @patch("knowledge.serializers.knowledge_workflow.get_node_class")
    @patch("knowledge.serializers.knowledge_workflow.Knowledge.objects.filter")
    def test_only_the_builtin_form_method_is_dispatched(self, knowledge, get_node):
        from knowledge.serializers.knowledge_workflow import KnowledgeWorkflowSerializer

        knowledge.return_value.values_list.return_value.first.return_value = "team"
        identifier = "00000000-0000-0000-0000-000000000001"
        data = {
            "knowledge_id": identifier,
            "user_id": identifier,
            "type": "local",
            "id": "data-source-local-node",
            "params": {},
        }
        with self.assertRaises(AppApiException):
            KnowledgeWorkflowSerializer.Datasource(data={**data, "function_name": "other"}).action()
        get_node.assert_not_called()
        KnowledgeWorkflowSerializer.Datasource(data={**data, "function_name": "get_form_list"}).action()
        get_node.return_value.get_form_list.assert_called_once_with()


class WorkflowExportScopeTests(TestCase):
    def test_export_checks_each_workspace_before_loading_nested_contents(self):
        from common.utils.workflow_reference import get_exportable_tools

        user = User.objects.create(username="export-test", role="ADMIN")
        folder, _ = ToolFolder.objects.get_or_create(id="default", defaults={"name": "default"})
        local = Tool.objects.create(name="local", folder=folder, workspace_id="alpha", tool_type=ToolType.WORKFLOW)
        shared = Tool.objects.create(name="shared", folder=folder, workspace_id="None", scope=ToolScope.SHARED)
        foreign = Tool.objects.create(name="foreign", folder=folder, workspace_id="bravo")
        with patch("common.utils.workflow_reference.get_auth", return_value=Auth({"ADMIN"}, {})):
            result = get_exportable_tools({"tool_ids": [str(local.id), str(shared.id)]}, "alpha", user.id)
            self.assertEqual([item.id for item in result], [local.id])
            ToolWorkflow.objects.create(
                tool=local,
                workspace_id="alpha",
                work_flow={
                    "nodes": [{"type": "tool-lib-node", "properties": {"node_data": {"tool_lib_id": str(foreign.id)}}}]
                },
            )
            with self.assertRaises(AppApiException):
                get_exportable_tools({"tool_ids": [str(local.id)]}, "alpha", user.id)
