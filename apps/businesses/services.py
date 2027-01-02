from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from .models import (
    Empresa,
    Sucursal,
    RegistroCambioEstado,
    DominioEmpresa,
    RegistroCambioDominio,
)

from .guards import (
    permitir_cambio_estado,
    permitir_registro_cambio_dominio,
    permitir_registro_cambio_estado,
    permitir_registro_empresa,
    permitir_registro_sucursal,
    permitir_registro_dominio,
)



def verificar_administrador_central(actor):
    """Reconsulta y valida al administrador central en la base de datos."""
    administrador = (
        get_user_model().objects.filter(
            pk=getattr(actor, "pk", None),
            is_active=True,
            is_staff=True,
            is_superuser=True,
            empresa__isnull=True,
        ).first()
    )
    if administrador is None:
        raise PermissionDenied(
            "Solo el administrador central activo de Gestia puede "
            "activar o desactivar empresas y sucursales."
        )
    return administrador


def verificar_propietario_o_administrador(actor, empresa):
    """Reconsulta al responsable y valida pertenencia y estado."""
    responsable = (
        get_user_model().objects.filter(
            pk=getattr(actor, "pk", None),
            is_active=True,
            empresa_id=empresa.pk,
            rol__in=[
                get_user_model().Rol.PROPIETARIO,
                get_user_model().Rol.ADMINISTRADOR,
            ],
        ).first()
    )
    if responsable is None:
        raise PermissionDenied(
            "Solo un Propietario o Administrador activo de la empresa "
            "puede realizar esta operación."
        )
    return responsable

@transaction.atomic
def cambiar_dominio_empresa(*, empresa_id, actor, nuevo_subdominio):
    empresa = Empresa.objects.select_for_update().get(pk=empresa_id)

    actor = verificar_propietario_o_administrador(actor, empresa)
    if (
        actor.rol == get_user_model().Rol.ADMINISTRADOR
        and not actor.puede_cambiar_dominio
    ):
        raise PermissionDenied(
            "El Propietario no te otorgó permiso para cambiar el dominio."
        )

    if not empresa.activa:
        raise ValidationError(
            "No se puede cambiar el dominio de una empresa inactiva."
        )

    if not isinstance(nuevo_subdominio, str):
        raise ValidationError("El nuevo subdominio no es válido.")

    nuevo_subdominio = nuevo_subdominio.strip().lower()

    if not nuevo_subdominio:
        raise ValidationError("Debés ingresar un nuevo subdominio.")

    try:
        dominio_anterior = DominioEmpresa.objects.select_for_update().get(
            empresa=empresa,
            vigente=True,
        )
    except DominioEmpresa.DoesNotExist:
        raise ValidationError(
            "La empresa no tiene un dominio vigente registrado."
        )

    if nuevo_subdominio == dominio_anterior.subdominio:
        raise ValidationError(
            "El nuevo subdominio debe ser diferente al actual."
        )

    # Un subdominio histórico puede recuperarse únicamente por su
    # empresa propietaria. El registro original se conserva para mantener
    # la reserva permanente y la trazabilidad.
    dominio_reservado = (
        DominioEmpresa.objects.select_for_update()
        .filter(subdominio=nuevo_subdominio)
        .first()
    )

    if (
        dominio_reservado is not None
        and dominio_reservado.empresa_id != empresa.pk
    ):
        raise ValidationError(
            "Ese subdominio ya está registrado o reservado."
        )

    if (
        dominio_reservado is not None
        and dominio_reservado.vigente
    ):
        raise ValidationError(
            "Ese subdominio ya está registrado o reservado."
        )

    with permitir_cambio_estado():
        dominio_anterior.vigente = False
        dominio_anterior.save(update_fields=["vigente"])

        if dominio_reservado is not None:
            dominio_reservado.vigente = True
            dominio_reservado.save(update_fields=["vigente"])

    if dominio_reservado is not None:
        dominio_nuevo = dominio_reservado
    else:
        with permitir_registro_dominio():
            dominio_nuevo = DominioEmpresa.objects.create(
                empresa=empresa,
                subdominio=nuevo_subdominio,
                vigente=True,
            )

    with permitir_registro_cambio_dominio():
        RegistroCambioDominio.objects.create(
            empresa=empresa,
            dominio_anterior=dominio_anterior,
            dominio_nuevo=dominio_nuevo,
            subdominio_anterior=dominio_anterior.subdominio,
            subdominio_nuevo=dominio_nuevo.subdominio,
            actor=actor,
        )

    # Las cookies de sesión son host-only: al cambiar el subdominio,
    # los navegadores no envían la cookie del dominio anterior al nuevo.
    # Invalidamos las sesiones registradas para permitir un nuevo ingreso
    # seguro de todos los usuarios desde el dominio actualizado.
    Usuario = get_user_model()
    usuarios_empresa = Usuario.objects.select_for_update().filter(
        empresa_id=empresa.pk,
    )
    for usuario in usuarios_empresa:
        if usuario.sesion_activa:
            usuario.sesion_activa = None
            usuario.save(update_fields=["sesion_activa"])

    return dominio_nuevo

