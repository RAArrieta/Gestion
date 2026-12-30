from apps.accounts.models import Usuario
from .models import AsignacionSucursal, PermisoProductosSucursal, Sucursal


ACCIONES_PRODUCTOS = {
    "consultar": "puede_consultar",
    "crear": "puede_crear",
    "modificar": "puede_modificar",
    "activar": "puede_activar",
    "desactivar": "puede_desactivar",
}


def tiene_permiso_producto(*, usuario, sucursal, accion):
    """Comprueba el permiso efectivo consultando estados actuales en la base."""
    campo = ACCIONES_PRODUCTOS.get(accion)
    if campo is None:
        return False
    if not getattr(usuario, "is_authenticated", False) or not getattr(usuario, "pk", None):
        return False

    usuario_actual = Usuario.objects.filter(
        pk=usuario.pk,
        is_active=True,
        empresa_id=getattr(sucursal, "empresa_id", None),
    ).values("rol", "empresa_id").first()
    if usuario_actual is None or not getattr(sucursal, "pk", None):
        return False

    sucursal_activa = Sucursal.objects.filter(
        pk=sucursal.pk,
        empresa_id=usuario_actual["empresa_id"],
        activa=True,
        empresa__activa=True,
    ).exists()
    if not sucursal_activa:
        return False

    if usuario_actual["rol"] == Usuario.Rol.PROPIETARIO:
        return True

    asignacion = AsignacionSucursal.objects.filter(
        usuario_id=usuario.pk,
        sucursal_id=sucursal.pk,
        activa=True,
        sucursal__activa=True,
        sucursal__empresa__activa=True,
    ).first()
    if asignacion is None:
        return False
    permiso = PermisoProductosSucursal.objects.filter(
        asignacion=asignacion,
    ).first()
    return bool(permiso and getattr(permiso, campo))
