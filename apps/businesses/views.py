from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from .models import DominioEmpresa, RegistroCambioDominio
from .services import cambiar_dominio_empresa


class CambiarDominioForm(forms.Form):
    subdominio = forms.RegexField(
        label="Nuevo subdominio",
        max_length=63,
        regex=r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$",
        error_messages={
            "invalid": "Usá letras minúsculas, números y guiones. No puede comenzar ni terminar con guion.",
        },
        widget=forms.TextInput(attrs={"autocomplete": "off", "placeholder": "miempresa"}),
    )


@login_required(login_url="core:login")
@require_http_methods(["GET", "POST"])
def cambiar_dominio(request):
    actor = request.user
    if (
        not actor.is_active
        or actor.empresa_id is None
        or not actor.empresa.activa
        or actor.rol not in (actor.Rol.PROPIETARIO, actor.Rol.ADMINISTRADOR)
    ):
        raise PermissionDenied

    dominio_actual = DominioEmpresa.objects.filter(
        empresa_id=actor.empresa_id, vigente=True,
    ).first()
    if dominio_actual is None:
        raise ValidationError("La empresa no tiene un dominio vigente registrado.")

    if request.method == "POST":
        form = CambiarDominioForm(request.POST)
        if form.is_valid():
            try:
                nuevo = cambiar_dominio_empresa(
                    empresa_id=actor.empresa_id,
                    actor=actor,
                    nuevo_subdominio=form.cleaned_data["subdominio"],
                )
            except (ValidationError, PermissionDenied) as error:
                mensaje = error.messages[0] if isinstance(error, ValidationError) else str(error)
                messages.error(request, mensaje)
            else:
                messages.success(
                    request,
                    f"El dominio cambió correctamente. El nuevo acceso es {nuevo.subdominio}.gestia.com.",
                )
                return redirect("businesses:cambiar_dominio")
    else:
        form = CambiarDominioForm()

    historial = RegistroCambioDominio.objects.filter(
        empresa_id=actor.empresa_id,
    ).select_related("actor").order_by("-fecha_hora")

    return render(request, "businesses/cambiar_dominio.html", {
        "form": form,
        "dominio_actual": dominio_actual,
        "historial": historial,
    })
