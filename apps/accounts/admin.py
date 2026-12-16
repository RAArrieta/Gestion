from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Usuario


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):

    list_display = (
        "username",
        "email",
        "first_name",
        "last_name",
        "empresa",
        "rol",
        "is_active",
        "is_staff",
    )

    list_filter = (
        "rol",
        "empresa",
        "is_active",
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

    list_select_related = ("empresa",)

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
