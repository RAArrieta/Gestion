
from django.conf import settings
from django.contrib.auth.hashers import check_password
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from django.contrib import messages
from django.contrib.auth import authenticate, logout
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseNotFound
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.session_services import (
    ErrorInicioSesion,
    iniciar_sesion_exclusiva,
    liberar_sesion_activa,
)
from apps.businesses.domain_services import obtener_empresa_por_request
from apps.accounts.models import Usuario, autorizar_cambios_cuenta
from apps.accounts.managers import autorizar_cambios_bloqueo
from apps.businesses.models import Sucursal, AsignacionSucursal, RegistroCambioSucursal
from apps.businesses.assignment_guards import permitir_cambio_selector_sucursal


def obtener_empresa_del_subdominio(request):
    return obtener_empresa_por_request(request)


def cerrar_sesion_actual(request):
    """
    Libera el registro de sesión únicamente si corresponde
    a la sesión actual y luego cierra la sesión de Django.
    """

    usuario = request.user
    clave_sesion = request.session.session_key

    if usuario.is_authenticated:
        liberar_sesion_activa(usuario, clave_sesion)

    logout(request)


def sucursales_disponibles(usuario):
    """Devuelve únicamente sucursales activas permitidas para la cuenta."""
    if usuario.empresa_id is None or not usuario.empresa.activa:
        return Sucursal.objects.none()
    sucursales = Sucursal.objects.filter(empresa_id=usuario.empresa_id, activa=True)
    if usuario.rol == Usuario.Rol.PROPIETARIO:
        return sucursales.order_by("nombre")
    ids = AsignacionSucursal.objects.filter(
        usuario_id=usuario.pk, activa=True, sucursal__activa=True,
        sucursal__empresa_id=usuario.empresa_id, sucursal__empresa__activa=True,
    ).values_list("sucursal_id", flat=True)
    return sucursales.filter(pk__in=ids).order_by("nombre")


def _guardar_sucursal_actual(usuario, sucursal):
    usuario.sucursal_actual = sucursal
    with autorizar_cambios_cuenta():
        usuario.save(update_fields=["sucursal_actual"])


def home(request):

    empresa = obtener_empresa_del_subdominio(request)

    if empresa is None:
        return HttpResponseNotFound("Empresa no encontrada.")

    if not request.user.is_authenticated:
        return redirect("core:login")

    if (
        not request.user.is_active
        or request.user.empresa_id != empresa.id
    ):
        cerrar_sesion_actual(request)
        return redirect("core:login")

    sucursales = sucursales_disponibles(request.user)
    if not sucursales.exists():
        return render(request, "core/sin_sucursales.html", status=403)
    sucursal_actual = sucursales.filter(pk=request.user.sucursal_actual_id).first()
    if sucursal_actual is None:
        sucursal_actual = sucursales.first()
        _guardar_sucursal_actual(request.user, sucursal_actual)
    return render(request, "core/index.html", {
        "sucursales_disponibles": sucursales,
        "sucursal_actual": sucursal_actual,
    })



def login(request):

    empresa = obtener_empresa_del_subdominio(request)

    if empresa is None:
        return HttpResponseNotFound("Empresa no encontrada.")

    if request.GET.get("dominio_actualizado") == "1":
        messages.success(
            request,
            "El dominio de tu empresa fue actualizado. Iniciá sesión con tus credenciales.",
        )

    if request.user.is_authenticated:

        if (
            request.user.is_active
            and request.user.empresa_id == empresa.id
        ):
            if request.user.debe_cambiar_password:
                return redirect("accounts:cambiar_password_inicial")

            return redirect("core:home")

        cerrar_sesion_actual(request)

    if request.method == "POST":

        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")

        usuario = authenticate(
            request,
            username=username,
            password=password,
        )

        if usuario is not None and usuario.empresa_id == empresa.id:

            try:
                sesion_iniciada = iniciar_sesion_exclusiva(
                    request,
                    usuario,
                )

            except ErrorInicioSesion:
                messages.error(
                    request,
                    "No se pudo iniciar sesión por un problema "
                    "temporal. Intentá nuevamente."
                )
                return render(request, "core/login.html")

            if not sesion_iniciada:
                messages.error(
                    request,
                    "Este usuario ya tiene una sesión activa. "
                    "Cerrá la sesión anterior o esperá a que expire."
                )
                return render(request, "core/login.html")

            if usuario.debe_cambiar_password:
                return redirect("accounts:cambiar_password_inicial")

            return redirect("core:home")

        usuario_bloqueado = Usuario.objects.filter(
            username=username,
            empresa=empresa,
            bloqueado_por_intentos=True,
        ).exists()

        if usuario_bloqueado:
            messages.error(
                request,
                "Usuario bloqueado. Contactá al Propietario "
                "o Administrador de tu empresa."
            )
        else:
            messages.error(
                request,
                "Usuario o contraseña incorrectos."
            )

    return render(request, "core/login.html")

