from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from apps.businesses.models import AsignacionSucursal, Empresa, Sucursal

from .models import (
    CategoriaSucursal,
    PrecioPresentacionSucursal,
    ProductoSucursal,
)


def _obtener_actor(*, actor, empresa_id, roles):
    Usuario = get_user_model()
    usuario = Usuario.objects.filter(
        pk=getattr(actor, "pk", None),
        empresa_id=empresa_id,
        is_active=True,
        empresa__activa=True,
        rol__in=roles,
    ).first()
    if usuario is None:
        raise PermissionDenied("No tenés autorización para realizar esta operación.")
    return usuario


def _verificar_sucursal_asignada(actor, sucursal):
    if not sucursal.activa or not sucursal.empresa.activa:
        raise PermissionDenied("La sucursal no está activa.")
    if actor.rol == get_user_model().Rol.PROPIETARIO:
        return
    if not AsignacionSucursal.objects.filter(
        usuario_id=actor.pk, sucursal_id=sucursal.pk, activa=True
    ).exists():
        raise PermissionDenied("No tenés acceso a esta sucursal.")


def verificar_administracion_productos(*, actor, empresa_id):
    Usuario = get_user_model()
    return _obtener_actor(
        actor=actor,
        empresa_id=empresa_id,
        roles=[Usuario.Rol.PROPIETARIO, Usuario.Rol.ADMINISTRADOR],
    )


def obtener_sucursal_operativa(*, actor):
    Usuario = get_user_model()
    usuario = Usuario.objects.filter(
        pk=getattr(actor, "pk", None),
        is_active=True,
        empresa__activa=True,
        empresa_id__isnull=False,
    ).select_related("empresa", "sucursal_actual").first()
    if usuario is None or usuario.rol not in Usuario.Rol.values:
        raise PermissionDenied("No tenés acceso a una sucursal.")
    sucursal = Sucursal.objects.filter(
        pk=usuario.sucursal_actual_id,
        empresa_id=usuario.empresa_id,
        activa=True,
        empresa__activa=True,
    ).select_related("empresa").first()
    if sucursal is None:
        raise PermissionDenied("No tenés una sucursal activa seleccionada.")
    _verificar_sucursal_asignada(usuario, sucursal)
    return usuario, sucursal


@transaction.atomic
def ajustar_stock_producto(*, producto_sucursal_id, actor, nuevo_stock):
    usuario, sucursal = obtener_sucursal_operativa(actor=actor)
    try:
        nuevo_stock = Decimal(str(nuevo_stock))
    except Exception as error:
        raise ValidationError("El stock ingresado no es válido.") from error
    if not nuevo_stock.is_finite() or nuevo_stock < 0:
        raise ValidationError("El stock no puede ser negativo ni inválido.")

    configuracion = (
        ProductoSucursal.objects.select_for_update()
        .select_related("producto")
        .filter(
            pk=producto_sucursal_id,
            sucursal_id=sucursal.pk,
            producto__empresa_id=usuario.empresa_id,
        ).first()
    )
    if configuracion is None:
        raise PermissionDenied("El producto no pertenece a tu sucursal.")

    configuracion.stock = nuevo_stock
    configuracion.full_clean()
    configuracion.save(update_fields=["stock"])
    return configuracion


@transaction.atomic
def ajustar_capacidad_categoria(*, categoria_sucursal_id, actor, nueva_cantidad):
    usuario, sucursal = obtener_sucursal_operativa(actor=actor)
    verificar_administracion_productos(actor=usuario, empresa_id=usuario.empresa_id)
    try:
        nueva_cantidad = Decimal(str(nueva_cantidad))
    except Exception as error:
        raise ValidationError("La cantidad ingresada no es válida.") from error
    if not nueva_cantidad.is_finite() or nueva_cantidad < 0:
        raise ValidationError("La capacidad no puede ser negativa ni inválida.")
    configuracion = CategoriaSucursal.objects.select_for_update().filter(
        pk=categoria_sucursal_id,
        sucursal_id=sucursal.pk,
        categoria__empresa_id=usuario.empresa_id,
    ).first()
    if configuracion is None:
        raise PermissionDenied("La categoría no pertenece a tu sucursal.")
    configuracion.cantidad_disponible = nueva_cantidad
    configuracion.full_clean()
    configuracion.save(update_fields=["cantidad_disponible"])
    return configuracion


def calcular_precio_composicion(*, esquema, sucursal, cantidad_total):
    """Calcula empanadas surtidas usando las presentaciones de mayor a menor."""
    cantidad_total = Decimal(str(cantidad_total))
    if cantidad_total < 0:
        raise ValidationError("La cantidad no puede ser negativa.")
    presentaciones = list(
        esquema.presentaciones.filter(activa=True).order_by("-cantidad_base")
    )
    if not presentaciones:
        raise ValidationError("El esquema no tiene presentaciones activas.")

    precios = {
        precio.presentacion_id: precio.precio
        for precio in PrecioPresentacionSucursal.objects.filter(
            presentacion__in=presentaciones,
            sucursal=sucursal,
        )
    }
    restante = cantidad_total
    total = Decimal("0")
    desglose = []
    for presentacion in presentaciones:
        if presentacion.cantidad_base <= 0:
            continue
        cantidad = int(restante // presentacion.cantidad_base)
        if cantidad:
            if presentacion.pk not in precios:
                raise ValidationError(
                    f"Falta configurar el precio de {presentacion.nombre} para esta sucursal."
                )
            subtotal = precios[presentacion.pk] * cantidad
            total += subtotal
            restante -= presentacion.cantidad_base * cantidad
            desglose.append({
                "presentacion": presentacion,
                "cantidad": cantidad,
                "subtotal": subtotal,
            })
    if restante != 0:
        raise ValidationError("Las presentaciones no permiten representar la cantidad solicitada.")
    return {"total": total, "desglose": desglose}
