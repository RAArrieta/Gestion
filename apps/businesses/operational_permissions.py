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
    """Comprueba el permiso efectivo de Productos en la sucursal activa."""
    campo = ACCIONES_PRODUCTOS.get(accion)
    if campo is None:
        return False
    if (
        not getattr(usuario, "is_authenticated", False)
        or not usuario.is_active
        or usuario.empresa_id is None
        or usuario.empresa_id != sucursal.empresa_id
        or not sucursal.activa
        or not sucursal.empresa.activa
    ):
        return False
    if usuario.rol == Usuario.Rol.PROPIETARIO:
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
