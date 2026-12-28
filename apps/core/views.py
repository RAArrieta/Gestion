
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, logout
from django.http import HttpResponseNotFound
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.models import Usuario
from apps.accounts.session_services import (
    ErrorInicioSesion,
    iniciar_sesion_exclusiva,
    liberar_sesion_activa,
)
from apps.businesses.models import DominioEmpresa


def obtener_empresa_del_subdominio(request):

    dominio_base = settings.GESTIA_DOMINIO_BASE.lower()
    host = request.get_host().split(":")[0].lower()

    # El host debe terminar con el dominio base.
    if not host.endswith(f".{dominio_base}"):
        return None

    subdominio = host[:-len(f".{dominio_base}")]

    if not subdominio or "." in subdominio:
        return None

    dominio = DominioEmpresa.objects.select_related(
        "empresa"
    ).filter(
        subdominio=subdominio,
        vigente=True,
        empresa__activa=True,
    ).first()

    if dominio is None:
        return None

    return dominio.empresa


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

        usuario_empresa = Usuario.objects.filter(
            username=username,
            empresa=empresa,
        ).first()

        if usuario_empresa and usuario_empresa.bloqueado_por_intentos:
            messages.error(request, "Usuario bloqueado.")
        else:
            messages.error(request, "Usuario o contraseña incorrectos.")

    return render(request, "core/login.html")


@require_POST
def cerrar_sesion(request):

    cerrar_sesion_actual(request)

    return redirect("core:login")
