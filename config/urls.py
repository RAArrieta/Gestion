from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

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
    path('', include('apps.products.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
