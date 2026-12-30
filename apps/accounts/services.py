
import secrets

from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction

from apps.businesses.models import Empresa

from .models import Usuario, autorizar_cambios_cuenta
from .managers import autorizar_cambios_bloqueo


@transaction.atomic
def desbloquear_usuario(*, usuario_id, actor):
    """
    Permite desbloquear usuarios mediante dos vías:

    - Propietario o Administrador activo de la misma empresa.
    - Superusuario central activo de Gestia.

    No modifica:
    - is_active
    - contraseña
    - rol
    """

    # Primero verificamos si quien solicita el desbloqueo
    # es un superusuario central activo.
    administrador_central = (
        Usuario.objects
        .select_for_update()
        .filter(
            pk=getattr(actor, "pk", None),
            is_active=True,
            is_superuser=True,
            is_staff=True,
            empresa__isnull=True,
        )
        .first()
    )

    if administrador_central is not None:

        # El superusuario central puede desbloquear
        # usuarios pertenecientes a cualquier empresa.
        usuario = (
            Usuario.objects
            .select_for_update()
            .filter(
                pk=usuario_id,
                empresa__isnull=False,
            )
            .first()
        )

    else:

        # Si no es superusuario central, verificamos
        # que sea Propietario o Administrador de su empresa.
        responsable = (
            Usuario.objects
            .select_for_update()
            .filter(
                pk=getattr(actor, "pk", None),
                is_active=True,
                empresa__isnull=False,
                empresa__activa=True,
                rol__in=[
                    Usuario.Rol.PROPIETARIO,
                    Usuario.Rol.ADMINISTRADOR,
                ],
            )
            .first()
        )

        if responsable is None:
            raise PermissionDenied(
                "No tenés autorización para desbloquear usuarios."
            )

        usuario = (
            Usuario.objects
            .select_for_update()
            .filter(
                pk=usuario_id,
                empresa_id=responsable.empresa_id,
                empresa__activa=True,
            )
            .first()
        )

    if usuario is None:
        raise PermissionDenied(
            "No podés desbloquear el usuario indicado."
        )

    if not usuario.bloqueado_por_intentos:
        raise ValidationError(
            "El usuario no está bloqueado por intentos fallidos."
        )

    usuario.intentos_fallidos = 0
    usuario.bloqueado_por_intentos = False

    with autorizar_cambios_bloqueo():
        usuario.save(
            update_fields=[
                "intentos_fallidos",
                "bloqueado_por_intentos",
            ]
        )

    return usuario



@transaction.atomic
def cambiar_permiso_edicion_usuarios(
    *,
    administrador_id,
    actor,
    permitir,
):
    """
    Solamente el Propietario puede otorgar o quitar
    el permiso de edición de datos personales.
    """

    if not isinstance(permitir, bool):
        raise ValidationError(
            "El permiso debe ser verdadero o falso."
        )

    propietario = (
        Usuario.objects
        .select_for_update()
        .filter(
            pk=getattr(actor, "pk", None),
            is_active=True,
            empresa__isnull=False,
            empresa__activa=True,
            rol=Usuario.Rol.PROPIETARIO,
        )
        .first()
    )

    if propietario is None:
        raise PermissionDenied(
            "Solamente el Propietario puede administrar este permiso."
        )

    administrador = (
        Usuario.objects
        .select_for_update()
        .filter(
            pk=administrador_id,
            empresa_id=propietario.empresa_id,
            empresa__activa=True,
            rol=Usuario.Rol.ADMINISTRADOR,
        )
        .first()
    )

    if administrador is None:
        raise PermissionDenied(
            "El usuario indicado no es un Administrador de tu empresa."
        )

    administrador.puede_editar_datos_usuarios = permitir

    with autorizar_cambios_cuenta():
        administrador.save(
            update_fields=["puede_editar_datos_usuarios"]
        )

    return administrador


