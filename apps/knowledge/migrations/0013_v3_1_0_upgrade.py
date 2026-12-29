from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("knowledge", "0012_v3_upgrade"),
    ]

    operations = [
        migrations.AlterField(
            model_name="document",
            name="name",
            field=models.CharField(db_index=True, max_length=256, verbose_name="文档名称"),
        ),
    ]
