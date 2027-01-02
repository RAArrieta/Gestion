from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from apps.businesses.models import AsignacionSucursal, Sucursal

from .models import CategoriaSucursal, Descuento, PrecioPresentacionSucursal, ProductoSucursal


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


def _decimal_no_negativo(valor, etiqueta):
    try:
        numero = Decimal(str(valor))
    except (InvalidOperation, TypeError, ValueError) as error:
        raise ValidationError(f"{etiqueta} no es válido.") from error
    if not numero.is_finite() or numero < 0:
        raise ValidationError(f"{etiqueta} no puede ser negativo ni inválido.")
    return numero


@transaction.atomic
def ajustar_stock_producto(*, producto_sucursal_id, actor, nuevo_stock):
    usuario, sucursal = obtener_sucursal_operativa(actor=actor)
    nuevo_stock = _decimal_no_negativo(nuevo_stock, "El stock")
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
    nueva_cantidad = _decimal_no_negativo(nueva_cantidad, "La capacidad")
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


@transaction.atomic
def descontar_existencias_por_venta(*, producto_sucursal_id, cantidad_base, actor):
    """Descuenta stock individual y capacidad compartida al confirmar una venta."""
    usuario, sucursal = obtener_sucursal_operativa(actor=actor)
    cantidad_base = _decimal_no_negativo(cantidad_base, "La cantidad")
    if cantidad_base <= 0:
        raise ValidationError("La cantidad vendida debe ser mayor que cero.")

    producto_sucursal = (
        ProductoSucursal.objects.select_for_update()
        .select_related("producto", "producto__categoria")
        .filter(
            pk=producto_sucursal_id,
            sucursal_id=sucursal.pk,
            producto__empresa_id=usuario.empresa_id,
            producto__activo=True,
            habilitado_venta=True,
        ).first()
    )
    if producto_sucursal is None:
        raise ValidationError("El producto no está habilitado para la venta.")

    categoria_sucursal = (
        CategoriaSucursal.objects.select_for_update()
        .select_related("categoria")
        .filter(
            categoria_id=producto_sucursal.producto.categoria_id,
            sucursal_id=sucursal.pk,
            categoria__activa=True,
            habilitada_venta=True,
        ).first()
    )
    if categoria_sucursal is None:
        raise ValidationError("La categoría no está habilitada para la venta.")
    if producto_sucursal.stock < cantidad_base:
        raise ValidationError("No hay stock suficiente del producto.")
    if (
        categoria_sucursal.controla_cantidad
        and categoria_sucursal.cantidad_disponible < cantidad_base
    ):
        raise ValidationError("No hay capacidad disponible suficiente en la categoría.")

    producto_sucursal.stock -= cantidad_base
    producto_sucursal.save(update_fields=["stock"])
    if categoria_sucursal.controla_cantidad:
        categoria_sucursal.cantidad_disponible -= cantidad_base
        categoria_sucursal.save(update_fields=["cantidad_disponible"])

    return producto_sucursal, categoria_sucursal


def calcular_precio_composicion(*, esquema, sucursal, cantidad_total, producto=None):
    """Calcula empanadas surtidas usando las presentaciones de mayor a menor."""
    cantidad_total = _decimal_no_negativo(cantidad_total, "La cantidad")
    if esquema.modo_calculo != esquema.ModoCalculo.COMPOSICION:
        raise ValidationError("El esquema no utiliza composición automática.")
    if esquema.empresa_id != sucursal.empresa_id:
        raise ValidationError("El esquema y la sucursal deben pertenecer a la misma empresa.")
    if cantidad_total != cantidad_total.to_integral_value():
        raise ValidationError("La cantidad total debe ser un número entero.")

    presentaciones = list(
        esquema.presentaciones.filter(activa=True).order_by("-cantidad_base")
    )
    if not presentaciones:
        raise ValidationError("El esquema no tiene presentaciones activas.")

    if esquema.compartir_precios:
        precios_qs = PrecioPresentacionSucursal.objects.filter(
            presentacion__in=presentaciones,
            grupo=sucursal.asignacion_grupo_precios.grupo,
            producto__isnull=True,
        )
    else:
        if producto is None or producto.esquema_precio_id != esquema.pk:
            raise ValidationError("Este esquema requiere identificar el producto para calcular su precio.")
        precios_qs = PrecioPresentacionSucursal.objects.filter(
            presentacion__in=presentaciones,
            grupo=sucursal.asignacion_grupo_precios.grupo,
            producto=producto,
        )
    precios = {
        precio.presentacion_id: precio.precio
        for precio in precios_qs
    }
    restante = cantidad_total
    total = Decimal("0")
    desglose = []
    for presentacion in presentaciones:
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



def calcular_total_con_descuento(*, empresa_id, subtotal_productos, costo_envio, descuento=None):
    """Aplica el descuento únicamente al subtotal de productos; el envío queda intacto."""
    subtotal_productos = _decimal_no_negativo(subtotal_productos, "El subtotal de productos")
    costo_envio = _decimal_no_negativo(costo_envio, "El costo de envío")
    porcentaje = Decimal("0")
    if descuento is not None:
        if not isinstance(descuento, Descuento):
            raise ValidationError("El descuento seleccionado no es válido.")
        if descuento.empresa_id != empresa_id:
            raise ValidationError("El descuento no pertenece a esta empresa.")
        if not descuento.activo:
            raise ValidationError("El descuento seleccionado está desactivado.")
        porcentaje = descuento.porcentaje

    monto_descuento = (subtotal_productos * porcentaje / Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    total = subtotal_productos - monto_descuento + costo_envio
    return {
        "subtotal_productos": subtotal_productos,
        "porcentaje_descuento": porcentaje,
        "monto_descuento": monto_descuento,
        "costo_envio": costo_envio,
        "total": total,
    }
