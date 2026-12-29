from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0008_usuario_sucursal_actual_y_bloqueo_selector"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="usuario",
            name="nivel_bloqueo_selector",
        ),
        migrations.RemoveField(
            model_name="usuario",
            name="bloqueo_selector_hasta",
        ),
        migrations.RemoveField(
            model_name="usuario",
            name="selector_bloqueado_permanente",
        ),
        migrations.AddField(
            model_name="usuario",
            name="selector_bloqueado",
            field=models.BooleanField(
                default=False,
                verbose_name="Selector de sucursales bloqueado",
            ),
        ),
    ]
