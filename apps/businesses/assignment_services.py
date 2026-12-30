from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from apps.accounts.models import Usuario
from .models import (
    Sucursal, AsignacionSucursal, RegistroCambioAsignacionSucursal,
    PermisoProductosSucursal, RegistroCambioPermisoProductosSucursal,
)
from .assignment_guards import (
    permitir_asignacion_sucursal, permitir_cambio_asignacion_sucursal,
    permitir_registro_asignacion_sucursal,
    permitir_permisos_productos_sucursal,
    permitir_registro_permisos_productos_sucursal,
)

def _verificar_actor(actor):
    responsable = Usuario.objects.filter(
        pk=getattr(actor, "pk", None), is_active=True,
        empresa__isnull=False, empresa__activa=True,
        rol__in=[Usuario.Rol.PROPIETARIO, Usuario.Rol.ADMINISTRADOR],
    ).first()
    if responsable is None:
        raise PermissionDenied("No tenés autorización para administrar asignaciones.")
    if responsable.rol == Usuario.Rol.ADMINISTRADOR and not responsable.puede_asignar_sucursales:
        raise PermissionDenied("El Propietario no te otorgó el permiso para asignar sucursales.")
    return responsable

def _auditar(asignacion, actor, anterior):
    with permitir_registro_asignacion_sucursal():
        RegistroCambioAsignacionSucursal.objects.create(
            empresa_id=asignacion.sucursal.empresa_id, asignacion=asignacion,
            usuario=asignacion.usuario, sucursal=asignacion.sucursal, actor=actor,
            estado_anterior=anterior, estado_nuevo=asignacion.activa,
        )

@transaction.atomic
def asignar_usuario_sucursal(*, usuario_id, sucursal_id, actor):
    responsable = _verificar_actor(actor)
    if usuario_id == responsable.pk:
        raise PermissionDenied("No podés asignarte sucursales a vos mismo.")
    usuario = Usuario.objects.select_for_update().filter(pk=usuario_id, empresa_id=responsable.empresa_id).first()
    if usuario is None:
        raise PermissionDenied("El usuario indicado no pertenece a tu empresa.")
    if usuario.rol == Usuario.Rol.PROPIETARIO:
        raise ValidationError("Los Propietarios tienen acceso automático a todas las sucursales activas.")
    sucursal = Sucursal.objects.select_for_update().filter(
        pk=sucursal_id, empresa_id=responsable.empresa_id, empresa__activa=True, activa=True,
    ).first()
    if sucursal is None:
        raise ValidationError("Solo se puede asignar una sucursal activa de tu empresa.")
    asignacion = AsignacionSucursal.objects.select_for_update().filter(usuario=usuario, sucursal=sucursal).first()
    if asignacion is None:
        with permitir_asignacion_sucursal():
            asignacion = AsignacionSucursal.objects.create(usuario=usuario, sucursal=sucursal, creado_por=responsable, activa=True)
        _auditar(asignacion, responsable, None)
        return asignacion
    if asignacion.activa:
        raise ValidationError("El usuario ya tiene asignada esta sucursal.")
    with permitir_cambio_asignacion_sucursal():
        asignacion.activa = True
        asignacion.save(update_fields=["activa"])
    _auditar(asignacion, responsable, False)
    return asignacion

@transaction.atomic
def desasignar_usuario_sucursal(*, usuario_id, sucursal_id, actor):
    responsable = _verificar_actor(actor)
    if usuario_id == responsable.pk:
        raise PermissionDenied("No podés modificar tus propias asignaciones.")
    asignacion = AsignacionSucursal.objects.select_for_update().select_related("usuario","sucursal").filter(
        usuario_id=usuario_id, sucursal_id=sucursal_id,
        usuario__empresa_id=responsable.empresa_id, sucursal__empresa_id=responsable.empresa_id,
    ).first()
    if asignacion is None:
        raise ValidationError("No existe esa asignación.")
    if not asignacion.activa:
        raise ValidationError("La asignación ya se encuentra inactiva.")
    with permitir_cambio_asignacion_sucursal():
        asignacion.activa = False
        asignacion.save(update_fields=["activa"])
    _auditar(asignacion, responsable, True)
    return asignacion


CAMPOS_PERMISOS_PRODUCTOS = (
    "puede_consultar",
    "puede_crear",
    "puede_modificar",
    "puede_activar",
    "puede_desactivar",
)


@transaction.atomic
def configurar_permisos_productos_sucursal(
    *, usuario_id, sucursal_id, actor, permisos,
):
    """Configura permisos del módulo Productos para una asignación concreta."""
    responsable = _verificar_actor(actor)
    if not isinstance(permisos, dict) or set(permisos) != set(CAMPOS_PERMISOS_PRODUCTOS):
        raise ValidationError("La configuración de permisos de Productos no es válida.")
    if any(not isinstance(permisos[campo], bool) for campo in CAMPOS_PERMISOS_PRODUCTOS):
        raise ValidationError("Cada permiso debe ser verdadero o falso.")

    asignacion = AsignacionSucursal.objects.select_for_update().select_related(
        "usuario", "sucursal",
    ).filter(
        usuario_id=usuario_id,
        sucursal_id=sucursal_id,
        activa=True,
        usuario__empresa_id=responsable.empresa_id,
        sucursal__empresa_id=responsable.empresa_id,
        sucursal__activa=True,
        sucursal__empresa__activa=True,
    ).first()
    if asignacion is None:
        raise ValidationError("Solo podés configurar permisos para una asignación activa de una sucursal activa.")
    if asignacion.usuario.rol == Usuario.Rol.PROPIETARIO:
        raise ValidationError("Los Propietarios tienen acceso completo automático.")

    permiso = PermisoProductosSucursal.objects.select_for_update().filter(
        asignacion=asignacion,
    ).first()
    anterior = None if permiso is None else {
        campo: getattr(permiso, campo) for campo in CAMPOS_PERMISOS_PRODUCTOS
    }
    nuevo = dict(permisos)
    if anterior == nuevo:
        return permiso

    with permitir_permisos_productos_sucursal():
        if permiso is None:
            permiso = PermisoProductosSucursal.objects.create(
                asignacion=asignacion, **nuevo,
            )
        else:
            for campo, valor in nuevo.items():
                setattr(permiso, campo, valor)
            permiso.save(update_fields=[*CAMPOS_PERMISOS_PRODUCTOS, "fecha_modificacion"])

    with permitir_registro_permisos_productos_sucursal():
        RegistroCambioPermisoProductosSucursal.objects.create(
            asignacion=asignacion,
            actor=responsable,
            permisos_anteriores=anterior,
            permisos_nuevos=nuevo,
        )
    return permiso
