from django.db import migrations, models
import django.db.models.deletion
from django.db.models import Q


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
        migrations.AddConstraint(
            model_name="preciopresentacionsucursal",
            constraint=models.UniqueConstraint(
                condition=Q(producto__isnull=True),
                fields=("presentacion", "sucursal"),
                name="precio_compartido_presentacion_sucursal_unico",
            ),
        ),
    ]
