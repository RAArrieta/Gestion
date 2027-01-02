from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from django.db.models import Q

from apps.businesses.models import Empresa, Sucursal


class Categoria(models.Model):
    empresa = models.ForeignKey(
        Empresa, on_delete=models.PROTECT, related_name="categorias_productos"
    )
    nombre = models.CharField(max_length=120)
    descripcion = models.TextField(blank=True)
    unidad_medida = models.CharField(
        max_length=40,
        help_text="Unidad base compartida por los productos de esta categoría.",
    )
    orden = models.PositiveIntegerField(default=0)
    activa = models.BooleanField(default=True)

    class Meta:
        verbose_name = "categoría"
        verbose_name_plural = "categorías"
        ordering = ["orden", "nombre"]
        constraints = [
            models.UniqueConstraint(
                fields=["empresa", "nombre"], name="categoria_nombre_empresa_unico"
            )
        ]

    def clean(self):
        super().clean()
        self.nombre = self.nombre.strip()
        self.unidad_medida = self.unidad_medida.strip()
        if not self.nombre or not self.unidad_medida:
            raise ValidationError("La categoría necesita nombre y unidad de medida.")
        if self.pk:
            unidad_original = type(self).objects.filter(pk=self.pk).values_list(
                "unidad_medida", flat=True
            ).first()
            if unidad_original and unidad_original != self.unidad_medida and self.productos.exists():
                raise ValidationError(
                    "No se puede cambiar la unidad de medida de una categoría que ya tiene productos."
                )

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre


class CategoriaSucursal(models.Model):
    categoria = models.ForeignKey(
        Categoria, on_delete=models.PROTECT, related_name="configuraciones_sucursal"
    )
    sucursal = models.ForeignKey(
        Sucursal, on_delete=models.PROTECT, related_name="categorias_configuradas"
    )
    controla_cantidad = models.BooleanField(default=False)
    cantidad_disponible = models.DecimalField(
        max_digits=12, decimal_places=3, default=Decimal("0"),
        validators=[MinValueValidator(Decimal("0"))],
    )
    habilitada_venta = models.BooleanField(default=True)

    class Meta:
        verbose_name = "configuración de categoría por sucursal"
        verbose_name_plural = "configuraciones de categorías por sucursal"
        constraints = [
            models.UniqueConstraint(
                fields=["categoria", "sucursal"],
                name="categoria_sucursal_unica",
            ),
            models.CheckConstraint(
                condition=Q(cantidad_disponible__gte=0),
                name="categoria_sucursal_cantidad_no_negativa",
            ),
        ]

    def clean(self):
        super().clean()
        if self.categoria_id and self.sucursal_id:
            if self.categoria.empresa_id != self.sucursal.empresa_id:
                raise ValidationError("La categoría y la sucursal deben pertenecer a la misma empresa.")

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.categoria} - {self.sucursal}"


class EsquemaPrecio(models.Model):
    class ModoCalculo(models.TextChoices):
        PRESENTACION = "presentacion", "Precio por presentación elegida"
        COMPOSICION = "composicion", "Composición automática por cantidad total"

    empresa = models.ForeignKey(
        Empresa, on_delete=models.PROTECT, related_name="esquemas_precio"
    )
    nombre = models.CharField(max_length=120)
    modo_calculo = models.CharField(
        max_length=20, choices=ModoCalculo.choices,
        default=ModoCalculo.PRESENTACION,
    )
    activo = models.BooleanField(default=True)
    compartir_precios = models.BooleanField(
        default=False,
        help_text="Activar únicamente para el esquema compartido por todos los sabores de empanadas.",
    )

    class Meta:
        verbose_name = "esquema de precios"
        verbose_name_plural = "esquemas de precios"
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(
                fields=["empresa", "nombre"], name="esquema_precio_nombre_empresa_unico"
            )
        ]

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre


