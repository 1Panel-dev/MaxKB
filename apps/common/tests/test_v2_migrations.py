"""Verify upgrades from v2 and v3.0.0 and preserve representative user data."""

from copy import deepcopy

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.recorder import MigrationRecorder
from django.test import TransactionTestCase

V2_BRANCH_MIGRATIONS = [
    ("knowledge", "0010_publicfileaccess"),
    ("knowledge", "0011_knowledgeworkflow_default_model_setting_and_more"),
    ("application", "0015_application_default_model_setting_and_more"),
]
V2_LATEST = [
    ("knowledge", "0011_knowledgeworkflow_default_model_setting_and_more"),
    ("application", "0015_application_default_model_setting_and_more"),
    ("users", "0001_initial"),
    ("system_manage", "0005_resourcemapping"),
    ("models_provider", "0001_initial"),
    ("tools", "0008_toolworkflow_default_model_setting_and_more"),
    ("portal", None),
]
V3_0_0 = [
    ("application", "0016_v3_upgrade"),
    ("knowledge", "0012_v3_upgrade"),
    ("models_provider", "0002_rename_wenxin_provider_to_qianfan"),
    ("portal", "0001_initial"),
    ("tools", "0009_toolworkflowversion_publish_desc"),
    ("users", "0002_v3_upgrade"),
    ("system_manage", "0006_v3_upgrade"),
]


