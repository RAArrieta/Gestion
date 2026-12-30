from django.contrib import admin
from django.urls import path, include

from apps.accounts.admin_views import (
    login_central,
    logout_central,
)

urlpatterns = [
    path('admin/login/', login_central, name='admin_login_central'),
    path('admin/logout/', logout_central, name='admin_logout_central'),
    path('admin/', admin.site.urls),
    path('', include('apps.accounts.urls')),
    path('', include('apps.core.urls')),
    path('', include('apps.businesses.urls')),
]
