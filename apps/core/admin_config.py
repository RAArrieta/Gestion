from django.contrib.admin.apps import AdminConfig


class GestiaAdminConfig(AdminConfig):
    default_site = "apps.core.admin_site.GestiaAdminSite"
    