from importlib import import_module
from unittest.mock import patch
from uuid import uuid4

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.recorder import MigrationRecorder
from django.test import TestCase, TransactionTestCase

from application.models import Application, ApplicationFolder, ApplicationVersion
from application.serializers.application import ApplicationOperateSerializer, ApplicationSerializer
from application.serializers.common import ChatInfo
from common.exception.app_exception import AppApiException
from knowledge.models import Knowledge, KnowledgeFolder
from models_provider.models import Model
from system_manage.models.resource_mapping import ResourceMapping
from users.models import User


class SimpleApplicationKnowledgeTests(TestCase):
    workspace = "simple-knowledge"

    def setUp(self):
        folder = ApplicationFolder.objects.create(id=self.workspace, name="Apps", workspace_id=self.workspace)
        knowledge_folder = KnowledgeFolder.objects.create(id=self.workspace, name="KB", workspace_id=self.workspace)
        model = Model.objects.create(name="embedding", workspace_id=self.workspace)
        self.user = User.objects.create(username="simple-knowledge")
        self.knowledge = [
            Knowledge.objects.create(
                name=f"kb {i}", folder=knowledge_folder, workspace_id=self.workspace, embedding_model=model
            )
            for i in range(3)
        ]
        self.normal, self.skill, self.hidden = [str(knowledge.id) for knowledge in self.knowledge]
        self.application = Application.objects.create(name="Agent", folder=folder, workspace_id=self.workspace)
        self.operate = ApplicationOperateSerializer(
            data={
                "user_id": str(self.user.id),
                "workspace_id": self.workspace,
                "application_id": str(self.application.id),
            }
        )
        visible = [
            {"id": str(k.id), "name": k.name, "type": k.type, "embedding_model_id": str(model.id), "desc": "d"}
            for k in self.knowledge[:2]
        ]
        for target in (
            patch.object(ApplicationOperateSerializer, "list_knowledge", return_value=visible),
            patch("application.serializers.application.schedule_extract_long_term_memory"),
        ):
            target.start()
            self.addCleanup(target.stop)

    def mapped(self):
        mappings = ResourceMapping.objects.filter(source_id=str(self.application.id), target_type="KNOWLEDGE")
        return sorted(mappings.values_list("target_id", flat=True))

    def test_both_kinds_are_saved_apart_and_referenced_together(self):
        detail = self.operate.edit({"knowledge_id_list": [self.normal], "skill_knowledge_ids": [self.skill]})
        self.assertEqual(detail["knowledge_id_list"], [self.normal])
        self.assertEqual(detail["skill_knowledge_ids"], [self.skill])
        self.assertEqual(set(detail["skill_knowledge_list"][0]), {"id", "name", "type", "embedding_model_id"})
        self.assertNotIn("knowledge_ids", detail)
        self.assertEqual(self.mapped(), sorted([self.normal, self.skill]))

        # 未提交的字段保持不变；同一知识库可同时用于两处，移除一处时引用仍在
        detail = self.operate.edit({"knowledge_id_list": [self.normal, self.skill]})
        self.assertEqual(detail["skill_knowledge_ids"], [self.skill])
        detail = self.operate.edit({"skill_knowledge_ids": []})
        self.assertEqual(detail["knowledge_id_list"], [self.normal, self.skill])
        self.assertEqual(self.mapped(), sorted([self.normal, self.skill]))

    def test_hidden_associations_are_kept_and_deleted_ones_dropped(self):
        self.application.skill_knowledge_ids = [self.hidden, str(uuid4()), self.skill]
        self.application.save()
        detail = self.operate.edit({"skill_knowledge_ids": [self.normal]})
        self.assertEqual(detail["skill_knowledge_ids"], [self.normal])
        self.application.refresh_from_db()
        self.assertEqual(self.application.skill_knowledge_ids, [self.hidden, self.normal])

    def test_knowledge_the_user_cannot_use_is_rejected(self):
        for field in ("knowledge_id_list", "skill_knowledge_ids"):
            with self.subTest(field=field), self.assertRaises(AppApiException):
                self.operate.edit({field: [self.hidden]})
        self.application.refresh_from_db()
        self.assertEqual((self.application.knowledge_ids, self.application.skill_knowledge_ids), ([], []))

    def test_publish_snapshots_both_fields_and_debug_reads_the_draft(self):
        self.operate.edit({"knowledge_id_list": [self.normal], "skill_knowledge_ids": [self.skill]})
        self.operate.publish({"publish_name": "v1"})
        version = ApplicationVersion.objects.get(application=self.application)
        self.assertEqual((version.knowledge_ids, version.skill_knowledge_ids), ([self.normal], [self.skill]))

        self.operate.edit({"knowledge_id_list": []})
        for debug, expected in ((True, []), (False, [self.normal])):
            info = ChatInfo(
                str(uuid4()), "user", "ANONYMOUS_USER", "", {}, [], [], str(self.application.id), debug=debug
            )
            info.get_application()
            self.assertEqual(info.knowledge_id_list, expected)

    def test_import_clears_knowledge(self):
        package = {"type": "SIMPLE", "knowledge_ids": [self.normal], "skill_knowledge_ids": [self.skill]}
        imported = ApplicationSerializer.to_application(package, self.workspace, self.user.id, {}, self.workspace)
        self.assertEqual((imported.knowledge_ids, imported.skill_knowledge_ids), ([], []))


