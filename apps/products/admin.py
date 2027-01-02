from django.contrib import admin

from .models import (
    Categoria,
    CategoriaSucursal,
    Descuento,
    EsquemaPrecio,
    PrecioPresentacionSucursal,
    PresentacionPrecio,
    Producto,
    ProductoSucursal,
)


class PresentacionPrecioInline(admin.TabularInline):
    model = PresentacionPrecio
    extra = 1


@admin.register(EsquemaPrecio)
class EsquemaPrecioAdmin(admin.ModelAdmin):
    list_display = ("nombre", "empresa", "modo_calculo", "activo")
    list_filter = ("modo_calculo", "activo")
    search_fields = ("nombre", "empresa__nombre")
    inlines = (PresentacionPrecioInline,)


@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ("nombre", "empresa", "unidad_medida", "orden", "activa")
    list_filter = ("empresa", "activa")
    search_fields = ("nombre", "empresa__nombre")


@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    list_display = ("nombre", "empresa", "categoria", "esquema_precio", "orden", "activo")
    list_filter = ("empresa", "categoria", "activo")
    search_fields = ("nombre", "codigo", "empresa__nombre")


admin.site.register(CategoriaSucursal)
admin.site.register(ProductoSucursal)
admin.site.register(PrecioPresentacionSucursal)
admin.site.register(Descuento)
