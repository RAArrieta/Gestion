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
    """Solo un superusuario autenticado puede gestionar activaciones."""

    if (
        actor is None
        or not actor.is_authenticated
        or not actor.is_active
        or not actor.is_superuser
    ):
        raise PermissionDenied(
            "Solo el administrador central de Gestia puede "
            "activar o desactivar empresas y sucursales."
        )

def verificar_propietario_o_administrador(actor, empresa):
    """Solo Propietarios y Administradores de la empresa pueden cambiar su dominio."""

    if (
        actor is None
        or not actor.is_authenticated
        or not actor.is_active
    ):
        raise PermissionDenied(
            "Debés iniciar sesión para cambiar el dominio."
        )

    if actor.empresa_id != empresa.pk:
        raise PermissionDenied(
            "No tenés autorización para modificar el dominio de esta empresa."
        )

    if actor.rol not in (
        actor.Rol.PROPIETARIO,
        actor.Rol.ADMINISTRADOR,
    ):
        raise PermissionDenied(
            "Solo Propietarios y Administradores pueden cambiar el dominio."
        )

@transaction.atomic
def cambiar_dominio_empresa(*, empresa_id, actor, nuevo_subdominio):
    empresa = Empresa.objects.select_for_update().get(pk=empresa_id)

    verificar_propietario_o_administrador(actor, empresa)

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

    if DominioEmpresa.objects.filter(
        subdominio=nuevo_subdominio
    ).exists():
        raise ValidationError(
            "Ese subdominio ya está registrado o reservado."
        )

    with permitir_cambio_estado():
        dominio_anterior.vigente = False
        dominio_anterior.save(update_fields=["vigente"])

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

    return dominio_nuevo

def _registrar_cambio_estado(
    *,
    empresa,
    actor,
    estado_anterior,
    estado_nuevo,
    sucursal=None,
):

    verificar_administrador_central(actor)

    with permitir_registro_cambio_estado():
        RegistroCambioEstado.objects.create(
            empresa=empresa,
            sucursal=sucursal,
            actor=actor,
            estado_anterior=estado_anterior,
            estado_nuevo=estado_nuevo,
        )

@transaction.atomic
def registrar_empresa(*, datos_empresa, datos_sucursal, datos_dominio):

    with permitir_registro_empresa():
        empresa = Empresa.objects.create(**datos_empresa)

    with permitir_registro_sucursal():
        sucursal = Sucursal.objects.create(
            empresa=empresa,
            **datos_sucursal
        )

    with permitir_registro_dominio():
        dominio = DominioEmpresa.objects.create(
            empresa=empresa,
            subdominio=datos_dominio,
            vigente=True,
        )

    return empresa, sucursal, dominio

@transaction.atomic
def registrar_sucursal(*, empresa_id, datos_sucursal, actor):
    empresa = Empresa.objects.select_for_update().get(pk=empresa_id)

    verificar_propietario_o_administrador(
        actor,
        empresa,
    )

    if not empresa.activa:
        raise ValidationError(
            "No se pueden agregar sucursales a una empresa inactiva."
        )

    with permitir_registro_sucursal():
        sucursal = Sucursal.objects.create(
            empresa=empresa,
            **datos_sucursal,
        )

    return sucursal



@transaction.atomic
def desactivar_empresa(*, empresa_id, actor):
    verificar_administrador_central(actor)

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
    verificar_administrador_central(actor)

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
    verificar_administrador_central(actor)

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
    verificar_administrador_central(actor)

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

