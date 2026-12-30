import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("businesses", "0008_registrocambiosucursal"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="PermisoProductosSucursal",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("puede_consultar", models.BooleanField(default=False)),
                ("puede_crear", models.BooleanField(default=False)),
                ("puede_modificar", models.BooleanField(default=False)),
                ("puede_activar", models.BooleanField(default=False)),
                ("puede_desactivar", models.BooleanField(default=False)),
                ("fecha_modificacion", models.DateTimeField(auto_now=True)),
                ("asignacion", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="permisos_productos", to="businesses.asignacionsucursal")),
            ],
            options={
                "verbose_name": "permiso de productos por sucursal",
                "verbose_name_plural": "permisos de productos por sucursal",
            },
        ),
        migrations.CreateModel(
            name="RegistroCambioPermisoProductosSucursal",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("permisos_anteriores", models.JSONField(blank=True, null=True)),
                ("permisos_nuevos", models.JSONField()),
                ("fecha_hora", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="cambios_permisos_productos_realizados", to=settings.AUTH_USER_MODEL)),
                ("asignacion", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="historial_permisos_productos", to="businesses.asignacionsucursal")),
            ],
            options={
                "verbose_name": "registro de cambio de permisos de productos",
                "verbose_name_plural": "registros de cambios de permisos de productos",
                "ordering": ["-fecha_hora"],
            },
        ),
    ]
