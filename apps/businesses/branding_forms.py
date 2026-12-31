from django import forms

from .branding_validators import (
    validar_favicon_empresa,
    validar_logo_empresa,
)


class IdentidadVisualForm(forms.Form):
    logo = forms.FileField(
        label="Logo de la empresa",
        required=False,
        validators=[validar_logo_empresa],
        widget=forms.FileInput(attrs={
            "accept": ".png,.jpg,.jpeg,.webp",
        }),
    )
    limpiar_logo = forms.BooleanField(
        label="Volver al logo de Gestia",
        required=False,
    )
    favicon = forms.FileField(
        label="Favicon de la empresa",
        required=False,
        validators=[validar_favicon_empresa],
        widget=forms.FileInput(attrs={
            "accept": ".ico,.png,.webp",
        }),
    )
    limpiar_favicon = forms.BooleanField(
        label="Volver al favicon de Gestia",
        required=False,
    )

    def clean(self):
        datos = super().clean()
        if datos.get("logo") and datos.get("limpiar_logo"):
            self.add_error("limpiar_logo", "Elegí un archivo nuevo o volvé al logo de Gestia.")
        if datos.get("favicon") and datos.get("limpiar_favicon"):
            self.add_error("limpiar_favicon", "Elegí un archivo nuevo o volvé al favicon de Gestia.")
        return datos
