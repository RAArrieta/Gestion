from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count, Q

from .models import (
    Empresa,
    Sucursal,
    RegistroCambioEstado,
    DominioEmpresa,
    RegistroCambioDominio,
    AsignacionSucursal,
    RegistroCambioAsignacionSucursal,
    RegistroCambioSucursal,
    PermisoProductosSucursal,
    RegistroCambioPermisoProductosSucursal,
)

from .services import (
    activar_empresa,
    desactivar_empresa,
    activar_sucursal,
    desactivar_sucursal,
)


class ActivacionAdminMixin:

    @staticmethod
    def es_administrador_central(usuario):
        return (
            usuario.is_authenticated
            and usuario.is_active
            and usuario.is_staff
            and usuario.is_superuser
            and usuario.empresa_id is None
        )

    def has_module_permission(self, request):
        return self.es_administrador_central(request.user)

    def has_view_permission(self, request, obj=None):
        return self.es_administrador_central(request.user)

    def has_add_permission(self, request):
        # Las altas de empresas y sucursales pasan por servicios controlados.
        return False

    def has_change_permission(self, request, obj=None):
        return self.es_administrador_central(request.user)

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        readonly = list(super().get_readonly_fields(request, obj))

        if any(
            field.name == "activa"
            for field in self.model._meta.get_fields()
        ):
            if "activa" not in readonly:
                readonly.append("activa")

        return readonly

    def get_actions(self, request):
        actions = super().get_actions(request)

        if not self.es_administrador_central(request.user):
            for action_name in (
                "activar_seleccionados",
                "desactivar_seleccionados",
            ):
                actions.pop(action_name, None)

        return actions


@admin.register(Empresa)
class EmpresaAdmin(ActivacionAdminMixin, admin.ModelAdmin):

    change_list_template = "admin/businesses/empresa/change_list.html"

    list_display = (
        "nombre",
        "razon_social",
        "cuit",
        "email_contacto",
        "dominio_vigente",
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
    readonly_fields = ("fecha_creacion", "logo", "favicon")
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

    @admin.display(description="Dominio vigente")
    def dominio_vigente(self, obj):
        dominio = obj.dominios.filter(vigente=True).first()

        if dominio is None:
            return "Sin dominio"

        return f"{dominio.subdominio}.gestia.com"

    @admin.display(
        description="Sucursales activas",
        ordering="_cantidad_sucursales_activas",
    )
    def cantidad_sucursales_activas(self, obj):
        return obj._cantidad_sucursales_activas

    @admin.action(description="Activar empresas seleccionadas")
    def activar_seleccionados(self, request, queryset):
        if not self.es_administrador_central(request.user):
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
        if not self.es_administrador_central(request.user):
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
        if not self.es_administrador_central(request.user):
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
        if not self.es_administrador_central(request.user):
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
class RegistroCambioEstadoAdmin(ActivacionAdminMixin, admin.ModelAdmin):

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



@admin.register(DominioEmpresa)
class DominioEmpresaAdmin(ActivacionAdminMixin, admin.ModelAdmin):

    list_display = (
        "subdominio",
        "empresa",
        "vigente",
    )

    list_filter = (
        "vigente",
    )

    search_fields = (
        "subdominio",
        "empresa__nombre",
    )

    ordering = ("empresa__nombre", "subdominio")
    list_select_related = ("empresa",)

    readonly_fields = (
        "empresa",
        "subdominio",
        "vigente",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(RegistroCambioDominio)
class RegistroCambioDominioAdmin(ActivacionAdminMixin, admin.ModelAdmin):

    list_display = (
        "fecha_hora",
        "empresa",
        "subdominio_anterior",
        "subdominio_nuevo",
        "actor",
    )

    list_filter = (
        "fecha_hora",
    )

    search_fields = (
        "empresa__nombre",
        "subdominio_anterior",
        "subdominio_nuevo",
        "actor__username",
    )

    ordering = ("-fecha_hora",)
    list_select_related = (
        "empresa",
        "dominio_anterior",
        "dominio_nuevo",
        "actor",
    )

    readonly_fields = (
        "empresa",
        "dominio_anterior",
        "dominio_nuevo",
        "subdominio_anterior",
        "subdominio_nuevo",
        "actor",
        "fecha_hora",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(AsignacionSucursal)
class AsignacionSucursalAdmin(ActivacionAdminMixin, admin.ModelAdmin):
    list_display = ("usuario", "sucursal", "activa", "creado_por", "fecha_creacion")
    list_filter = ("activa", "sucursal__empresa")
    search_fields = ("usuario__username", "sucursal__nombre", "sucursal__empresa__nombre")
    list_select_related = ("usuario", "sucursal", "creado_por")
    readonly_fields = ("usuario", "sucursal", "activa", "creado_por", "fecha_creacion")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return ActivacionAdminMixin.has_view_permission(self, request, obj)

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(RegistroCambioAsignacionSucursal)
class RegistroCambioAsignacionSucursalAdmin(ActivacionAdminMixin, admin.ModelAdmin):
    list_display = ("fecha_hora", "empresa", "usuario", "sucursal", "actor", "estado_anterior", "estado_nuevo")
    list_filter = ("estado_nuevo", "fecha_hora", "empresa")
    search_fields = ("empresa__nombre", "usuario__username", "sucursal__nombre", "actor__username")
    list_select_related = ("empresa", "usuario", "sucursal", "actor")
    readonly_fields = ("empresa", "asignacion", "usuario", "sucursal", "actor", "estado_anterior", "estado_nuevo", "fecha_hora")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(RegistroCambioSucursal)
class RegistroCambioSucursalAdmin(ActivacionAdminMixin, admin.ModelAdmin):
    list_display = ("fecha_hora", "empresa", "usuario", "sucursal_anterior", "sucursal_nueva")
    list_filter = ("empresa", "fecha_hora")
    search_fields = ("empresa__nombre", "usuario__username", "sucursal_anterior__nombre", "sucursal_nueva__nombre")
    list_select_related = ("empresa", "usuario", "sucursal_anterior", "sucursal_nueva")
    readonly_fields = ("empresa", "usuario", "sucursal_anterior", "sucursal_nueva", "fecha_hora")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PermisoProductosSucursal)
class PermisoProductosSucursalAdmin(ActivacionAdminMixin, admin.ModelAdmin):
    list_display = (
        "asignacion", "puede_consultar", "puede_crear",
        "puede_modificar", "puede_activar", "puede_desactivar",
        "fecha_modificacion",
    )
    list_filter = ("puede_consultar", "puede_crear", "puede_modificar", "puede_activar", "puede_desactivar")
    search_fields = ("asignacion__usuario__username", "asignacion__sucursal__nombre")
    list_select_related = ("asignacion", "asignacion__usuario", "asignacion__sucursal")
    readonly_fields = (
        "asignacion", "puede_consultar", "puede_crear", "puede_modificar",
        "puede_activar", "puede_desactivar", "fecha_modificacion",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return ActivacionAdminMixin.has_view_permission(self, request, obj)

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(RegistroCambioPermisoProductosSucursal)
class RegistroCambioPermisoProductosSucursalAdmin(ActivacionAdminMixin, admin.ModelAdmin):
    list_display = ("fecha_hora", "asignacion", "actor")
    list_filter = ("fecha_hora",)
    search_fields = ("asignacion__usuario__username", "asignacion__sucursal__nombre", "actor__username")
    list_select_related = ("asignacion", "actor")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