def _registrar_cambio_estado(
    *,
    empresa,
    actor,
    estado_anterior,
    estado_nuevo,
    sucursal=None,
):

    actor = verificar_administrador_central(actor)

    with permitir_registro_cambio_estado():
        RegistroCambioEstado.objects.create(
            empresa=empresa,
            sucursal=sucursal,
            actor=actor,
            estado_anterior=estado_anterior,
            estado_nuevo=estado_nuevo,
        )

def _validar_datos_registro(datos, campos_permitidos, entidad):
    if not isinstance(datos, dict):
        raise ValidationError(f"Los datos de {entidad} no son válidos.")
    campos_no_permitidos = set(datos) - set(campos_permitidos)
    if campos_no_permitidos:
        nombres = ", ".join(sorted(campos_no_permitidos))
        raise ValidationError(
            f"No se permite establecer estos campos de {entidad}: {nombres}."
        )


@transaction.atomic
def registrar_empresa(*, datos_empresa, datos_sucursal, datos_dominio):
    campos_empresa = {
        "nombre", "razon_social", "cuit", "nombre_contacto",
        "email_contacto", "telefono_contacto",
    }
    campos_sucursal = {"nombre", "direccion", "telefono", "email"}
    _validar_datos_registro(datos_empresa, campos_empresa, "empresa")
    _validar_datos_registro(datos_sucursal, campos_sucursal, "sucursal")

    if not isinstance(datos_dominio, str) or not datos_dominio.strip():
        raise ValidationError("El subdominio inicial no es válido.")

    with permitir_registro_empresa():
        empresa = Empresa.objects.create(**datos_empresa, activa=False)
    with permitir_registro_sucursal():
        sucursal = Sucursal.objects.create(
            empresa=empresa, **datos_sucursal, activa=False
        )
    from apps.products.models import GrupoPrecio, GrupoPrecioSucursal
    grupo_precios = GrupoPrecio.objects.create(empresa=empresa, nombre="General")
    GrupoPrecioSucursal.objects.create(grupo=grupo_precios, sucursal=sucursal)
    with permitir_registro_dominio():
        dominio = DominioEmpresa.objects.create(
            empresa=empresa, subdominio=datos_dominio, vigente=True,
        )
    return empresa, sucursal, dominio


