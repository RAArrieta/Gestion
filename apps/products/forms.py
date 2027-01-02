from django import forms

from .models import ProductoSucursal


class AjusteStockForm(forms.ModelForm):
    class Meta:
        model = ProductoSucursal
        fields = ("stock",)
        widgets = {
            "stock": forms.NumberInput(attrs={"min": "0", "step": "0.001", "inputmode": "decimal"}),
        }
        labels = {"stock": "Stock disponible"}