@transaction.atomic
def cambiar_permiso_creacion_usuarios(*, administrador_id, actor, permitir):

    if not isinstance(permitir, bool):
        raise ValidationError("El permiso debe ser verdadero o falso.")

    propietario = (
        Usuario.objects.select_for_update()
        .filter(
            pk=getattr(actor, "pk", None),
            is_active=True,
            empresa__isnull=False,
            empresa__activa=True,
            rol=Usuario.Rol.PROPIETARIO,
        )
        .first()
    )
    if propietario is None:
        raise PermissionDenied(
            "Solo un Propietario activo puede administrar este permiso."
        )

    administrador = (
        Usuario.objects.select_for_update()
        .filter(
            pk=administrador_id,
            empresa_id=propietario.empresa_id,
            empresa__activa=True,
            is_active=True,
            rol=Usuario.Rol.ADMINISTRADOR,
        )
        .first()
    )

    if administrador is None:
        raise PermissionDenied(
            "El usuario seleccionado no es un Administrador de tu empresa."
        )

    # Actualizamos exclusivamente el permiso de creación.
    administrador.puede_crear_usuarios = permitir
    with autorizar_cambios_cuenta():
        administrador.save(update_fields=["puede_crear_usuarios"])

    return administrador



@transaction.atomic
def cambiar_permiso_activar_desactivar_usuarios(*, administrador_id, actor, permitir):
    """Solo el Propietario activo puede conceder o retirar este permiso."""
    if not isinstance(permitir, bool):
        raise ValidationError("El permiso debe ser verdadero o falso.")

    propietario = (
        Usuario.objects.select_for_update()
        .filter(
            pk=getattr(actor, "pk", None),
            is_active=True,
            empresa__isnull=False,
            empresa__activa=True,
            rol=Usuario.Rol.PROPIETARIO,
        )
        .first()
    )
    if propietario is None:
        raise PermissionDenied("Solo un Propietario activo puede administrar este permiso.")

    administrador = (
        Usuario.objects.select_for_update()
        .filter(
            pk=administrador_id,
            empresa_id=propietario.empresa_id,
            empresa__activa=True,
            is_active=True,
            rol=Usuario.Rol.ADMINISTRADOR,
        )
        .first()
    )
    if administrador is None:
        raise PermissionDenied("El usuario seleccionado no es un Administrador activo de tu empresa.")

    administrador.puede_activar_desactivar_usuarios = permitir
    with autorizar_cambios_cuenta():
        administrador.save(update_fields=["puede_activar_desactivar_usuarios"])
    return administrador


@transaction.atomic
def cambiar_estado_usuario(*, usuario_id, actor, activar):
    """Cambia el estado de una cuenta y protege al último Propietario activo."""
    if not isinstance(activar, bool):
        raise ValidationError("El estado solicitado no es válido.")

    responsable = (
        Usuario.objects.select_for_update()
        .filter(pk=getattr(actor, "pk", None), is_active=True)
        .first()
    )
    if responsable is None:
        raise PermissionDenied("La cuenta que solicita la operación no está activa o no existe.")

    es_central = responsable.is_superuser and responsable.is_staff and responsable.empresa_id is None

    if es_central:
        usuario = (
            Usuario.objects.select_for_update()
            .filter(pk=usuario_id, empresa__isnull=False)
            .first()
        )
        if usuario is None:
            raise PermissionDenied("No podés gestionar la cuenta indicada.")
        empresa = Empresa.objects.select_for_update().filter(pk=usuario.empresa_id).first()
    else:
        if (
            responsable.empresa_id is None
            or responsable.rol not in (Usuario.Rol.PROPIETARIO, Usuario.Rol.ADMINISTRADOR)
        ):
            raise PermissionDenied("No tenés autorización para gestionar cuentas.")

        empresa = Empresa.objects.select_for_update().filter(
            pk=responsable.empresa_id, activa=True
        ).first()
        if empresa is None:
            raise PermissionDenied("La empresa no está activa.")

        usuario = (
            Usuario.objects.select_for_update()
            .filter(pk=usuario_id, empresa_id=empresa.pk)
            .first()
        )
        if usuario is None:
            raise PermissionDenied("No podés gestionar cuentas de otra empresa.")

        if responsable.rol == Usuario.Rol.ADMINISTRADOR and (
            not responsable.puede_activar_desactivar_usuarios
            or usuario.rol != Usuario.Rol.EMPLEADO
        ):
            raise PermissionDenied("El Administrador solo puede gestionar Empleados y necesita el permiso del Propietario.")

    if empresa is None:
        raise PermissionDenied("No se pudo verificar la empresa de la cuenta.")

    if usuario.is_active == activar:
        raise ValidationError("La cuenta ya se encuentra en ese estado.")

    if not activar and usuario.rol == Usuario.Rol.PROPIETARIO:
        propietarios_activos = Usuario.objects.filter(
            empresa_id=empresa.pk,
            rol=Usuario.Rol.PROPIETARIO,
            is_active=True,
        ).count()
        if propietarios_activos <= 1:
            raise PermissionDenied("No se puede desactivar al último Propietario activo de la empresa.")

    usuario.is_active = activar
    campos = ["is_active"]
    if not activar:
        usuario.sesion_activa = None
        campos.append("sesion_activa")

    with autorizar_cambios_cuenta():
        usuario.save(update_fields=campos)

    return usuario