class SimpleApplicationKnowledgeMigrationTests(TransactionTestCase):
    before = [("application", "0016_v3_upgrade")]
    after = [("application", "0017_v3_0_1_upgrade")]

    def setUp(self):
        executor = MigrationExecutor(connection)
        self.addCleanup(lambda: MigrationExecutor(connection).migrate(executor.loader.graph.leaf_nodes()))
        executor.migrate(self.before)
        self.apps = executor.loader.project_state(self.before).apps
        self.folder = self.apps.get_model("application", "ApplicationFolder").objects.create(
            id="knowledge-upgrade", name="KB", lft=1, rght=2, tree_id=1, level=0
        )
        self.mapping = self.apps.get_model("system_manage", "ResourceMapping").objects

    def test_backfills_simple_applications_from_the_mapping(self):
        create = self.apps.get_model("application", "Application").objects.create
        simple, unlinked = create(folder=self.folder, type="SIMPLE"), create(folder=self.folder, type="SIMPLE")
        workflow = create(folder=self.folder, type="WORK_FLOW")
        version = self.apps.get_model("application", "ApplicationVersion").objects.create(
            application=simple, knowledge_ids=["published"]
        )
        for source, target in ((simple, "b"), (simple, "a"), (simple, "b"), (workflow, "c")):
            self.mapping.create(
                source_type="APPLICATION", source_id=str(source.id), target_type="KNOWLEDGE", target_id=target
            )

        current = MigrationExecutor(connection).migrate(self.after).apps
        applications = current.get_model("application", "Application").objects
        result = dict(applications.values_list("id", "knowledge_ids"))
        self.assertEqual([result[a.id] for a in (simple, unlinked, workflow)], [["b", "a"], [], []])
        self.assertEqual(applications.get(pk=simple.pk).skill_knowledge_ids, [])
        published = current.get_model("application", "ApplicationVersion").objects.get(pk=version.pk)
        self.assertEqual((published.knowledge_ids, published.skill_knowledge_ids), (["published"], []))

    def apply_legacy_fields(self, migration_name, fields):
        apps = MigrationExecutor(connection).loader.project_state(self.after).apps
        with connection.schema_editor() as editor:
            for model_name, field_name in fields:
                model = apps.get_model("application", model_name)
                editor.add_field(model, model._meta.get_field(field_name))
        recorder = MigrationRecorder(connection)
        recorder.record_applied("application", migration_name)
        self.addCleanup(recorder.record_unapplied, "application", migration_name)

    def test_completion_requires_an_applied_0017(self):
        migration = import_module("application.migrations.0017_v3_0_1_upgrade")
        with self.assertRaisesMessage(RuntimeError, "请直接运行 migrate"):
            migration.complete_legacy_0017()

    def test_same_name_0017_can_be_completed_without_changing_migration_history(self):
        self.apply_legacy_fields("0017_v3_0_1_upgrade", [("ChatRecord", "paragraph_list")])
        simple = self.apps.get_model("application", "Application").objects.create(folder=self.folder, type="SIMPLE")
        self.mapping.create(
            source_type="APPLICATION", source_id=str(simple.id), target_type="KNOWLEDGE", target_id="kb"
        )

        executor = MigrationExecutor(connection)
        self.assertEqual(executor.migration_plan(self.after), [])
        applied = MigrationRecorder(connection).applied_migrations()
        migration = import_module("application.migrations.0017_v3_0_1_upgrade")
        migration.complete_legacy_0017()
        migration.complete_legacy_0017()

        self.assertEqual(MigrationRecorder(connection).applied_migrations(), applied)
        current = executor.loader.project_state(self.after).apps
        upgraded = current.get_model("application", "Application").objects.get(pk=simple.pk)
        self.assertEqual((upgraded.knowledge_ids, upgraded.skill_knowledge_ids), (["kb"], []))

    def test_old_0018_preserves_separate_knowledge_lists(self):
        self.apply_legacy_fields("0017_v3_0_1_upgrade", [("ChatRecord", "paragraph_list")])
        self.apply_legacy_fields(
            "0018_application_skill_knowledge_ids",
            [
                ("Application", "knowledge_ids"),
                ("Application", "skill_knowledge_ids"),
                ("ApplicationVersion", "skill_knowledge_ids"),
            ],
        )
        apps = MigrationExecutor(connection).loader.project_state(self.after).apps
        simple = apps.get_model("application", "Application").objects.create(
            folder_id=self.folder.id, type="SIMPLE", knowledge_ids=[], skill_knowledge_ids=["skill"]
        )
        version = apps.get_model("application", "ApplicationVersion").objects.create(
            application=simple, knowledge_ids=["published"], skill_knowledge_ids=["published-skill"]
        )
        self.mapping.create(
            source_type="APPLICATION", source_id=str(simple.id), target_type="KNOWLEDGE", target_id="skill"
        )

        import_module("application.migrations.0017_v3_0_1_upgrade").complete_legacy_0017()
        MigrationExecutor(connection).migrate(self.after)

        simple.refresh_from_db()
        version.refresh_from_db()
        self.assertEqual((simple.knowledge_ids, simple.skill_knowledge_ids), ([], ["skill"]))
        self.assertEqual((version.knowledge_ids, version.skill_knowledge_ids), (["published"], ["published-skill"]))
        self.assertEqual(MigrationExecutor(connection).migration_plan(self.after), [])
