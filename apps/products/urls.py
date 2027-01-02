from django.urls import path

from . import views


app_name = "products"

urlpatterns = [
    path("productos/", views.inicio, name="inicio"),
    path("productos/<int:producto_sucursal_id>/stock/", views.ajustar_stock, name="ajustar_stock"),
    path("productos/administracion/", views.administracion, name="administracion"),
    path("productos/administracion/categorias/nueva/", views.crear_categoria, name="crear_categoria"),
    path("productos/administracion/esquemas/nuevo/", views.crear_esquema, name="crear_esquema"),
    path("productos/administracion/esquemas/<int:esquema_id>/presentaciones/nueva/", views.crear_presentacion, name="crear_presentacion"),
    path("productos/administracion/productos/nuevo/", views.crear_producto, name="crear_producto"),
    path("productos/administracion/descuentos/nuevo/", views.crear_descuento, name="crear_descuento"),
    path("productos/administracion/presentaciones/<int:presentacion_id>/precio/", views.configurar_presentacion, name="configurar_presentacion"),
    path("productos/administracion/categorias-sucursal/<int:configuracion_id>/", views.configurar_categoria_sucursal, name="configurar_categoria_sucursal"),
    path("productos/administracion/productos-sucursal/<int:configuracion_id>/", views.configurar_producto_sucursal, name="configurar_producto_sucursal"),
]