def activar_usuario(*, usuario_id, actor):
    return cambiar_estado_usuario(usuario_id=usuario_id, actor=actor, activar=True)


def desactivar_usuario(*, usuario_id, actor):
    return cambiar_estado_usuario(usuario_id=usuario_id, actor=actor, activar=False)


@transaction.atomic
def editar_datos_usuario(
    *,
    usuario_id,
    actor,
    first_name,
    last_name,
    email,
):
    """
    Edita exclusivamente nombre, apellido y correo electrónico.

    Propietario:
        Puede editar cualquier usuario de su empresa.

    Administrador:
        Necesita autorización expresa del Propietario
        y solamente puede editar Empleados.
    """

    responsable = (
        Usuario.objects
        .select_for_update()
        .filter(
            pk=getattr(actor, "pk", None),
            is_active=True,
            empresa__isnull=False,
            empresa__activa=True,
            rol__in=[
                Usuario.Rol.PROPIETARIO,
                Usuario.Rol.ADMINISTRADOR,
            ],
        )
        .first()
    )

    if responsable is None:
        raise PermissionDenied(
            "No tenés autorización para editar usuarios."
        )

    usuario = (
        Usuario.objects
        .select_for_update()
        .filter(
            pk=usuario_id,
            empresa_id=responsable.empresa_id,
            empresa__activa=True,
        )
        .first()
    )

    if usuario is None:
        raise PermissionDenied(
            "No podés editar usuarios de otra empresa."
        )

    if responsable.rol == Usuario.Rol.ADMINISTRADOR:
        if (
            not responsable.puede_editar_datos_usuarios
            or usuario.rol != Usuario.Rol.EMPLEADO
        ):
            raise PermissionDenied(
                "No tenés autorización para editar este usuario."
            )

    datos = {
        "first_name": first_name,
        "last_name": last_name,
        "email": email,
    }

    for campo, valor in datos.items():
        if not isinstance(valor, str):
            raise ValidationError(
                "Los datos personales deben ser texto."
            )

        datos[campo] = valor.strip()

    if len(datos["first_name"]) > 150:
        raise ValidationError(
            "El nombre no puede superar los 150 caracteres."
        )

    if len(datos["last_name"]) > 150:
        raise ValidationError(
            "El apellido no puede superar los 150 caracteres."
        )

    if len(datos["email"]) > 254:
        raise ValidationError(
            "El correo electrónico es demasiado largo."
        )

    if datos["email"]:
        validate_email(datos["email"])

    usuario.first_name = datos["first_name"]
    usuario.last_name = datos["last_name"]
    usuario.email = datos["email"]

    usuario.save(
        update_fields=[
            "first_name",
            "last_name",
            "email",
        ]
    )

    return usuario


