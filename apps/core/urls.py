from django.urls import path
from . import views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("login/", views.login, name="login"),
    path("sucursal/cambiar/", views.seleccionar_sucursal, name="seleccionar_sucursal"),
    path("sin-sucursales/", views.sin_sucursales, name="sin_sucursales"),
    path("logout/", views.cerrar_sesion, name="logout"),
]