@transaction.atomic
def registrar_sucursal(*, empresa_id, datos_sucursal, actor, grupo_precio_id=None, nuevo_grupo_precio=None):
    campos_sucursal = {"nombre", "direccion", "telefono", "email"}
    _validar_datos_registro(datos_sucursal, campos_sucursal, "sucursal")

    empresa = Empresa.objects.select_for_update().get(pk=empresa_id)
    actor = verificar_propietario_o_administrador(actor, empresa)
    if (
        actor.rol == get_user_model().Rol.ADMINISTRADOR
        and not actor.puede_crear_sucursales
    ):
        raise PermissionDenied(
            "El Propietario no te otorgó permiso para crear sucursales."
        )
    if not empresa.activa:
        raise ValidationError(
            "No se pueden agregar sucursales a una empresa inactiva."
        )

    from apps.products.models import GrupoPrecio, GrupoPrecioSucursal
    grupo = None
    if grupo_precio_id:
        grupo = GrupoPrecio.objects.filter(pk=grupo_precio_id, empresa=empresa, activo=True).first()
        if grupo is None:
            raise ValidationError("El grupo de precios seleccionado no es válido.")
    elif nuevo_grupo_precio and nuevo_grupo_precio.strip():
        nombre = nuevo_grupo_precio.strip()
        if GrupoPrecio.objects.filter(empresa=empresa, nombre__iexact=nombre).exists():
            raise ValidationError("Ya existe un grupo de precios con ese nombre.")
        grupo = GrupoPrecio.objects.create(empresa=empresa, nombre=nombre)
    else:
        grupo = GrupoPrecio.objects.filter(empresa=empresa, activo=True, nombre="General").first()
        if grupo is None:
            grupo = GrupoPrecio.objects.create(empresa=empresa, nombre="General")

    with permitir_registro_sucursal():
        sucursal = Sucursal.objects.create(
            empresa=empresa, **datos_sucursal, activa=False,
        )
    GrupoPrecioSucursal.objects.create(grupo=grupo, sucursal=sucursal)
    return sucursal



@transaction.atomic
def desactivar_empresa(*, empresa_id, actor):
    actor = verificar_administrador_central(actor)

    empresa = Empresa.objects.select_for_update().get(pk=empresa_id)

    if not empresa.activa:
        return empresa

    estado_anterior = empresa.activa

    with permitir_cambio_estado():
        empresa.activa = False
        empresa.save(update_fields=["activa"])

    _registrar_cambio_estado(
        empresa=empresa,
        actor=actor,
        estado_anterior=estado_anterior,
        estado_nuevo=False,
    )

    sucursales_activas = list(
        Sucursal.objects.select_for_update().filter(
            empresa=empresa,
            activa=True,
        )
    )

    for sucursal in sucursales_activas:
        with permitir_cambio_estado():
            sucursal.activa = False
            sucursal.save(update_fields=["activa"])

        _registrar_cambio_estado(
            empresa=empresa,
            sucursal=sucursal,
            actor=actor,
            estado_anterior=True,
            estado_nuevo=False,
        )

    return empresa


@transaction.atomic
def activar_empresa(*, empresa_id, actor):
    actor = verificar_administrador_central(actor)

    empresa = Empresa.objects.select_for_update().get(pk=empresa_id)

    if empresa.activa:
        return empresa

    estado_anterior = empresa.activa

    with permitir_cambio_estado():
        empresa.activa = True
        empresa.save(update_fields=["activa"])

    _registrar_cambio_estado(
        empresa=empresa,
        actor=actor,
        estado_anterior=estado_anterior,
        estado_nuevo=True,
    )

    return empresa


@transaction.atomic
def desactivar_sucursal(*, sucursal_id, actor):
    actor = verificar_administrador_central(actor)

    sucursal = Sucursal.objects.select_for_update().select_related(
        "empresa"
    ).get(pk=sucursal_id)

    if not sucursal.activa:
        return sucursal

    estado_anterior = sucursal.activa

    with permitir_cambio_estado():
        sucursal.activa = False
        sucursal.save(update_fields=["activa"])

    _registrar_cambio_estado(
        empresa=sucursal.empresa,
        sucursal=sucursal,
        actor=actor,
        estado_anterior=estado_anterior,
        estado_nuevo=False,
    )

    return sucursal


@transaction.atomic
def activar_sucursal(*, sucursal_id, actor):
    actor = verificar_administrador_central(actor)

    sucursal = Sucursal.objects.select_for_update().select_related(
        "empresa"
    ).get(pk=sucursal_id)

    if not sucursal.empresa.activa:
        raise ValidationError(
            "No se puede activar una sucursal de una empresa inactiva."
        )

    if sucursal.activa:
        return sucursal

    estado_anterior = sucursal.activa

    with permitir_cambio_estado():
        sucursal.activa = True
        sucursal.save(update_fields=["activa"])

    _registrar_cambio_estado(
        empresa=sucursal.empresa,
        sucursal=sucursal,
        actor=actor,
        estado_anterior=estado_anterior,
        estado_nuevo=True,
    )

    return sucursal

