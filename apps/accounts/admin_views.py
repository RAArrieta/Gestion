
from django.contrib import admin
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth import REDIRECT_FIELD_NAME
from django.contrib.auth.decorators import login_not_required
from django.contrib.auth.views import LoginView, LogoutView
from django.http import HttpResponseRedirect
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.cache import never_cache

from apps.accounts.session_services import (
    ErrorInicioSesion,
    iniciar_sesion_exclusiva,
    liberar_sesion_activa,
)


def es_administrador_central(usuario):
    return (
        usuario.is_authenticated
        and usuario.is_active
        and usuario.is_superuser
        and usuario.is_staff
        and usuario.empresa_id is None
    )


class LoginCentralExclusivoView(LoginView):

    authentication_form = AdminAuthenticationForm
    template_name = "admin/login.html"

    def form_valid(self, form):

        usuario = form.get_user()

        if not es_administrador_central(usuario):
            form.add_error(
                None,
                "No tenés autorización para ingresar al administrador central."
            )
            return self.form_invalid(form)

        try:
            sesion_iniciada = iniciar_sesion_exclusiva(
                self.request,
                usuario,
            )

        except ErrorInicioSesion:
            form.add_error(
                None,
                "No se pudo iniciar sesión por un problema temporal. "
                "Intentá nuevamente."
            )
            return self.form_invalid(form)

        if not sesion_iniciada:
            form.add_error(
                None,
                "Este usuario ya tiene una sesión activa. "
                "Cerrá la sesión anterior o esperá a que expire."
            )
            return self.form_invalid(form)

        return HttpResponseRedirect(self.get_success_url())


class LogoutCentralExclusivoView(LogoutView):

    def post(self, request, *args, **kwargs):

        usuario = request.user

        if not es_administrador_central(usuario):

            if usuario.is_authenticated and usuario.empresa_id is not None:
                return redirect("core:home")

            return redirect("admin:login")

        clave_sesion = request.session.session_key

        liberar_sesion_activa(usuario, clave_sesion)

        return super().post(request, *args, **kwargs)


@never_cache
@login_not_required
def login_central(request):

    vista_login = LoginView()
    vista_login.request = request

    redirect_url = (
        vista_login.get_redirect_url()
        or reverse("admin:index", current_app=admin.site.name)
    )

    if request.method == "GET" and es_administrador_central(request.user):
        return HttpResponseRedirect(redirect_url)

    contexto = {
        **admin.site.each_context(request),
        "title": "Log in",
        "subtitle": None,
        "app_path": request.get_full_path(),
        "username": request.user.get_username(),
    }

    if (
        REDIRECT_FIELD_NAME not in request.GET
        and REDIRECT_FIELD_NAME not in request.POST
    ):
        contexto[REDIRECT_FIELD_NAME] = reverse(
            "admin:index",
            current_app=admin.site.name,
        )

    request.current_app = admin.site.name

    return LoginCentralExclusivoView.as_view(
        extra_context=contexto,
        success_url=reverse("admin:index"),
    )(request)


@never_cache
@login_not_required
def logout_central(request):

    contexto = {
        **admin.site.each_context(request),
        "has_permission": False,
    }

    request.current_app = admin.site.name

    return LogoutCentralExclusivoView.as_view(
        extra_context=contexto,
        template_name="admin/logged_out.html",
        next_page=reverse("admin:index"),
    )(request)
