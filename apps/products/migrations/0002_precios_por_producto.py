from django.db import migrations, models
import django.db.models.deletion
from django.db.models import Q


def asignar_precios_legacy_a_producto_unico(apps, schema_editor):
    Precio = apps.get_model("products", "PrecioPresentacionSucursal")
    Producto = apps.get_model("products", "Producto")
    for precio in Precio.objects.filter(producto__isnull=True).select_related("presentacion"):
        productos = Producto.objects.filter(
            esquema_precio_id=precio.presentacion.esquema_id
        )
        if productos.count() == 1:
            precio.producto_id = productos.first().pk
            precio.save(update_fields=["producto"])


class Migration(migrations.Migration):
    dependencies = [
        ("products", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="esquemaprecio",
            name="compartir_precios",
            field=models.BooleanField(
                default=False,
                help_text="Usar un único conjunto de precios para todos los productos que utilizan este esquema.",
            ),
        ),
        migrations.AddField(
            model_name="preciopresentacionsucursal",
            name="producto",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="precios_sucursal",
                to="products.producto",
            ),
        ),
        migrations.RemoveConstraint(
            model_name="preciopresentacionsucursal",
            name="precio_presentacion_sucursal_unico",
        ),
        migrations.AddConstraint(
            model_name="preciopresentacionsucursal",
            constraint=models.UniqueConstraint(
                condition=Q(producto__isnull=False),
                fields=("producto", "presentacion", "sucursal"),
                name="precio_producto_presentacion_sucursal_unico",
            ),
        ),
        migrations.RunPython(
            asignar_precios_legacy_a_producto_unico,
            migrations.RunPython.noop,
        ),
        migrations.AddConstraint(
            model_name="preciopresentacionsucursal",
            constraint=models.UniqueConstraint(
                condition=Q(producto__isnull=True),
                fields=("presentacion", "sucursal"),
                name="precio_compartido_presentacion_sucursal_unico",
            ),
        ),
    ]
