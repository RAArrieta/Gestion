
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login as auth_login, logout
from django.http import HttpResponseNotFound
from django.shortcuts import redirect, render

from apps.accounts.models import Usuario
from apps.businesses.models import DominioEmpresa


def obtener_empresa_del_subdominio(request):

    dominio_base = settings.GESTIA_DOMINIO_BASE.lower()
    host = request.get_host().split(":")[0].lower()

    # El host debe terminar con el dominio base.
    if not host.endswith(f".{dominio_base}"):
        return None

    # Extraemos el subdominio.
    subdominio = host[:-len(f".{dominio_base}")]

    # Solo permitimos un único subdominio.
    if not subdominio or "." in subdominio:
        return None

    # Buscamos un dominio vigente perteneciente a una empresa activa.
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


def home(request):

    empresa = obtener_empresa_del_subdominio(request)

    if empresa is None:
        return HttpResponseNotFound("Empresa no encontrada.")

    if not request.user.is_authenticated:
        return redirect("core:login")

    if request.user.empresa_id != empresa.id:
        logout(request)
        return redirect("core:login")

    if not request.user.is_active:
        logout(request)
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

        logout(request)

    if request.method == "POST":

        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")

        usuario = authenticate(
            request,
            username=username,
            password=password,
        )

        if usuario is not None and usuario.empresa_id == empresa.id:

            auth_login(request, usuario)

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


def cerrar_sesion(request):

    logout(request)

    return redirect("core:login")
