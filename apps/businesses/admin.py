from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count, Q

from .models import Empresa, Sucursal, RegistroCambioEstado
from .services import (
    activar_empresa,
    desactivar_empresa,
    activar_sucursal,
    desactivar_sucursal,
)


class ActivacionAdminMixin:

    def get_readonly_fields(self, request, obj=None):
        readonly = list(super().get_readonly_fields(request, obj))

        if "activa" not in readonly:
            readonly.append("activa")

        return readonly

    def get_actions(self, request):
        actions = super().get_actions(request)

        if not request.user.is_superuser:
            for action_name in (
                "activar_seleccionados",
                "desactivar_seleccionados",
            ):
                actions.pop(action_name, None)

        return actions


@admin.register(Empresa)
class EmpresaAdmin(ActivacionAdminMixin, admin.ModelAdmin):

    list_display = (
        "nombre",
        "razon_social",
        "cuit",
        "email_contacto",
        "activa",
        "cantidad_sucursales",
        "cantidad_sucursales_activas",
    )

    list_filter = (
        "activa",
        "fecha_creacion",
    )

    search_fields = (
        "nombre",
        "razon_social",
        "cuit",
        "email_contacto",
    )

    ordering = ("nombre",)
    readonly_fields = ("fecha_creacion",)
    actions = ("activar_seleccionados", "desactivar_seleccionados")

    def has_delete_permission(self, request, obj=None):
        return False

    def get_queryset(self, request):
        queryset = super().get_queryset(request)

        return queryset.annotate(
            _cantidad_sucursales=Count("sucursales"),
            _cantidad_sucursales_activas=Count(
                "sucursales",
                filter=Q(sucursales__activa=True)
            ),
        )

    @admin.display(
        description="Total sucursales",
        ordering="_cantidad_sucursales",
    )
    def cantidad_sucursales(self, obj):
        return obj._cantidad_sucursales

    @admin.display(
        description="Sucursales activas",
        ordering="_cantidad_sucursales_activas",
    )
    def cantidad_sucursales_activas(self, obj):
        return obj._cantidad_sucursales_activas

    @admin.action(description="Activar empresas seleccionadas")
    def activar_seleccionados(self, request, queryset):
        if not request.user.is_superuser:
            raise PermissionDenied

        for empresa in queryset:
            activar_empresa(
                empresa_id=empresa.pk,
                actor=request.user,
            )

        self.message_user(
            request,
            "Empresas seleccionadas activadas.",
            messages.SUCCESS,
        )

    @admin.action(description="Desactivar empresas seleccionadas")
    def desactivar_seleccionados(self, request, queryset):
        if not request.user.is_superuser:
            raise PermissionDenied

        for empresa in queryset:
            desactivar_empresa(
                empresa_id=empresa.pk,
                actor=request.user,
            )

        self.message_user(
            request,
            "Empresas seleccionadas y sus sucursales desactivadas.",
            messages.SUCCESS,
        )


@admin.register(Sucursal)
class SucursalAdmin(ActivacionAdminMixin, admin.ModelAdmin):

    list_display = (
        "nombre",
        "empresa",
        "direccion",
        "activa",
        "fecha_creacion",
    )

    list_filter = (
        "activa",
        "empresa",
    )

    search_fields = (
        "nombre",
        "direccion",
        "empresa__nombre",
    )

    ordering = ("empresa__nombre", "nombre")
    list_select_related = ("empresa",)
    readonly_fields = ("fecha_creacion",)
    actions = ("activar_seleccionados", "desactivar_seleccionados")

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.action(description="Activar sucursales seleccionadas")
    def activar_seleccionados(self, request, queryset):
        if not request.user.is_superuser:
            raise PermissionDenied

        activadas = 0
        errores = []

        for sucursal in queryset:
            try:
                activar_sucursal(
                    sucursal_id=sucursal.pk,
                    actor=request.user,
                )
                activadas += 1
            except ValidationError as error:
                errores.append(f"{sucursal}: {error}")

        if activadas:
            self.message_user(
                request,
                f"{activadas} sucursal(es) activada(s).",
                messages.SUCCESS,
            )

        for error in errores:
            self.message_user(request, error, messages.ERROR)

    @admin.action(description="Desactivar sucursales seleccionadas")
    def desactivar_seleccionados(self, request, queryset):
        if not request.user.is_superuser:
            raise PermissionDenied

        for sucursal in queryset:
            desactivar_sucursal(
                sucursal_id=sucursal.pk,
                actor=request.user,
            )

        self.message_user(
            request,
            "Sucursales seleccionadas desactivadas.",
            messages.SUCCESS,
        )




@admin.register(RegistroCambioEstado)
class RegistroCambioEstadoAdmin(admin.ModelAdmin):

    list_display = (
        "fecha_hora",
        "empresa",
        "sucursal",
        "actor",
        "estado_anterior",
        "estado_nuevo",
    )

    list_filter = (
        "estado_anterior",
        "estado_nuevo",
        "fecha_hora",
    )

    search_fields = (
        "empresa__nombre",
        "sucursal__nombre",
        "actor__username",
    )

    ordering = ("-fecha_hora",)

    readonly_fields = (
        "empresa",
        "sucursal",
        "actor",
        "estado_anterior",
        "estado_nuevo",
        "fecha_hora",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
