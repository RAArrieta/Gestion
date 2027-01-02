from django.urls import path

from . import views


app_name = "products"

urlpatterns = [
    path("productos/", views.inicio, name="inicio"),
    path(
        "productos/<int:producto_sucursal_id>/stock/",
        views.ajustar_stock,
        name="ajustar_stock",
    ),
]