class PresentacionPrecio(models.Model):
    esquema = models.ForeignKey(
        EsquemaPrecio, on_delete=models.PROTECT, related_name="presentaciones"
    )
    nombre = models.CharField(max_length=40)
    cantidad_base = models.DecimalField(
        max_digits=9, decimal_places=3,
        validators=[MinValueValidator(Decimal("0.001"))],
    )
    orden = models.PositiveIntegerField(default=0)
    activa = models.BooleanField(default=True)

    class Meta:
        verbose_name = "presentación de precio"
        verbose_name_plural = "presentaciones de precio"
        ordering = ["orden", "cantidad_base"]
        constraints = [
            models.UniqueConstraint(
                fields=["esquema", "nombre"], name="presentacion_nombre_esquema_unico"
            ),
            models.UniqueConstraint(
                fields=["esquema", "cantidad_base"], name="presentacion_cantidad_esquema_unica"
            ),
        ]

    def clean(self):
        super().clean()
        self.nombre = self.nombre.strip().lower()
        if not self.nombre:
            raise ValidationError("La presentación necesita un nombre.")
        if self.esquema_id and self.esquema.modo_calculo == EsquemaPrecio.ModoCalculo.COMPOSICION:
            if self.cantidad_base != self.cantidad_base.to_integral_value():
                raise ValidationError("Las presentaciones de composición automática deben usar cantidades enteras.")

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.esquema.nombre} - {self.nombre}"


class Producto(models.Model):
    empresa = models.ForeignKey(
        Empresa, on_delete=models.PROTECT, related_name="productos"
    )
    categoria = models.ForeignKey(
        Categoria, on_delete=models.PROTECT, related_name="productos"
    )
    esquema_precio = models.ForeignKey(
        EsquemaPrecio, on_delete=models.PROTECT, related_name="productos"
    )
    nombre = models.CharField(max_length=150)
    descripcion = models.TextField(blank=True)
    codigo = models.CharField(max_length=60, blank=True)
    imagen = models.ImageField(upload_to="productos/", blank=True)
    orden = models.PositiveIntegerField(default=0)
    activo = models.BooleanField(default=True)

    class Meta:
        verbose_name = "producto"
        verbose_name_plural = "productos"
        ordering = ["categoria__orden", "categoria__nombre", "orden", "nombre"]
        constraints = [
            models.UniqueConstraint(
                fields=["empresa", "codigo"],
                condition=~Q(codigo=""),
                name="producto_codigo_empresa_unico",
            )
        ]

    def clean(self):
        super().clean()
        if self.categoria_id and self.empresa_id != self.categoria.empresa_id:
            raise ValidationError("La categoría debe pertenecer a la empresa del producto.")
        if self.esquema_precio_id and self.empresa_id != self.esquema_precio.empresa_id:
            raise ValidationError("El esquema de precios debe pertenecer a la empresa del producto.")

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre


class ProductoSucursal(models.Model):
    producto = models.ForeignKey(
        Producto, on_delete=models.PROTECT, related_name="configuraciones_sucursal"
    )
    sucursal = models.ForeignKey(
        Sucursal, on_delete=models.PROTECT, related_name="productos_configurados"
    )
    stock = models.DecimalField(
        max_digits=12, decimal_places=3, default=Decimal("0"),
        validators=[MinValueValidator(Decimal("0"))],
    )
    habilitado_venta = models.BooleanField(default=True)

    class Meta:
        verbose_name = "producto por sucursal"
        verbose_name_plural = "productos por sucursal"
        constraints = [
            models.UniqueConstraint(
                fields=["producto", "sucursal"], name="producto_sucursal_unico"
            ),
            models.CheckConstraint(
                condition=Q(stock__gte=0), name="producto_sucursal_stock_no_negativo"
            ),
        ]

    def clean(self):
        super().clean()
        if self.producto_id and self.sucursal_id:
            if self.producto.empresa_id != self.sucursal.empresa_id:
                raise ValidationError("El producto y la sucursal deben pertenecer a la misma empresa.")

    @property
    def disponible_para_venta(self):
        categoria_sucursal = CategoriaSucursal.objects.filter(
            categoria_id=self.producto.categoria_id,
            sucursal_id=self.sucursal_id,
        ).first()
        return bool(
            self.producto.activo
            and self.habilitado_venta
            and self.stock > 0
            and categoria_sucursal
            and categoria_sucursal.categoria.activa
            and categoria_sucursal.habilitada_venta
            and (
                not categoria_sucursal.controla_cantidad
                or categoria_sucursal.cantidad_disponible > 0
            )
        )

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.producto.nombre} - {self.sucursal.nombre}"


