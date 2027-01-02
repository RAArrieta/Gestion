from decimal import Decimal

from django import forms

from .models import (
    Categoria, CategoriaSucursal, Descuento, EsquemaPrecio,
    PrecioPresentacionSucursal, PresentacionPrecio, Producto, ProductoSucursal,
)


class CategoriaForm(forms.ModelForm):
    class Meta:
        model = Categoria
        fields = ("nombre", "descripcion", "unidad_medida", "orden", "activa")


class EsquemaPrecioForm(forms.ModelForm):
    class Meta:
        model = EsquemaPrecio
        fields = ("nombre", "modo_calculo", "activo", "compartir_precios")


class PresentacionPrecioForm(forms.ModelForm):
    class Meta:
        model = PresentacionPrecio
        fields = ("nombre", "cantidad_base", "orden", "activa")
        widgets = {"cantidad_base": forms.NumberInput(attrs={"min": "0.001", "step": "0.001"})}


class ProductoForm(forms.ModelForm):
    class Meta:
        model = Producto
        fields = ("categoria", "esquema_precio", "nombre", "descripcion", "codigo", "imagen", "orden", "activo")

    def __init__(self, *args, empresa, **kwargs):
        super().__init__(*args, **kwargs)
        # La empresa no forma parte del formulario, pero el modelo la necesita
        # durante full_clean(), antes de que la vista pueda guardar el producto.
        self.instance.empresa = empresa
        self.fields["categoria"].queryset = Categoria.objects.filter(empresa=empresa, activa=True)
        self.fields["esquema_precio"].queryset = EsquemaPrecio.objects.filter(empresa=empresa, activo=True)


class DescuentoForm(forms.ModelForm):
    class Meta:
        model = Descuento
        fields = ("nombre", "porcentaje", "activo")
        widgets = {"porcentaje": forms.NumberInput(attrs={"min": "0.01", "max": "100", "step": "0.01"})}


class PrecioPresentacionSucursalForm(forms.ModelForm):
    class Meta:
        model = PrecioPresentacionSucursal
        fields = ("precio",)
        widgets = {"precio": forms.NumberInput(attrs={"min": "0", "step": "0.01"})}


class CategoriaSucursalForm(forms.ModelForm):
    class Meta:
        model = CategoriaSucursal
        fields = ("controla_cantidad", "cantidad_disponible", "habilitada_venta")
        widgets = {"cantidad_disponible": forms.NumberInput(attrs={"min": "0", "step": "0.001"})}


class ProductoSucursalAdminForm(forms.ModelForm):
    class Meta:
        model = ProductoSucursal
        fields = ("habilitado_venta",)


class AjusteStockForm(forms.Form):
    stock = forms.DecimalField(
        label="Stock disponible",
        max_digits=12,
        decimal_places=3,
        min_value=Decimal("0"),
        widget=forms.NumberInput(attrs={"min": "0", "step": "0.001", "inputmode": "decimal"}),
    )
