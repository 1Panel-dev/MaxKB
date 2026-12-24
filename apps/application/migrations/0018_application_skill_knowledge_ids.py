from django.db import migrations, models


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
        ("application", "0017_v3_0_1_upgrade"),
        ("system_manage", "0005_resourcemapping"),
    ]

    operations = [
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
        migrations.RunPython(backfill_knowledge_ids, migrations.RunPython.noop),
    ]
