from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

from application.long_term_memory import extract_long_term_memory


class SimpleLongTermMemoryMigrationTests(TransactionTestCase):
    before = [("application", "0016_v3_upgrade")]
    after = [("application", "0017_v3_0_1_upgrade")]

    def setUp(self):
        executor = MigrationExecutor(connection)
        self.addCleanup(self.migrate, executor.loader.graph.leaf_nodes())
        executor.migrate(self.before)
        self.apps = executor.loader.project_state(self.before).apps
        self.folder = self.apps.get_model("application", "ApplicationFolder").objects.create(
            id="memory-upgrade", name="Memory", lft=1, rght=2, tree_id=1, level=0
        )
        self.applications = self.apps.get_model("application", "Application").objects
        self.versions = self.apps.get_model("application", "ApplicationVersion").objects
        self.config = {
            "long_term_enable": True,
            "long_term_model_id": uuid4(),
            "long_term_model_params_setting": {"temperature": 0.2},
            "long_term_trigger_type": "ROUND",
            "long_term_trigger_setting": {"rounds": 5},
        }

    @staticmethod
    def migrate(target):
        return MigrationExecutor(connection).migrate(target)

    def create_application(self, **overrides):
        fields = {"folder": self.folder, "is_publish": True, "type": "SIMPLE", **self.config, **overrides}
        return self.applications.create(**fields)

    def test_backfills_only_the_latest_version_when_draft_and_publish_times_match(self):
        app = self.create_application()
        earlier = self.versions.create(application=app)
        latest = self.versions.create(application=app, name="Published", knowledge_ids=["knowledge"])
        self.applications.filter(pk=app.pk).update(update_time=latest.create_time)
        expected = self.versions.values().get(pk=latest.pk) | self.config

        self.migrate(self.after)

        self.assertEqual(self.versions.values().get(pk=latest.pk), expected)
        earlier.refresh_from_db()
        self.assertFalse(earlier.long_term_enable)

    @patch("application.long_term_memory._run_extract")
    def test_existing_memory_and_seven_rounds_carry_over_to_the_tenth_round(self, extract):
        app = self.create_application()
        self.versions.create(application=app)
        chat = self.apps.get_model("application", "Chat").objects.create(application=app, chat_user_id="user")
        records = self.apps.get_model("application", "ChatRecord").objects

        def add_round(index):
            return records.create(chat_id=chat.pk, index=index, problem_text=f"Question {index}", answer_text="Answer")

        for index in range(1, 8):
            add_round(index)
        memory = self.apps.get_model("application", "ApplicationLongTermMemory").objects.create(
            application=app, chat_user_id="user", memory="Saved preferences"
        )

        upgraded = self.migrate(self.after)
        # 后续通过当前模型读写，需要升级到最新表结构
        self.migrate(MigrationExecutor(connection).loader.graph.leaf_nodes())

        records = upgraded.apps.get_model("application", "ChatRecord").objects
        self.assertEqual(records.filter(chat_id=chat.pk, paragraph_list__isnull=True).count(), 7)
        memory.refresh_from_db()
        self.assertEqual(memory.memory, "Saved preferences")
        for index in range(8, 11):
            record = add_round(index)
            extract_long_term_memory(app.workspace_id, app.pk, chat.chat_user_id, record.pk)
            self.assertEqual(extract.call_count, 1 if index == 10 else 0)
        self.assertEqual(extract.call_args.kwargs["history_limit"], 5)

    def test_existing_paragraph_list_survives_memory_backfill(self):
        app = self.create_application()
        version = self.versions.create(application=app)
        chat = self.apps.get_model("application", "Chat").objects.create(application=app)
        # 模拟已执行独立建列迁移、尚未回填长期记忆的开发库。
        state = MigrationExecutor(connection).loader.project_state(self.after)
        ChatRecord = state.apps.get_model("application", "ChatRecord")
        with connection.schema_editor() as editor:
            editor.add_field(ChatRecord, ChatRecord._meta.get_field("paragraph_list"))
        record = ChatRecord.objects.create(chat_id=chat.pk, index=1, paragraph_list=[{"id": "p1"}])

        self.migrate(self.after)

        record.refresh_from_db()
        self.assertEqual(record.paragraph_list, [{"id": "p1"}])
        self.assertEqual(self.versions.values(*self.config).get(pk=version.pk), self.config)

    def test_preserves_scheduled_trigger_on_upgrade_and_reapplication(self):
        settings = {"schedule_type": "daily", "time": ["12:00"]}
        app = self.create_application(long_term_trigger_type="SCHEDULED", long_term_trigger_setting=settings)
        version = self.versions.create(application=app)

        self.migrate(self.after)
        version.refresh_from_db()
        self.assertTrue(version.long_term_enable)
        self.assertEqual(version.long_term_trigger_type, "SCHEDULED")
        self.assertEqual(version.long_term_trigger_setting, settings)

        self.migrate(self.before)
        self.migrate(self.after)
        version.refresh_from_db()
        self.assertEqual(version.long_term_trigger_setting, settings)

    def test_skips_later_drafts_and_ineligible_applications(self):
        edited = self.create_application()
        published = self.versions.create(application=edited)
        self.applications.filter(pk=edited.pk).update(update_time=published.create_time + timedelta(seconds=1))
        for overrides in ({"is_publish": False}, {"type": "WORK_FLOW"}, {"long_term_enable": False}):
            self.versions.create(application=self.create_application(**overrides))
        self.versions.create(application=self.create_application(), type="WORK_FLOW")
        before = list(self.versions.order_by("pk").values())

        self.migrate(self.after)

        self.assertEqual(list(self.versions.order_by("pk").values()), before)

    def test_any_non_default_field_protects_the_latest_and_older_versions(self):
        for field, value in {**self.config, "long_term_trigger_type": "SCHEDULED"}.items():
            app = self.create_application()
            self.versions.create(application=app)
            self.versions.create(application=app, **{field: value})
        before = list(self.versions.order_by("pk").values())

        self.migrate(self.after)

        self.assertEqual(list(self.versions.order_by("pk").values()), before)
