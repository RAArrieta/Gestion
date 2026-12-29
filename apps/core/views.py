
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, logout
from django.http import HttpResponseNotFound
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.session_services import (
    ErrorInicioSesion,
    iniciar_sesion_exclusiva,
    liberar_sesion_activa,
)
from apps.businesses.domain_services import obtener_empresa_por_request
from apps.accounts.models import Usuario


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

    return render(request, "core/index.html")



def login(request):

    empresa = obtener_empresa_del_subdominio(request)

    if empresa is None:
        return HttpResponseNotFound("Empresa no encontrada.")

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