@transaction.atomic
def crear_usuario(
    *,
    actor,
    username,
    first_name="",
    last_name="",
    email="",
    rol,
):
    """
    Crea un usuario empresarial y genera una contraseña temporal.

    Propietario:
        Puede crear Propietarios, Administradores y Empleados.

    Administrador:
        Necesita permiso expreso y solamente puede crear Empleados.

    El usuario deberá cambiar su contraseña en el primer ingreso.
    """

    # Verificamos al responsable directamente en la base de datos.
    responsable = (
        Usuario.objects
        .select_for_update()
        .filter(
            pk=getattr(actor, "pk", None),
            is_active=True,
            empresa__isnull=False,
            empresa__activa=True,
            rol__in=[
                Usuario.Rol.PROPIETARIO,
                Usuario.Rol.ADMINISTRADOR,
            ],
        )
        .first()
    )

    if responsable is None:
        raise PermissionDenied(
            "No tenés autorización para crear usuarios."
        )

    # Verificamos el rol solicitado.
    if rol not in Usuario.Rol.values:
        raise ValidationError(
            "El rol seleccionado no es válido."
        )

    if responsable.rol == Usuario.Rol.ADMINISTRADOR:

        if not responsable.puede_crear_usuarios:
            raise PermissionDenied(
                "No tenés permiso para crear usuarios."
            )

        if rol != Usuario.Rol.EMPLEADO:
            raise PermissionDenied(
                "Los Administradores solamente pueden crear Empleados."
            )

    # Validamos el nombre de usuario.
    if not isinstance(username, str):
        raise ValidationError(
            "El nombre de usuario debe ser texto."
        )

    username = username.strip()

    if not username:
        raise ValidationError(
            "El nombre de usuario es obligatorio."
        )

    if len(username) > 150:
        raise ValidationError(
            "El nombre de usuario no puede superar los 150 caracteres."
        )

    UnicodeUsernameValidator()(username)

    # Validamos los datos personales.
    datos = {
        "first_name": first_name,
        "last_name": last_name,
        "email": email,
    }

    for campo, valor in datos.items():
        if not isinstance(valor, str):
            raise ValidationError(
                "Los datos personales deben ser texto."
            )

        datos[campo] = valor.strip()

    if len(datos["first_name"]) > 150:
        raise ValidationError("El nombre es demasiado largo.")

    if len(datos["last_name"]) > 150:
        raise ValidationError("El apellido es demasiado largo.")

    if len(datos["email"]) > 254:
        raise ValidationError("El correo electrónico es demasiado largo.")

    if datos["email"]:
        validate_email(datos["email"])

    # Verificamos que el nombre no exista en la empresa.
    if Usuario.objects.filter(
        empresa_id=responsable.empresa_id,
        username=username,
    ).exists():
        raise ValidationError(
            "Ya existe un usuario con ese nombre en tu empresa."
        )

    # Generamos una contraseña temporal segura.
    contrasena_temporal = secrets.token_urlsafe(24)

    usuario_nuevo = Usuario(
        username=username,
        empresa_id=responsable.empresa_id,
        rol=rol,
        first_name=datos["first_name"],
        last_name=datos["last_name"],
        email=datos["email"],
    )

    # Validamos la contraseña temporal.
    validate_password(contrasena_temporal, user=usuario_nuevo)

    # Creamos la cuenta.
    try:
        with transaction.atomic():
            usuario_nuevo = Usuario.objects.create_user(
                username=username,
                password=contrasena_temporal,
                empresa=responsable.empresa,
                rol=rol,
                first_name=datos["first_name"],
                last_name=datos["last_name"],
                email=datos["email"],
                is_active=True,
                is_staff=False,
                is_superuser=False,
                intentos_fallidos=0,
                bloqueado_por_intentos=False,
                puede_editar_datos_usuarios=False,
                puede_crear_usuarios=False,
                debe_cambiar_password=True,
            )

    except IntegrityError:
        raise ValidationError(
            "Ya existe un usuario con ese nombre en tu empresa."
        )

    # Devolvemos el usuario y la contraseña temporal.
    return usuario_nuevo, contrasena_temporal

