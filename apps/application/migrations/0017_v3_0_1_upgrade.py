import common.encoder.encoder
from django.db import connections, migrations, models
from django.db.migrations.loader import MigrationLoader


# 已执行过独立 0018 的开发库中，资源映射同时包含普通知识库和技能知识库。
# 只有首次创建 knowledge_ids 时才能根据资源映射回填。
KNOWLEDGE_FIELDS = [
    migrations.AddField(
        model_name="application",
        name="knowledge_ids",
        field=models.JSONField(default=list, verbose_name="数据集id列表"),
    ),
    migrations.AddField(
        model_name="application",
        name="skill_knowledge_ids",
        field=models.JSONField(default=list, verbose_name="技能知识库ID列表"),
    ),
    migrations.AddField(
        model_name="applicationversion",
        name="skill_knowledge_ids",
        field=models.JSONField(default=list, verbose_name="技能知识库ID列表"),
    ),
]


def add_knowledge_fields(apps, schema_editor):
    connection = schema_editor.connection
    needs_backfill = False
    for operation in KNOWLEDGE_FIELDS:
        model = apps.get_model("application", operation.model_name)
        field = model._meta.get_field(operation.name)
        with connection.cursor() as cursor:
            columns = connection.introspection.get_table_description(cursor, model._meta.db_table)
        if any(column.name == field.column for column in columns):
            continue
        schema_editor.add_field(model, field)
        if field.name == "knowledge_ids":
            needs_backfill = True

    if needs_backfill:
        backfill_knowledge_ids(apps, schema_editor)


def remove_knowledge_fields(apps, schema_editor):
    for operation in reversed(KNOWLEDGE_FIELDS):
        model = apps.get_model("application", operation.model_name)
        schema_editor.remove_field(model, model._meta.get_field(operation.name))


def complete_legacy_0017(using="default"):
    """仅供已执行同名旧版 0017 的开发库在切换版本时补齐知识库字段。"""
    connection = connections[using]
    loader = MigrationLoader(connection)
    target = ("application", "0017_v3_0_1_upgrade")
    if target not in loader.applied_migrations:
        raise RuntimeError("尚未执行 application.0017_v3_0_1_upgrade，请直接运行 migrate")
    with connection.schema_editor() as editor:
        add_knowledge_fields(loader.project_state([target]).apps, editor)


def backfill_knowledge_ids(apps, schema_editor):
    """简易应用的知识库原先只保存在资源映射中，回填到字段，此后资源映射仅表示引用关系。"""
    Application = apps.get_model("application", "Application")
    ResourceMapping = apps.get_model("system_manage", "ResourceMapping")
    db_alias = schema_editor.connection.alias

    knowledge_ids = {}
    rows = (
        ResourceMapping.objects.using(db_alias)
        .filter(source_type="APPLICATION", target_type="KNOWLEDGE")
        .order_by("create_time", "id")
        .values_list("source_id", "target_id")
    )
    for source_id, target_id in rows.iterator():
        # 以字典去重并保持关联顺序
        knowledge_ids.setdefault(source_id, {})[target_id] = None

    updates = []
    for application in Application.objects.using(db_alias).filter(type="SIMPLE").only("id").iterator():
        if ids := knowledge_ids.get(str(application.id)):
            application.knowledge_ids = list(ids)
            updates.append(application)
    Application.objects.using(db_alias).bulk_update(updates, ["knowledge_ids"], batch_size=500)


class Migration(migrations.Migration):
    dependencies = [
        ("application", "0016_v3_upgrade"),
        ("system_manage", "0005_resourcemapping"),
    ]

    operations = [
        # 开发库可能已通过合并前的 0017 写入知识来源，保留已有列和数据。
        migrations.RunSQL(
            "ALTER TABLE application_chat_record ADD COLUMN IF NOT EXISTS paragraph_list jsonb",
            reverse_sql="ALTER TABLE application_chat_record DROP COLUMN paragraph_list",
            state_operations=[
                migrations.AddField(
                    model_name="chatrecord",
                    name="paragraph_list",
                    field=models.JSONField(
                        default=None,
                        encoder=common.encoder.encoder.SystemEncoder,
                        null=True,
                        verbose_name="知识来源分段",
                    ),
                ),
            ],
        ),
        migrations.SeparateDatabaseAndState(state_operations=KNOWLEDGE_FIELDS),
        migrations.RunPython(add_knowledge_fields, remove_knowledge_fields),
        migrations.RunSQL(
            """
            UPDATE application_version AS published
            SET long_term_enable = app.long_term_enable,
                long_term_model_id = app.long_term_model_id,
                long_term_model_params_setting = app.long_term_model_params_setting,
                long_term_trigger_type = app.long_term_trigger_type,
                long_term_trigger_setting = app.long_term_trigger_setting
            FROM application AS app
            WHERE app.type = 'SIMPLE' AND app.is_publish AND app.long_term_enable
              AND published.id = (
                  SELECT id FROM application_version
                  WHERE application_id = app.id
                  ORDER BY create_time DESC, id DESC
                  LIMIT 1
              )
              -- Never publish later draft edits or overwrite a partially configured snapshot.
              AND app.update_time <= published.create_time
              AND published.type = 'SIMPLE'
              AND NOT published.long_term_enable
              AND published.long_term_model_id IS NULL
              AND published.long_term_model_params_setting = '{}'::jsonb
              AND published.long_term_trigger_type = 'ROUND'
              AND published.long_term_trigger_setting = '{}'::jsonb
            """,
            reverse_sql=migrations.RunSQL.noop,
        ),
    ]
