from django.urls import path

from . import views


app_name = "products"

urlpatterns = [
    path("productos/", views.inicio, name="inicio"),
    path("productos/<int:producto_sucursal_id>/stock/", views.ajustar_stock, name="ajustar_stock"),
    path("productos/administracion/", views.administracion, name="administracion"),
    path("productos/administracion/catalogo/", views.configuracion_catalogo, name="configuracion_catalogo"),
    path("productos/administracion/grupos-precios/", views.grupos_precios, name="grupos_precios"),
    path("productos/administracion/precios/", views.administrar_precios, name="administrar_precios"),
    path("productos/administracion/categorias-sucursal/<int:configuracion_id>/actualizar/", views.actualizar_categoria_sucursal, name="actualizar_categoria_sucursal"),
    path("productos/administracion/categorias-sucursal/<int:configuracion_id>/disponibilidad/", views.actualizar_disponibilidad_categoria, name="actualizar_disponibilidad_categoria"),
    path("productos/administracion/productos-sucursal/<int:configuracion_id>/disponibilidad/", views.actualizar_disponibilidad_producto, name="actualizar_disponibilidad_producto"),
    path("productos/administracion/productos-sucursal/<int:configuracion_id>/actualizar/", views.actualizar_producto_sucursal, name="actualizar_producto_sucursal"),
    path("productos/administracion/productos/<int:producto_id>/presentaciones/<int:presentacion_id>/precio/", views.configurar_precio_producto, name="configurar_precio_producto"),
    path("productos/administracion/categorias/nueva/", views.crear_categoria, name="crear_categoria"),
    path("productos/administracion/esquemas/nuevo/", views.crear_esquema, name="crear_esquema"),
    path("productos/administracion/esquemas/<int:esquema_id>/presentaciones/nueva/", views.crear_presentacion, name="crear_presentacion"),
    path("productos/administracion/productos/nuevo/", views.crear_producto, name="crear_producto"),
    path("productos/administracion/descuentos/nuevo/", views.crear_descuento, name="crear_descuento"),
    path("productos/administracion/categorias-sucursal/<int:configuracion_id>/", views.configurar_categoria_sucursal, name="configurar_categoria_sucursal"),
    path("productos/administracion/productos-sucursal/<int:configuracion_id>/", views.configurar_producto_sucursal, name="configurar_producto_sucursal"),
    path("productos/administracion/categorias/<int:categoria_id>/editar/", views.editar_categoria, name="editar_categoria"),
    path("productos/administracion/esquemas/<int:esquema_id>/editar/", views.editar_esquema, name="editar_esquema"),
    path("productos/administracion/presentaciones/<int:presentacion_id>/editar/", views.editar_presentacion, name="editar_presentacion"),
    path("productos/administracion/productos/<int:producto_id>/editar/", views.editar_producto, name="editar_producto"),
    path("productos/administracion/descuentos/<int:descuento_id>/editar/", views.editar_descuento, name="editar_descuento"),
]