@transaction.atomic
def restablecer_password_usuario(*, usuario_id, actor):

    # Primero verificamos si quien solicita la operación
    # es un Superusuario central activo.
    superusuario = (
        Usuario.objects
        .select_for_update()
        .filter(
            pk=getattr(actor, "pk", None),
            is_active=True,
            is_superuser=True,
            is_staff=True,
            empresa__isnull=True,
        )
        .first()
    )

    # Si es Superusuario central, puede actuar sobre
    # cualquier usuario empresarial.
    if superusuario is not None:

        usuario = (
            Usuario.objects
            .select_for_update()
            .filter(
                pk=usuario_id,
                empresa__isnull=False,
            )
            .first()
        )

    else:

        # Si no es Superusuario central, verificamos
        # los permisos empresariales habituales.
        responsable = (
            Usuario.objects
            .select_for_update()
            .filter(
                pk=getattr(actor, "pk", None),
                is_active=True,
                empresa__isnull=False,
                empresa__activa=True,
                rol__in=[
                    Usuario.Rol.PROPIETARIO,
                    Usuario.Rol.ADMINISTRADOR,
                ],
            )
            .first()
        )

        if responsable is None:
            raise PermissionDenied(
                "No tenés autorización para restablecer contraseñas."
            )

        usuario = (
            Usuario.objects
            .select_for_update()
            .filter(
                pk=usuario_id,
                empresa_id=responsable.empresa_id,
            )
            .first()
        )

        if usuario is not None:

            if usuario.pk == responsable.pk:
                raise PermissionDenied(
                    "No podés restablecer tu propia contraseña desde esta opción."
                )

            if (
                responsable.rol == Usuario.Rol.ADMINISTRADOR
                and usuario.rol != Usuario.Rol.EMPLEADO
            ):
                raise PermissionDenied(
                    "Los Administradores solamente pueden restablecer "
                    "contraseñas de Empleados."
                )

    if usuario is None:
        raise PermissionDenied(
            "No se encontró un usuario empresarial autorizado."
        )

    # Generamos una contraseña temporal segura.
    contrasena_temporal = secrets.token_urlsafe(24)

    validate_password(contrasena_temporal, user=usuario)

    usuario.set_password(contrasena_temporal)
    usuario.debe_cambiar_password = True
    # El restablecimiento invalida la sesión anterior y exige nuevo ingreso.
    usuario.sesion_activa = None

    usuario.save(
        update_fields=[
            "password",
            "debe_cambiar_password",
            "sesion_activa",
        ]
    )

    return usuario, contrasena_temporal


@transaction.atomic
def cambiar_permiso_asignar_sucursales(*, administrador_id, actor, permitir):
    """Solo el Propietario activo puede conceder o retirar este permiso."""
    if not isinstance(permitir, bool):
        raise ValidationError("El permiso debe ser verdadero o falso.")
    propietario = Usuario.objects.select_for_update().filter(
        pk=getattr(actor, "pk", None), is_active=True,
        empresa__isnull=False, empresa__activa=True,
        rol=Usuario.Rol.PROPIETARIO,
    ).first()
    if propietario is None:
        raise PermissionDenied("Solo un Propietario activo puede administrar este permiso.")
    administrador = Usuario.objects.select_for_update().filter(
        pk=administrador_id, empresa_id=propietario.empresa_id,
        empresa__activa=True, is_active=True, rol=Usuario.Rol.ADMINISTRADOR,
    ).first()
    if administrador is None:
        raise PermissionDenied("El usuario seleccionado no es un Administrador activo de tu empresa.")
    administrador.puede_asignar_sucursales = permitir
    with autorizar_cambios_cuenta():
        administrador.save(update_fields=["puede_asignar_sucursales"])
    return administrador


