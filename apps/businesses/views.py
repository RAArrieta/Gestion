from django import forms
from django.conf import settings
from django.http import HttpResponseRedirect
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from apps.accounts.models import Usuario
from .domain_services import obtener_empresa_por_request

from .models import (
    DominioEmpresa,
    RegistroCambioDominio,
    RegistroCambioEstado,
    RegistroCambioAsignacionSucursal,
)
from .services import cambiar_dominio_empresa
from .branding_forms import IdentidadVisualForm
from .models import Empresa


class CambiarDominioForm(forms.Form):
    subdominio = forms.CharField(
        label="Nuevo subdominio",
        max_length=63,
        widget=forms.TextInput(attrs={"autocomplete": "off", "placeholder": "miempresa"}),
    )

    def clean_subdominio(self):
        valor = self.cleaned_data["subdominio"].strip().lower()
        import re
        if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", valor):
            raise forms.ValidationError(
                "Usá letras, números y guiones. No puede comenzar ni terminar con guion."
            )
        return valor


@login_required(login_url="core:login")
@require_http_methods(["GET", "POST"])
def cambiar_dominio(request):
    actor = request.user
    if (
        not actor.is_active
        or actor.empresa_id is None
        or actor.rol not in (Usuario.Rol.PROPIETARIO, Usuario.Rol.ADMINISTRADOR)
    ):
        raise PermissionDenied
    if actor.rol == Usuario.Rol.ADMINISTRADOR and not actor.puede_cambiar_dominio:
        raise PermissionDenied("El Propietario no te otorgó permiso para cambiar el dominio.")

    dominio_base = getattr(settings, "GESTIA_DOMINIO_BASE", "gestia.com").strip().lower().strip(".")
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
                dominio_base = getattr(settings, "GESTIA_DOMINIO_BASE", "gestia.com").strip().lower().strip(".")
                nuevo_host = f"{nuevo.subdominio}.{dominio_base}"
                puerto = request.get_port()
                puerto_default = (request.scheme == "https" and puerto == "443") or (request.scheme == "http" and puerto == "80")
                sufijo_puerto = "" if puerto_default else f":{puerto}"
                return HttpResponseRedirect(
                    f"{request.scheme}://{nuevo_host}{sufijo_puerto}/login/?dominio_actualizado=1"
                )
    else:
        form = CambiarDominioForm()

    historial = RegistroCambioDominio.objects.filter(
        empresa_id=actor.empresa_id,
    ).select_related("actor").order_by("-fecha_hora")

    return render(request, "businesses/cambiar_dominio.html", {
        "form": form,
        "dominio_actual": dominio_actual,
        "historial": historial,
        "dominio_base": dominio_base,
    })



@login_required(login_url="core:login")
def historial_empresa(request):
    actor = request.user
    if (
        not actor.is_active
        or actor.empresa_id is None
        or actor.rol not in (Usuario.Rol.PROPIETARIO, Usuario.Rol.ADMINISTRADOR)
    ):
        raise PermissionDenied("No tenés autorización para consultar los historiales.")
    empresa = obtener_empresa_por_request(request)
    if empresa is None or empresa.pk != actor.empresa_id:
        raise PermissionDenied("El dominio no corresponde a tu empresa.")

    empresa_id = actor.empresa_id
    cambios_asignacion = RegistroCambioAsignacionSucursal.objects.filter(
        empresa_id=empresa_id,
    ).select_related("usuario", "sucursal", "actor").order_by("-fecha_hora")
    cambios_estado = RegistroCambioEstado.objects.filter(
        empresa_id=empresa_id,
    ).select_related("sucursal", "actor").order_by("-fecha_hora")
    cambios_dominio = RegistroCambioDominio.objects.filter(
        empresa_id=empresa_id,
    ).select_related("actor").order_by("-fecha_hora")

    return render(request, "businesses/historial_empresa.html", {
        "cambios_asignacion": cambios_asignacion,
        "cambios_estado": cambios_estado,
        "cambios_dominio": cambios_dominio,
        "dominio_base": getattr(settings, "GESTIA_DOMINIO_BASE", "gestia.com"),
    })



@login_required(login_url="core:login")
@require_http_methods(["GET", "POST"])
def identidad_visual(request):
    actor = request.user
    if (
        not actor.is_active
        or actor.empresa_id is None
        or actor.rol != Usuario.Rol.PROPIETARIO
    ):
        raise PermissionDenied("Solo el Propietario puede modificar la identidad visual.")

    empresa = obtener_empresa_por_request(request)
    if empresa is None or empresa.pk != actor.empresa_id:
        raise PermissionDenied("El dominio no corresponde a tu empresa.")

    form = IdentidadVisualForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        logo_anterior = empresa.logo.name if empresa.logo else ""
        favicon_anterior = empresa.favicon.name if empresa.favicon else ""

        if form.cleaned_data.get("limpiar_logo"):
            empresa.logo = ""
        elif form.cleaned_data.get("logo"):
            empresa.logo = form.cleaned_data["logo"]

        if form.cleaned_data.get("limpiar_favicon"):
            empresa.favicon = ""
        elif form.cleaned_data.get("favicon"):
            empresa.favicon = form.cleaned_data["favicon"]

        empresa.save(update_fields=["logo", "favicon"])

        if logo_anterior and logo_anterior != (empresa.logo.name if empresa.logo else ""):
            empresa.logo.storage.delete(logo_anterior)
        if favicon_anterior and favicon_anterior != (empresa.favicon.name if empresa.favicon else ""):
            empresa.favicon.storage.delete(favicon_anterior)

        messages.success(request, "La identidad visual de tu empresa se actualizó correctamente.")
        return redirect("businesses:identidad_visual")

    return render(request, "businesses/identidad_visual.html", {
        "empresa": empresa,
        "form": form,
    })
