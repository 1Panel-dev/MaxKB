from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("application", "0016_v3_upgrade"),
    ]

    operations = [
        migrations.AddField(
            model_name="applicationaccesstoken",
            name="show_login_button",
            field=models.BooleanField(default=False, verbose_name="是否显示登录按钮"),
        ),
    ]
