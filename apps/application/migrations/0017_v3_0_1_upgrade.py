import common.encoder.encoder
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("application", "0016_v3_upgrade"),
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