class V2MigrationUpgradeTests(TransactionTestCase):
    def setUp(self):
        executor = MigrationExecutor(connection)
        self.latest = executor.loader.graph.leaf_nodes()
        self.addCleanup(self.restore_latest)
        executor.migrate(V2_LATEST)
        self.v2_state = executor.loader.project_state([key for key in V2_LATEST if key[1] is not None])

    def restore_latest(self):
        MigrationExecutor(connection).migrate(self.latest)

    def test_application_v3_entry_adds_api_key_remark_and_preserves_existing_key(self):
        apps = self.v2_state.apps
        folder = apps.get_model("application", "ApplicationFolder").objects.create(
            id="api-key-upgrade", name="v2 folder", lft=1, rght=2, tree_id=1, level=0
        )
        application = apps.get_model("application", "Application").objects.create(folder=folder)
        key = apps.get_model("application", "ApplicationApiKey").objects.create(
            application=application,
            secret_key="migration-test-key",
            is_active=False,
            allow_cross_domain=True,
            cross_domain_list=["example.test"],
            is_permanent=False,
        )
        target = [("application", "0016_v3_upgrade")]
        executor = MigrationExecutor(connection)
        executor.migrate(target)
        current = executor.loader.project_state(target).apps
        upgraded = current.get_model("application", "ApplicationApiKey").objects.get(pk=key.pk)
        self.assertEqual(upgraded.remark, "")
        for field in (
            "application_id",
            "secret_key",
            "is_active",
            "allow_cross_domain",
            "cross_domain_list",
            "is_permanent",
            "expire_time",
        ):
            self.assertEqual(getattr(upgraded, field), getattr(key, field))
        upgraded.remark = "saved after upgrade"
        upgraded.save(update_fields=["remark"])
        executor = MigrationExecutor(connection)
        self.assertEqual(executor.migration_plan(target), [])
        executor.migrate(target)
        upgraded.refresh_from_db()
        self.assertEqual(upgraded.remark, "saved after upgrade")

    def test_application_v3_entry_adds_api_key_switch_and_preserves_existing_access_token(self):
        apps = self.v2_state.apps
        folder = apps.get_model("application", "ApplicationFolder").objects.create(
            id="access-token-upgrade", name="v2 folder", lft=1, rght=2, tree_id=1, level=0
        )
        application = apps.get_model("application", "Application").objects.create(folder=folder)
        token = apps.get_model("application", "ApplicationAccessToken").objects.create(
            application=application,
            access_token="migration-test-access-token",
            is_active=False,
            access_num=23,
            white_active=True,
            white_list=["example.test"],
            language="en-US",
        )
        target = [("application", "0016_v3_upgrade")]
        executor = MigrationExecutor(connection)
        executor.migrate(target)
        current = executor.loader.project_state(target).apps
        upgraded = current.get_model("application", "ApplicationAccessToken").objects.get(pk=token.pk)
        with connection.cursor() as cursor:
            columns = connection.introspection.get_table_description(cursor, upgraded._meta.db_table)
            self.assertNotIn("language", {column.name for column in columns})
        self.assertFalse(upgraded.enable_api_key)
        for field in ("application_id", "access_token", "is_active", "access_num", "white_active", "white_list"):
            self.assertEqual(getattr(upgraded, field), getattr(token, field))

        upgraded.enable_api_key = True
        upgraded.save(update_fields=["enable_api_key"])
        executor = MigrationExecutor(connection)
        self.assertEqual(executor.migration_plan(target), [])
        executor.migrate(target)
        upgraded.refresh_from_db()
        self.assertTrue(upgraded.enable_api_key)

    def test_application_v3_entry_converts_visibility_in_applications_and_versions(self):
        def workflow(condition):
            conditions = [condition, {"field": ["other-node", "answer"]}]
            fields = [{"visibility_rules": {"conditions": conditions}}]
            return {"nodes": [{"id": "base-node", "properties": {"user_input_field_list": fields}}]}

        apps = self.v2_state.apps
        folder = apps.get_model("application", "ApplicationFolder").objects.create(
            id="visibility-upgrade", name="v2 folder", lft=1, rght=2, tree_id=1, level=0
        )
        application = apps.get_model("application", "Application").objects.create(
            folder=folder, work_flow=workflow({"field": ["global", "draft"]})
        )
        version = apps.get_model("application", "ApplicationVersion").objects.create(
            application=application, work_flow=workflow({"field": ["global", "published"]})
        )
        target = [("application", "0016_v3_upgrade")]
        executor = MigrationExecutor(connection)
        executor.migrate(target)
        current = executor.loader.project_state(target).apps
        for model_name, pk, field in (
            ("Application", application.pk, "draft"),
            ("ApplicationVersion", version.pk, "published"),
        ):
            with self.subTest(model=model_name):
                upgraded = current.get_model("application", model_name).objects.get(pk=pk)
                self.assertEqual(upgraded.work_flow, workflow({"field": ["base-node", field], "self": True}))

    def test_system_manage_v3_entry_adds_optional_language_to_existing_chat_users(self):
        user = self.v2_state.apps.get_model("system_manage", "ChatUser").objects.create(
            username="language-upgrade", nick_name="Language upgrade", password="migration-test"
        )
        target = [("system_manage", "0006_v3_upgrade")]
        executor = MigrationExecutor(connection)
        executor.migrate(target)
        current = executor.loader.project_state(target).apps
        upgraded = current.get_model("system_manage", "ChatUser").objects.get(pk=user.pk)
        self.assertIsNone(upgraded.language)
        self.assertEqual(upgraded.username, user.username)

        upgraded.language = "zh-CN"
        upgraded.save(update_fields=["language"])
        executor = MigrationExecutor(connection)
        self.assertEqual(executor.migration_plan(target), [])
        executor.migrate(target)
        upgraded.refresh_from_db()
        self.assertEqual(upgraded.language, "zh-CN")

    def test_portal_initial_migration_includes_mcp_switch_and_preserves_configuration(self):
        target = [("portal", "0001_initial")]
        executor = MigrationExecutor(connection)
        executor.migrate(target)
        current = executor.loader.project_state(target).apps
        Portal = current.get_model("portal", "Portal")
        portal = Portal.objects.get(pk="019fca92-0371-7a03-a7bb-445ebeb1314c")
        self.assertTrue(portal.enable_agent_mcp_service)
        self.assertEqual(portal.logo, "./favicon.ico")

        portal.enable_agent_mcp_service = False
        portal.name = "custom portal"
        portal.logo = "/custom-logo.svg"
        portal.save(update_fields=["enable_agent_mcp_service", "name", "logo"])
        executor = MigrationExecutor(connection)
        self.assertEqual(executor.migration_plan(target), [])
        executor.migrate(target)
        portal.refresh_from_db()
        self.assertFalse(portal.enable_agent_mcp_service)
        self.assertEqual(portal.name, "custom portal")
        self.assertEqual(portal.logo, "/custom-logo.svg")
        self.assertEqual(Portal.objects.count(), 1)

    def test_upgrade_preserves_public_access_and_all_default_model_settings(self):
        apps = self.v2_state.apps
        access = apps.get_model("knowledge", "PublicFileAccess").objects.create(
            source_type="KNOWLEDGE", source_id="old-kb"
        )
        apps.get_model("application", "ApplicationFolder").objects.get_or_create(
            id="default", defaults={"name": "v2 folder", "lft": 1, "rght": 2, "tree_id": 1, "level": 0}
        )
        saved = []
        for app_label, model_name in (
            ("application", "Application"),
            ("application", "ApplicationVersion"),
            ("knowledge", "KnowledgeWorkflow"),
            ("knowledge", "KnowledgeWorkflowVersion"),
        ):
            model = apps.get_model(app_label, model_name)
            values = {"default_model_setting": {"model_id": "v2-model", "params": {"temperature": 0.25}}}
            # Knowledge references permit orphaned imported resources in v2.
            for field in model._meta.local_fields:
                if field.is_relation and not field.null:
                    values[field.attname] = (
                        "00000000-0000-0000-0000-000000000001" if field.name != "folder" else "default"
                    )
            if model_name == "ApplicationVersion":
                values["application_id"] = saved[0][2]
            obj = model.objects.create(**values)
            saved.append((app_label, model_name, obj.pk, deepcopy(values["default_model_setting"])))

        chat = apps.get_model("application", "Chat").objects.create(
            application_id=saved[0][2], chat_user_id="v2-chat-user", abstract="历史对话"
        )
        record = apps.get_model("application", "ChatRecord").objects.create(
            chat_id=chat.pk, problem_text="旧问题", answer_text="旧答案", index=1, message_tokens=12, answer_tokens=23
        )
        anonymous_chat = apps.get_model("application", "Chat").objects.create(application_id=saved[0][2])
        apps.get_model("application", "ChatRecord").objects.create(
            chat_id=anonymous_chat.pk, index=1, message_tokens=3, answer_tokens=4
        )
        embedding = apps.get_model("knowledge", "Embedding").objects.create(
            id="v2-vector",
            source_id="v2-paragraph",
            embedding="[0.1,0.2,0.3]",
            document_id="00000000-0000-0000-0000-000000000001",
            knowledge_id="00000000-0000-0000-0000-000000000001",
            paragraph_id="00000000-0000-0000-0000-000000000001",
            meta={"v2": True},
        )
        executor = MigrationExecutor(connection)
        executor.migrate(self.latest)
        current = executor.loader.project_state(self.latest).apps
        self.assertEqual(
            current.get_model("knowledge", "PublicFileAccess").objects.get(pk=access.pk).source_id, "old-kb"
        )
        for app_label, model_name, pk, value in saved:
            self.assertEqual(current.get_model(app_label, model_name).objects.get(pk=pk).default_model_setting, value)
        record = current.get_model("application", "ChatRecord").objects.get(pk=record.pk)
        self.assertEqual((record.problem_text, record.answer_text), ("旧问题", "旧答案"))
        quota = current.get_model("system_manage", "ChatUserTokenQuota").objects.get(user_id="v2-chat-user")
        self.assertEqual((quota.used_tokens, quota.total_tokens), (35, 35))
        self.assertFalse(
            current.get_model("system_manage", "ChatUserTokenQuota").objects.filter(user_id="None").exists()
        )
        embedding = current.get_model("knowledge", "Embedding").objects.get(pk=embedding.pk)
        self.assertEqual(embedding.embedding, "[0.1,0.2,0.3]")
        self.assertEqual(embedding.meta, {"v2": True})
        with connection.cursor() as cursor:
            for table, expected in (
                ("file", "storage_type"),
                ("application_chat", "execute_type"),
                ("application_chat_record", "messages"),
            ):
                columns = connection.introspection.get_table_description(cursor, table)
                self.assertIn(expected, {column.name for column in columns})
        applied = MigrationRecorder(connection).applied_migrations()
        self.assertTrue(set(V2_BRANCH_MIGRATIONS).issubset(applied))
        self.assertTrue(set(V3_0_0).issubset(applied))
        executor = MigrationExecutor(connection)
        self.assertEqual(executor.migration_plan(self.latest), [])
        executor.migrate(self.latest)

    def test_v3_0_0_to_v3_1_0_records_one_migration_per_changed_app(self):
        MigrationExecutor(connection).migrate(V3_0_0)
        recorder = MigrationRecorder(connection)
        before = set(recorder.applied_migrations())
        targets = [
            ("application", "0017_v3_1_0_upgrade"),
            ("knowledge", "0013_v3_1_0_upgrade"),
            ("portal", "0002_v3_1_0_upgrade"),
        ]

        MigrationExecutor(connection).migrate(targets)

        self.assertEqual(set(recorder.applied_migrations()) - before, set(targets))
        self.assertEqual(MigrationExecutor(connection).migration_plan(targets), [])

    def test_older_v2_database_without_default_model_migrations(self):
        targets = [
            ("knowledge", "0010_publicfileaccess"),
            ("application", "0014_applicationversion_knowledge_ids"),
            *V2_LATEST[2:],
        ]
        executor = MigrationExecutor(connection)
        executor.migrate(targets)
        apps = executor.loader.project_state([key for key in targets if key[1] is not None]).apps
        row = apps.get_model("knowledge", "PublicFileAccess").objects.create(source_type="FILE", source_id="old-file")
        executor = MigrationExecutor(connection)
        executor.migrate(self.latest)
        current = executor.loader.project_state(self.latest).apps
        self.assertEqual(
            current.get_model("knowledge", "PublicFileAccess").objects.get(pk=row.pk).source_id, "old-file"
        )
        self.assertTrue(set(V2_BRANCH_MIGRATIONS).issubset(MigrationRecorder(connection).applied_migrations()))
        self.assertEqual(MigrationExecutor(connection).migration_plan(self.latest), [])

    def test_v2_base_without_branch_specific_migrations(self):
        executor = MigrationExecutor(connection)
        executor.migrate(
            [
                ("knowledge", "0009_document_user"),
                ("application", "0014_applicationversion_knowledge_ids"),
                *V2_LATEST[2:],
            ]
        )
        self.assertFalse(set(V2_BRANCH_MIGRATIONS) & MigrationRecorder(connection).applied_migrations().keys())
        MigrationExecutor(connection).migrate(self.latest)
        self.assertTrue(set(V2_BRANCH_MIGRATIONS).issubset(MigrationRecorder(connection).applied_migrations()))
        self.assertEqual(MigrationExecutor(connection).migration_plan(self.latest), [])
