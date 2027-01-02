from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.businesses.models import Sucursal

from .models import Categoria, CategoriaSucursal, Producto, ProductoSucursal


@receiver(post_save, sender=Categoria, dispatch_uid="products_categoria_sucursales")
def crear_configuraciones_categoria(sender, instance, created, **kwargs):
    if created:
        CategoriaSucursal.objects.bulk_create(
            [
                CategoriaSucursal(categoria=instance, sucursal=sucursal)
                for sucursal in Sucursal.objects.filter(empresa_id=instance.empresa_id)
            ],
            ignore_conflicts=True,
        )


@receiver(post_save, sender=Producto, dispatch_uid="products_producto_sucursales")
def crear_configuraciones_producto(sender, instance, created, **kwargs):
    if created:
        ProductoSucursal.objects.bulk_create(
            [
                ProductoSucursal(producto=instance, sucursal=sucursal)
                for sucursal in Sucursal.objects.filter(empresa_id=instance.empresa_id)
            ],
            ignore_conflicts=True,
        )


@receiver(post_save, sender=Sucursal, dispatch_uid="products_sucursal_catalogo")
def completar_catalogo_sucursal(sender, instance, created, **kwargs):
    if created:
        CategoriaSucursal.objects.bulk_create(
            [
                CategoriaSucursal(categoria=categoria, sucursal=instance)
                for categoria in Categoria.objects.filter(empresa_id=instance.empresa_id)
            ],
            ignore_conflicts=True,
        )
        ProductoSucursal.objects.bulk_create(
            [
                ProductoSucursal(producto=producto, sucursal=instance)
                for producto in Producto.objects.filter(empresa_id=instance.empresa_id)
            ],
            ignore_conflicts=True,
        )
