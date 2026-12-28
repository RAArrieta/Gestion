
import uuid

from django.contrib.auth import login as auth_login
from django.contrib.auth import logout
from django.contrib.sessions.models import Session
from django.db import DatabaseError, models, transaction
from django.utils import timezone

from apps.accounts.models import Usuario


class ErrorInicioSesion(Exception):
    """Error al registrar una sesión exclusiva."""


class _RegistroSesionFallido(Exception):
    """La sesión no pudo confirmarse correctamente."""


def sesion_sigue_vigente(clave_sesion):
    """
    Comprueba si existe una sesión en la base de datos
    y si todavía no alcanzó su fecha de expiración.
    """

    if not clave_sesion:
        return False

    return Session.objects.filter(
        session_key=clave_sesion,
        expire_date__gt=timezone.now()
    ).exists()


def iniciar_sesion_exclusiva(request, usuario):
    """
    Permite iniciar sesión solamente si el usuario
    no tiene otra sesión vigente.

    La reserva, el inicio de sesión y el registro de
    la clave definitiva se realizan en una transacción.
    """

    token_reserva = f"r:{uuid.uuid4().hex}"
    intento_login = False

    try:
        with transaction.atomic():

            sesiones_vigentes = Session.objects.filter(
                expire_date__gt=timezone.now()
            ).values("session_key")

            puede_reservar = (
                models.Q(sesion_activa__isnull=True)
                | models.Q(sesion_activa="")
                | (
                    ~models.Q(sesion_activa__startswith="r:")
                    & ~models.Q(sesion_activa__in=sesiones_vigentes)
                )
            )

            actualizado = Usuario.objects.filter(
                pk=usuario.pk
            ).filter(
                puede_reservar
            ).update(
                sesion_activa=token_reserva
            )

            # Ya existe otra sesión activa o una reserva en curso.
            if actualizado != 1:
                return False

            # Django inicia la sesión y genera su clave definitiva.
            intento_login = True
            auth_login(request, usuario)

            # Guardamos la sesión en la base de datos.
            request.session.save()

            clave_sesion = request.session.session_key

            if not clave_sesion:
                raise _RegistroSesionFallido

            # Reemplazamos la reserva por la clave definitiva.
            confirmado = Usuario.objects.filter(
                pk=usuario.pk,
                sesion_activa=token_reserva
            ).update(
                sesion_activa=clave_sesion
            )

            if confirmado != 1:
                raise _RegistroSesionFallido

    except _RegistroSesionFallido:
        if intento_login:
            logout(request)
        return False

    except DatabaseError as error:
        if intento_login:
            logout(request)

        raise ErrorInicioSesion(
            "No se pudo registrar la sesión por un problema "
            "de base de datos."
        ) from error

    except Exception:
        if intento_login:
            logout(request)
        raise

    return True


def liberar_sesion_activa(usuario, clave_sesion):
    """
    Libera la sesión activa del usuario únicamente
    si la clave coincide con la sesión que se está cerrando.
    """

    if not clave_sesion:
        return False

    return Usuario.objects.filter(
        pk=usuario.pk,
        sesion_activa=clave_sesion
    ).update(
        sesion_activa=None
    ) == 1
