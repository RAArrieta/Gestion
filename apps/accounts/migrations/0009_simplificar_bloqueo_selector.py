from django.db import migrations, models
from django.db.models import Q


def conservar_bloqueos_previos(apps, schema_editor):
    Usuario = apps.get_model("accounts", "Usuario")
    Usuario.objects.filter(
        Q(nivel_bloqueo_selector__gt=0)
        | Q(selector_bloqueado_permanente=True)
        | Q(bloqueo_selector_hasta__isnull=False)
    ).update(selector_bloqueado=True)


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0008_usuario_control_selector_sucursales"),
    ]

    operations = [
        migrations.AddField(
            model_name="usuario",
            name="selector_bloqueado",
            field=models.BooleanField(
                default=False,
                verbose_name="Selector de sucursales bloqueado",
            ),
        ),
        migrations.RunPython(
            conservar_bloqueos_previos,
            migrations.RunPython.noop,
        ),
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
    ]
