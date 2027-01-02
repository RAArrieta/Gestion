import django.db.models.deletion
from django.db import migrations, models
from django.db.models import Q


def crear_grupos_y_migrar_precios(apps, schema_editor):
    Sucursal = apps.get_model("businesses", "Sucursal")
    GrupoPrecio = apps.get_model("products", "GrupoPrecio")
    GrupoPrecioSucursal = apps.get_model("products", "GrupoPrecioSucursal")
    Precio = apps.get_model("products", "PrecioPresentacionSucursal")
    grupos_por_sucursal = {}
    for sucursal in Sucursal.objects.all().iterator():
        nombre = f"Precios {sucursal.pk} - {sucursal.nombre[:90]}"
        grupo = GrupoPrecio.objects.create(empresa_id=sucursal.empresa_id, nombre=nombre)
        GrupoPrecioSucursal.objects.create(grupo_id=grupo.pk, sucursal_id=sucursal.pk)
        grupos_por_sucursal[sucursal.pk] = grupo.pk
    for precio in Precio.objects.all().iterator():
        precio.grupo_id = grupos_por_sucursal[precio.sucursal_id]
        precio.save(update_fields=["grupo"])


class Migration(migrations.Migration):
    dependencies = [
        ("businesses", "0010_identidad_visual_empresa"),
        ("products", "0002_precios_por_producto"),
    ]

    operations = [
        migrations.CreateModel(
            name="GrupoPrecio",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("nombre", models.CharField(max_length=120)),
                ("activo", models.BooleanField(default=True)),
                ("empresa", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="grupos_precios", to="businesses.empresa")),
            ],
            options={"verbose_name": "grupo de precios", "verbose_name_plural": "grupos de precios", "ordering": ["nombre"]},
        ),
        migrations.AddConstraint(
            model_name="grupoprecio",
            constraint=models.UniqueConstraint(fields=("empresa", "nombre"), name="grupo_precio_nombre_empresa_unico"),
        ),
        migrations.CreateModel(
            name="GrupoPrecioSucursal",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("grupo", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="sucursales_asignadas", to="products.grupoprecio")),
                ("sucursal", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="asignacion_grupo_precios", to="businesses.sucursal")),
            ],
            options={"verbose_name": "grupo de precios de sucursal", "verbose_name_plural": "grupos de precios de sucursales"},
        ),
        migrations.AddField(
            model_name="preciopresentacionsucursal",
            name="grupo",
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, related_name="precios_presentaciones", to="products.grupoprecio"),
        ),
        migrations.RunPython(crear_grupos_y_migrar_precios, migrations.RunPython.noop),
        migrations.RemoveConstraint(
            model_name="preciopresentacionsucursal",
            name="precio_producto_presentacion_sucursal_unico",
        ),
        migrations.RemoveConstraint(
            model_name="preciopresentacionsucursal",
            name="precio_compartido_presentacion_sucursal_unico",
        ),
        migrations.RemoveField(model_name="preciopresentacionsucursal", name="sucursal"),
        migrations.AlterField(
            model_name="preciopresentacionsucursal",
            name="grupo",
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="precios_presentaciones", to="products.grupoprecio"),
        ),
        migrations.AlterModelOptions(
            name="preciopresentacionsucursal",
            options={"verbose_name": "precio de presentación por grupo", "verbose_name_plural": "precios de presentaciones por grupo"},
        ),
        migrations.AddConstraint(
            model_name="preciopresentacionsucursal",
            constraint=models.UniqueConstraint(condition=Q(producto__isnull=False), fields=("producto", "presentacion", "grupo"), name="precio_producto_presentacion_grupo_unico"),
        ),
        migrations.AddConstraint(
            model_name="preciopresentacionsucursal",
            constraint=models.UniqueConstraint(condition=Q(producto__isnull=True), fields=("presentacion", "grupo"), name="precio_compartido_presentacion_grupo_unico"),
        ),
    ]
