from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0009_simplificar_bloqueo_selector"),
    ]

    operations = [
        migrations.AddField(
            model_name="usuario",
            name="puede_crear_sucursales",
            field=models.BooleanField(
                default=False,
                verbose_name="Puede crear sucursales",
            ),
        ),
        migrations.AddField(
            model_name="usuario",
            name="puede_cambiar_dominio",
            field=models.BooleanField(
                default=False,
                verbose_name="Puede cambiar el dominio de la empresa",
            ),
        ),
    ]