@require_POST
def cerrar_sesion(request):
    cerrar_sesion_actual(request)
    return redirect("core:login")

@login_required(login_url="core:login")
@transaction.atomic
def seleccionar_sucursal(request):
    usuario = Usuario.objects.select_for_update().get(pk=request.user.pk)
    sucursales = sucursales_disponibles(usuario)

    cantidad_sucursales = sucursales.count()
    if cantidad_sucursales == 0:
        return redirect("core:sin_sucursales")
    if cantidad_sucursales == 1:
        unica_sucursal = sucursales.first()
        if usuario.sucursal_actual_id != unica_sucursal.pk:
            _guardar_sucursal_actual(usuario, unica_sucursal)
        return redirect("core:home")

    if usuario.selector_bloqueado:
        messages.error(
            request,
            "El selector está bloqueado por tres intentos fallidos. "
            "Solicitá al Propietario o a un Administrador autorizado que lo desbloquee.",
        )
        return render(request, "core/seleccionar_sucursal.html", {
            "sucursales": sucursales,
            "bloqueado": True,
            "puede_reactivar_propio_selector": (
                usuario.rol == Usuario.Rol.PROPIETARIO
                or (
                    usuario.rol == Usuario.Rol.ADMINISTRADOR
                    and usuario.puede_asignar_sucursales
                )
            ),
        })

    if not sucursales.exists():
        return render(request, "core/sin_sucursales.html", status=403)

    if request.method == "POST":
        sucursal = sucursales.filter(pk=request.POST.get("sucursal_id")).first()
        password = request.POST.get("password", "")
        if sucursal is None:
            messages.error(request, "La sucursal seleccionada no está disponible para tu usuario.")
        elif not check_password(password, usuario.password):
            usuario.intentos_cambio_sucursal += 1
            campos = ["intentos_cambio_sucursal"]
            if usuario.intentos_cambio_sucursal >= 3:
                usuario.intentos_cambio_sucursal = 0
                usuario.selector_bloqueado = True
                campos.append("selector_bloqueado")
            with autorizar_cambios_bloqueo():
                usuario.save(update_fields=campos)
            if usuario.selector_bloqueado:
                messages.error(
                    request,
                    "Alcanzaste los tres intentos fallidos. El selector quedó bloqueado. "
                    "Solicitá el desbloqueo a un responsable autorizado.",
                )
            else:
                messages.error(
                    request,
                    f"Contraseña incorrecta. Te quedan {3 - usuario.intentos_cambio_sucursal} intento(s).",
                )
        else:
            usuario.intentos_cambio_sucursal = 0
            with autorizar_cambios_bloqueo():
                usuario.save(update_fields=["intentos_cambio_sucursal"])
            sucursal_anterior = usuario.sucursal_actual
            _guardar_sucursal_actual(usuario, sucursal)
            with permitir_cambio_selector_sucursal():
                RegistroCambioSucursal.objects.create(
                    empresa_id=usuario.empresa_id,
                    usuario=usuario,
                    sucursal_anterior=sucursal_anterior,
                    sucursal_nueva=sucursal,
                )
            messages.success(request, f"Ahora estás trabajando en {sucursal.nombre}.")
            return redirect("core:home")

    return render(request, "core/seleccionar_sucursal.html", {
        "sucursales": sucursales,
        "bloqueado": False,
        "sucursal_actual": usuario.sucursal_actual,
    })


@login_required(login_url="core:login")
def sin_sucursales(request):
    """Pantalla de bloqueo operativo cuando no hay sucursales disponibles."""
    if request.user.empresa_id is None:
        return redirect("core:home")
    if sucursales_disponibles(request.user).exists():
        return redirect("core:home")
    response = render(request, "core/sin_sucursales.html", status=403)
    response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response
