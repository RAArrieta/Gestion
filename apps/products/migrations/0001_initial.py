import django.core.validators
import django.db.models.deletion
from decimal import Decimal
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("businesses", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="Categoria",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("nombre", models.CharField(max_length=120)),
                ("descripcion", models.TextField(blank=True)),
                ("unidad_medida", models.CharField(help_text="Unidad base compartida por los productos de esta categoría.", max_length=40)),
                ("orden", models.PositiveIntegerField(default=0)),
                ("activa", models.BooleanField(default=True)),
                ("empresa", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="categorias_productos", to="businesses.empresa")),
            ],
            options={"verbose_name": "categoría", "verbose_name_plural": "categorías", "ordering": ["orden", "nombre"]},
        ),
        migrations.CreateModel(
            name="EsquemaPrecio",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("nombre", models.CharField(max_length=120)),
                ("modo_calculo", models.CharField(choices=[("presentacion", "Precio por presentación elegida"), ("composicion", "Composición automática por cantidad total")], default="presentacion", max_length=20)),
                ("activo", models.BooleanField(default=True)),
                ("empresa", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="esquemas_precio", to="businesses.empresa")),
            ],
            options={"verbose_name": "esquema de precios", "verbose_name_plural": "esquemas de precios", "ordering": ["nombre"]},
        ),
        migrations.CreateModel(
            name="PresentacionPrecio",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("nombre", models.CharField(max_length=40)),
                ("cantidad_base", models.DecimalField(decimal_places=3, max_digits=9, validators=[django.core.validators.MinValueValidator(Decimal("0.001"))])),
                ("orden", models.PositiveIntegerField(default=0)),
                ("activa", models.BooleanField(default=True)),
                ("esquema", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="presentaciones", to="products.esquemaprecio")),
            ],
            options={"verbose_name": "presentación de precio", "verbose_name_plural": "presentaciones de precio", "ordering": ["orden", "cantidad_base"]},
        ),
        migrations.CreateModel(
            name="Producto",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("nombre", models.CharField(max_length=150)),
                ("descripcion", models.TextField(blank=True)),
                ("codigo", models.CharField(blank=True, max_length=60)),
                ("imagen", models.ImageField(blank=True, upload_to="productos/")),
                ("orden", models.PositiveIntegerField(default=0)),
                ("activo", models.BooleanField(default=True)),
                ("categoria", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="productos", to="products.categoria")),
                ("empresa", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="productos", to="businesses.empresa")),
                ("esquema_precio", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="productos", to="products.esquemaprecio")),
            ],
            options={"verbose_name": "producto", "verbose_name_plural": "productos", "ordering": ["categoria__orden", "categoria__nombre", "orden", "nombre"]},
        ),
        migrations.CreateModel(
            name="CategoriaSucursal",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("controla_cantidad", models.BooleanField(default=False)),
                ("cantidad_disponible", models.DecimalField(decimal_places=3, default=Decimal("0"), max_digits=12, validators=[django.core.validators.MinValueValidator(Decimal("0"))])),
                ("habilitada_venta", models.BooleanField(default=True)),
                ("categoria", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="configuraciones_sucursal", to="products.categoria")),
                ("sucursal", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="categorias_configuradas", to="businesses.sucursal")),
            ],
            options={"verbose_name": "configuración de categoría por sucursal", "verbose_name_plural": "configuraciones de categorías por sucursal"},
        ),
        migrations.CreateModel(
            name="ProductoSucursal",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("stock", models.DecimalField(decimal_places=3, default=Decimal("0"), max_digits=12, validators=[django.core.validators.MinValueValidator(Decimal("0"))])),
                ("habilitado_venta", models.BooleanField(default=True)),
                ("producto", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="configuraciones_sucursal", to="products.producto")),
                ("sucursal", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="productos_configurados", to="businesses.sucursal")),
            ],
            options={"verbose_name": "producto por sucursal", "verbose_name_plural": "productos por sucursal"},
        ),
        migrations.CreateModel(
            name="PrecioPresentacionSucursal",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("precio", models.DecimalField(decimal_places=2, max_digits=12, validators=[django.core.validators.MinValueValidator(Decimal("0"))])),
                ("presentacion", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="precios_sucursal", to="products.presentacionprecio")),
                ("sucursal", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="precios_presentaciones", to="businesses.sucursal")),
            ],
            options={"verbose_name": "precio de presentación por sucursal", "verbose_name_plural": "precios de presentaciones por sucursal"},
        ),
        migrations.CreateModel(
            name="Descuento",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("nombre", models.CharField(max_length=100)),
                ("porcentaje", models.DecimalField(decimal_places=2, max_digits=5, validators=[django.core.validators.MinValueValidator(Decimal("0.01")), django.core.validators.MaxValueValidator(Decimal("100"))])),
                ("activo", models.BooleanField(default=True)),
                ("empresa", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="descuentos", to="businesses.empresa")),
            ],
            options={"verbose_name": "descuento", "verbose_name_plural": "descuentos", "ordering": ["nombre"]},
        ),
        migrations.AddConstraint(model_name="categoria", constraint=models.UniqueConstraint(fields=("empresa", "nombre"), name="categoria_nombre_empresa_unico")),
        migrations.AddConstraint(model_name="esquemaprecio", constraint=models.UniqueConstraint(fields=("empresa", "nombre"), name="esquema_precio_nombre_empresa_unico")),
        migrations.AddConstraint(model_name="presentacionprecio", constraint=models.UniqueConstraint(fields=("esquema", "nombre"), name="presentacion_nombre_esquema_unico")),
        migrations.AddConstraint(model_name="presentacionprecio", constraint=models.UniqueConstraint(fields=("esquema", "cantidad_base"), name="presentacion_cantidad_esquema_unica")),
        migrations.AddConstraint(model_name="producto", constraint=models.UniqueConstraint(condition=~models.Q(codigo=""), fields=("empresa", "codigo"), name="producto_codigo_empresa_unico")),
        migrations.AddConstraint(model_name="categoriasucursal", constraint=models.UniqueConstraint(fields=("categoria", "sucursal"), name="categoria_sucursal_unica")),
        migrations.AddConstraint(model_name="categoriasucursal", constraint=models.CheckConstraint(condition=models.Q(("cantidad_disponible__gte", 0)), name="categoria_sucursal_cantidad_no_negativa")),
        migrations.AddConstraint(model_name="productosucursal", constraint=models.UniqueConstraint(fields=("producto", "sucursal"), name="producto_sucursal_unico")),
        migrations.AddConstraint(model_name="productosucursal", constraint=models.CheckConstraint(condition=models.Q(("stock__gte", 0)), name="producto_sucursal_stock_no_negativo")),
        migrations.AddConstraint(model_name="preciopresentacionsucursal", constraint=models.UniqueConstraint(fields=("presentacion", "sucursal"), name="precio_presentacion_sucursal_unico")),
        migrations.AddConstraint(model_name="preciopresentacionsucursal", constraint=models.CheckConstraint(condition=models.Q(("precio__gte", 0)), name="precio_presentacion_no_negativo")),
        migrations.AddConstraint(model_name="descuento", constraint=models.UniqueConstraint(fields=("empresa", "nombre"), name="descuento_nombre_empresa_unico")),
    ]
