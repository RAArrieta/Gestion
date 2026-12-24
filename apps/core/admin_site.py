from django.contrib.admin import AdminSite


class GestiaAdminSite(AdminSite):

    site_header = "Administración central de Gestia"
    site_title = "Gestia Admin"
    index_title = "Panel de administración"

    def has_permission(self, request):
        usuario = request.user

        return (
            usuario.is_authenticated
            and usuario.is_active
            and usuario.is_superuser
            and usuario.empresa is None
        )