@transaction.atomic
def desbloquear_selector_sucursales(*, usuario_id, actor):
    """Desbloquea el selector tras la intervención de un responsable autorizado."""
    responsable = Usuario.objects.select_for_update().filter(
        pk=getattr(actor, "pk", None), is_active=True,
        empresa__isnull=False, empresa__activa=True,
        rol__in=[Usuario.Rol.PROPIETARIO, Usuario.Rol.ADMINISTRADOR],
    ).first()
    if responsable is None:
        raise PermissionDenied("No tenés autorización para desbloquear selectores de sucursales.")
    if responsable.rol == Usuario.Rol.ADMINISTRADOR and not responsable.puede_asignar_sucursales:
        raise PermissionDenied("Necesitás el permiso para asignar sucursales para desbloquear este selector.")
    usuario = Usuario.objects.select_for_update().filter(
        pk=usuario_id, empresa_id=responsable.empresa_id, empresa__activa=True,
    ).first()
    if usuario is None:
        raise PermissionDenied("El usuario indicado no pertenece a tu empresa.")
    if not usuario.selector_bloqueado:
        raise ValidationError("El selector de este usuario no está bloqueado.")
    usuario.intentos_cambio_sucursal = 0
    usuario.selector_bloqueado = False
    with autorizar_cambios_bloqueo():
        usuario.save(update_fields=["intentos_cambio_sucursal", "selector_bloqueado"])
    return usuario


@transaction.atomic
def cambiar_permiso_crear_sucursales(*, administrador_id, actor, permitir):
    """Solo el Propietario activo puede delegar la creación de sucursales."""
    if not isinstance(permitir, bool):
        raise ValidationError("El permiso debe ser verdadero o falso.")
    propietario = Usuario.objects.select_for_update().filter(
        pk=getattr(actor, "pk", None), is_active=True,
        empresa__isnull=False, empresa__activa=True,
        rol=Usuario.Rol.PROPIETARIO,
    ).first()
    if propietario is None:
        raise PermissionDenied("Solo un Propietario activo puede administrar este permiso.")
    administrador = Usuario.objects.select_for_update().filter(
        pk=administrador_id, empresa_id=propietario.empresa_id,
        empresa__activa=True, is_active=True, rol=Usuario.Rol.ADMINISTRADOR,
    ).first()
    if administrador is None:
        raise PermissionDenied("El usuario seleccionado no es un Administrador activo de tu empresa.")
    administrador.puede_crear_sucursales = permitir
    with autorizar_cambios_cuenta():
        administrador.save(update_fields=["puede_crear_sucursales"])
    return administrador


@transaction.atomic
def cambiar_permiso_cambiar_dominio(*, administrador_id, actor, permitir):
    """Solo el Propietario activo puede delegar el cambio de dominio."""
    if not isinstance(permitir, bool):
        raise ValidationError("El permiso debe ser verdadero o falso.")
    propietario = Usuario.objects.select_for_update().filter(
        pk=getattr(actor, "pk", None), is_active=True,
        empresa__isnull=False, empresa__activa=True,
        rol=Usuario.Rol.PROPIETARIO,
    ).first()
    if propietario is None:
        raise PermissionDenied("Solo un Propietario activo puede administrar este permiso.")
    administrador = Usuario.objects.select_for_update().filter(
        pk=administrador_id, empresa_id=propietario.empresa_id,
        empresa__activa=True, is_active=True, rol=Usuario.Rol.ADMINISTRADOR,
    ).first()
    if administrador is None:
        raise PermissionDenied("El usuario seleccionado no es un Administrador activo de tu empresa.")
    administrador.puede_cambiar_dominio = permitir
    with autorizar_cambios_cuenta():
        administrador.save(update_fields=["puede_cambiar_dominio"])
    return administrador
