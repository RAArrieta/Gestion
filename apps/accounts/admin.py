
from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import path, reverse

from .models import Usuario
from .services import (
    desbloquear_usuario,
    activar_usuario,
    desactivar_usuario,
    restablecer_password_usuario,
)


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):

    change_form_template = "admin/accounts/usuario_change_form.html"

    list_display = (
        "username",
        "email",
        "first_name",
        "last_name",
        "empresa",
        "rol",
        "is_active",
        "bloqueado_por_intentos",
        "intentos_fallidos",
        "is_staff",
    )

    list_filter = (
        "rol",
        "empresa",
        "is_active",
        "bloqueado_por_intentos",
        "is_staff",
    )

    search_fields = (
        "username",
        "email",
        "first_name",
        "last_name",
        "empresa__nombre",
    )

    ordering = ("username",)

    def get_urls(self):
        urls = super().get_urls()

        urls_personalizadas = [
            path(
                "<int:usuario_id>/restablecer-password/",
                self.admin_site.admin_view(
                    self.restablecer_password_vista
                ),
                name="accounts_usuario_restablecer_password",
            ),
        ]

        return urls_personalizadas + urls

    def restablecer_password_vista(self, request, usuario_id):

        # Solamente puede realizar esta operación
        # el Superusuario central activo.
        if not (
            request.user.is_active
            and request.user.is_superuser
            and request.user.is_staff
            and request.user.empresa_id is None
        ):
            raise PermissionDenied(
                "No tenés autorización para realizar esta operación."
            )

        usuario = get_object_or_404(
            Usuario,
            pk=usuario_id,
            empresa__isnull=False,
        )

        # Si confirma el restablecimiento.
        if request.method == "POST":

            try:
                usuario, contrasena_temporal = restablecer_password_usuario(
                    usuario_id=usuario.pk,
                    actor=request.user,
                )

            except ValidationError as error:
                self.message_user(
                    request,
                    error.messages[0],
                    messages.ERROR,
                )

                return redirect(
                    reverse(
                        "admin:accounts_usuario_change",
                        args=[usuario.pk],
                    )
                )

            response = render(
                request,
                "admin/accounts/usuario_password_restablecido.html",
                {
                    **self.admin_site.each_context(request),
                    "usuario": usuario,
                    "contrasena_temporal": contrasena_temporal,
                    "opts": self.model._meta,
                },
            )

            response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            response["Pragma"] = "no-cache"
            response["Expires"] = "0"

            return response

        if request.method != "GET":
            from django.http import HttpResponseNotAllowed
            return HttpResponseNotAllowed(["GET", "POST"])

        # Pantalla de confirmación.
        return render(
            request,
            "admin/accounts/usuario_confirmar_restablecimiento.html",
            {
                **self.admin_site.each_context(request),
                "usuario": usuario,
                "opts": self.model._meta,
            },
        )

    def change_view(self, request, object_id, form_url="", extra_context=None):

        extra_context = extra_context or {}

        usuario = self.get_object(request, object_id)

        mostrar_boton = (
            request.user.is_active
            and request.user.is_superuser
            and request.user.is_staff
            and request.user.empresa_id is None
            and usuario is not None
            and usuario.empresa_id is not None
        )

        extra_context["mostrar_boton_restablecer_password"] = mostrar_boton

        if mostrar_boton:
            extra_context["url_restablecer_password"] = reverse(
                "admin:accounts_usuario_restablecer_password",
                args=[usuario.pk],
            )

        return super().change_view(
            request,
            object_id,
            form_url,
            extra_context=extra_context,
        )

    list_select_related = ("empresa",)

    campos_sensibles_solo_lectura = (
        "username", "empresa", "rol", "is_active", "is_staff",
        "is_superuser", "groups", "user_permissions",
        "intentos_fallidos", "bloqueado_por_intentos",
        "puede_editar_datos_usuarios", "puede_crear_usuarios",
        "puede_activar_desactivar_usuarios", "puede_asignar_sucursales",
        "puede_crear_sucursales", "puede_cambiar_dominio",
        "debe_cambiar_password", "sesion_activa",
    )

    def _es_administrador_central(self, request):
        usuario = request.user
        return (
            usuario.is_authenticated and usuario.is_active
            and usuario.is_staff and usuario.is_superuser
            and usuario.empresa_id is None
        )

    def has_module_permission(self, request):
        return self._es_administrador_central(request)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return self._es_administrador_central(request)

    def has_delete_permission(self, request, obj=None):
        return False

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        return queryset if self._es_administrador_central(request) else queryset.none()

    def get_readonly_fields(self, request, obj=None):
        campos = list(super().get_readonly_fields(request, obj))
        campos.extend(self.campos_sensibles_solo_lectura)
        return tuple(dict.fromkeys(campos))

    fieldsets = UserAdmin.fieldsets + (
        ("Información de Gestia", {
            "fields": ("empresa", "rol"),
        }),
    )

    add_fieldsets = UserAdmin.add_fieldsets + (
        ("Información de Gestia", {
            "fields": ("empresa", "rol"),
        }),
    )

    actions = [
        "desbloquear_usuarios_seleccionados",
        "activar_usuarios_seleccionados",
        "desactivar_usuarios_seleccionados",
    ]

    def get_actions(self, request):
        actions = super().get_actions(request)

        # La acción solamente estará disponible
        # para el superusuario central activo.
        if not (
            request.user.is_active
            and request.user.is_superuser
            and request.user.is_staff
            and request.user.empresa_id is None
        ):
            for accion in self.actions:
                actions.pop(accion, None)

        return actions

    @admin.action(description="Desbloquear usuarios seleccionados")
    def desbloquear_usuarios_seleccionados(self, request, queryset):

        desbloqueados = 0
        omitidos = 0

        for usuario in queryset.filter(
            empresa__isnull=False,
            bloqueado_por_intentos=True,
        ):

            try:
                desbloquear_usuario(
                    usuario_id=usuario.pk,
                    actor=request.user,
                )

                desbloqueados += 1

            except (PermissionDenied, ValidationError):
                omitidos += 1

        if desbloqueados:
            self.message_user(
                request,
                f"Se desbloquearon {desbloqueados} usuario(s) correctamente.",
                messages.SUCCESS,
            )

        if omitidos:
            self.message_user(
                request,
                f"No se pudieron desbloquear {omitidos} usuario(s).",
                messages.WARNING,
            )

        if not desbloqueados and not omitidos:
            self.message_user(
                request,
                "No seleccionaste usuarios que estén bloqueados.",
                messages.INFO,
            )


    @admin.action(description="Activar cuentas empresariales seleccionadas")
    def activar_usuarios_seleccionados(self, request, queryset):
        activados = 0
        omitidos = 0
        for usuario in queryset.filter(empresa__isnull=False, is_active=False):
            try:
                activar_usuario(usuario_id=usuario.pk, actor=request.user)
                activados += 1
            except (PermissionDenied, ValidationError):
                omitidos += 1
        if activados:
            self.message_user(request, f"Se activaron {activados} cuenta(s).", messages.SUCCESS)
        if omitidos:
            self.message_user(request, f"No se pudieron activar {omitidos} cuenta(s).", messages.WARNING)
        if not activados and not omitidos:
            self.message_user(request, "No seleccionaste cuentas inactivas.", messages.INFO)

    @admin.action(description="Desactivar cuentas empresariales seleccionadas")
    def desactivar_usuarios_seleccionados(self, request, queryset):
        desactivados = 0
        omitidos = 0
        for usuario in queryset.filter(empresa__isnull=False, is_active=True):
            try:
                desactivar_usuario(usuario_id=usuario.pk, actor=request.user)
                desactivados += 1
            except (PermissionDenied, ValidationError):
                omitidos += 1
        if desactivados:
            self.message_user(request, f"Se desactivaron {desactivados} cuenta(s).", messages.SUCCESS)
        if omitidos:
            self.message_user(request, f"No se pudieron desactivar {omitidos} cuenta(s).", messages.WARNING)
        if not desactivados and not omitidos:
            self.message_user(request, "No seleccionaste cuentas activas.", messages.INFO)