class GrupoPrecio(models.Model):
    empresa = models.ForeignKey(Empresa, on_delete=models.PROTECT, related_name="grupos_precios")
    nombre = models.CharField(max_length=120)
    activo = models.BooleanField(default=True)

    class Meta:
        verbose_name = "grupo de precios"
        verbose_name_plural = "grupos de precios"
        ordering = ["nombre"]
        constraints = [models.UniqueConstraint(fields=["empresa", "nombre"], name="grupo_precio_nombre_empresa_unico")]

    def clean(self):
        super().clean()
        self.nombre = self.nombre.strip()
        if not self.nombre:
            raise ValidationError("El grupo de precios necesita un nombre.")

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre


class GrupoPrecioSucursal(models.Model):
    grupo = models.ForeignKey(GrupoPrecio, on_delete=models.PROTECT, related_name="sucursales_asignadas")
    sucursal = models.OneToOneField(Sucursal, on_delete=models.PROTECT, related_name="asignacion_grupo_precios")

    class Meta:
        verbose_name = "grupo de precios de sucursal"
        verbose_name_plural = "grupos de precios de sucursales"

    def clean(self):
        super().clean()
        if self.grupo_id and self.sucursal_id and self.grupo.empresa_id != self.sucursal.empresa_id:
            raise ValidationError("El grupo de precios y la sucursal deben pertenecer a la misma empresa.")

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.sucursal.nombre} - {self.grupo.nombre}"


class PrecioPresentacionSucursal(models.Model):
    producto = models.ForeignKey(
        Producto, on_delete=models.PROTECT, related_name="precios_sucursal",
        null=True, blank=True,
    )
    presentacion = models.ForeignKey(
        PresentacionPrecio, on_delete=models.PROTECT, related_name="precios_sucursal"
    )
    grupo = models.ForeignKey(
        GrupoPrecio, on_delete=models.PROTECT, related_name="precios_presentaciones"
    )
    precio = models.DecimalField(
        max_digits=12, decimal_places=2,
        validators=[MinValueValidator(Decimal("0"))],
    )

    class Meta:
        verbose_name = "precio de presentación por grupo"
        verbose_name_plural = "precios de presentaciones por grupo"
        constraints = [
            models.UniqueConstraint(
                fields=["producto", "presentacion", "grupo"],
                condition=Q(producto__isnull=False),
                name="precio_producto_presentacion_grupo_unico",
            ),
            models.UniqueConstraint(
                fields=["presentacion", "grupo"],
                condition=Q(producto__isnull=True),
                name="precio_compartido_presentacion_grupo_unico",
            ),
            models.CheckConstraint(
                condition=Q(precio__gte=0), name="precio_presentacion_no_negativo"
            ),
        ]

    def clean(self):
        super().clean()
        if self.presentacion_id and self.grupo_id:
            esquema = self.presentacion.esquema
            if esquema.empresa_id != self.grupo.empresa_id:
                raise ValidationError("El esquema de precios y el grupo deben pertenecer a la misma empresa.")
            if esquema.compartir_precios and self.producto_id:
                raise ValidationError("Este esquema utiliza precios compartidos; el precio no se asigna a un producto.")
            if not esquema.compartir_precios and not self.producto_id:
                raise ValidationError("Este esquema requiere un precio propio por producto.")
            if self.producto_id and (
                self.producto.empresa_id != esquema.empresa_id
                or self.producto.esquema_precio_id != esquema.pk
            ):
                raise ValidationError("El producto y la presentación deben utilizar el mismo esquema de precios.")

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.presentacion} - {self.grupo}: {self.precio}"


class Descuento(models.Model):
    empresa = models.ForeignKey(
        Empresa, on_delete=models.PROTECT, related_name="descuentos"
    )
    nombre = models.CharField(max_length=100)
    porcentaje = models.DecimalField(
        max_digits=5, decimal_places=2,
        validators=[
            MinValueValidator(Decimal("0.01")),
            MaxValueValidator(Decimal("100")),
        ],
    )
    activo = models.BooleanField(default=True)

    class Meta:
        verbose_name = "descuento"
        verbose_name_plural = "descuentos"
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(
                fields=["empresa", "nombre"], name="descuento_nombre_empresa_unico"
            )
        ]

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.nombre} ({self.porcentaje}%)"
