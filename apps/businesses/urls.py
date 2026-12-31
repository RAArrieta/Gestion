from django.urls import path
from . import views
from . import registration_views

app_name = "businesses"

urlpatterns = [
    path("registro/empresa/", registration_views.registro_empresa, name="registro_empresa"),
    path("empresa/sucursales/nueva/", registration_views.crear_sucursal, name="crear_sucursal"),
    path("empresa/dominio/", views.cambiar_dominio, name="cambiar_dominio"),
    path("empresa/historial/", views.historial_empresa, name="historial_empresa"),
    path("empresa/identidad-visual/", views.identidad_visual, name="identidad_visual"),
]
