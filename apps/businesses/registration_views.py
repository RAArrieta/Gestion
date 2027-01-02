import re
from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods
from apps.accounts.models import Usuario
from apps.core.views import obtener_empresa_del_subdominio
from .models import Empresa, Sucursal
from apps.products.models import GrupoPrecio
from .registration_services import registrar_empresa_con_propietario
from .services import registrar_sucursal

class RegistroEmpresaForm(forms.Form):
    nombre = forms.CharField(label="Nombre comercial", max_length=150)
    razon_social = forms.CharField(label="Razón social", max_length=200, required=False)
    cuit = forms.CharField(label="CUIT", max_length=20, required=False)
    nombre_contacto = forms.CharField(label="Nombre del contacto", max_length=150)
    email_contacto = forms.EmailField(label="Correo de contacto")
    telefono_contacto = forms.CharField(label="Teléfono", max_length=30)
    nombre_sucursal = forms.CharField(label="Nombre de la primera sucursal", max_length=150)
    direccion = forms.CharField(label="Dirección", max_length=250, required=False)
    telefono_sucursal = forms.CharField(label="Teléfono de sucursal", max_length=30, required=False)
    email_sucursal = forms.EmailField(label="Correo de sucursal", required=False)
    subdominio = forms.CharField(label="Subdominio deseado", max_length=63)
    username = forms.CharField(label="Usuario del Propietario", max_length=150)
    first_name = forms.CharField(label="Nombre del Propietario", max_length=150)
    last_name = forms.CharField(label="Apellido del Propietario", max_length=150)
    email = forms.EmailField(label="Correo del Propietario", required=False)
    password = forms.CharField(label="Contraseña", widget=forms.PasswordInput)
    password_confirm = forms.CharField(label="Repetir contraseña", widget=forms.PasswordInput)

    def clean_subdominio(self):
        value = self.cleaned_data["subdominio"].strip().lower()
        if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", value):
            raise forms.ValidationError("Usá letras minúsculas, números y guiones; no puede comenzar ni terminar con guion.")
        return value

    def clean(self):
        data = super().clean()
        if data.get("password") and data.get("password_confirm") and data["password"] != data["password_confirm"]:
            self.add_error("password_confirm", "Las contraseñas no coinciden.")
        return data

class CrearSucursalForm(forms.Form):
    nombre = forms.CharField(label="Nombre", max_length=150)
    direccion = forms.CharField(label="Dirección", max_length=250, required=False)
    telefono = forms.CharField(label="Teléfono", max_length=30, required=False)
    email = forms.EmailField(label="Correo electrónico", required=False)
    grupo_precio = forms.ModelChoiceField(
        label="Grupo de precios existente",
        queryset=GrupoPrecio.objects.none(),
        required=False,
        empty_label="Seleccioná un grupo",
    )
    nuevo_grupo_precio = forms.CharField(
        label="O crear un grupo nuevo",
        max_length=120,
        required=False,
    )

    def __init__(self, *args, empresa, **kwargs):
        super().__init__(*args, **kwargs)
        self.empresa = empresa
        self.fields["grupo_precio"].queryset = GrupoPrecio.objects.filter(
            empresa=empresa, activo=True
        ).order_by("nombre")

    def clean(self):
        data = super().clean()
        existente = data.get("grupo_precio")
        nuevo = (data.get("nuevo_grupo_precio") or "").strip()
        if bool(existente) == bool(nuevo):
            raise forms.ValidationError(
                "Seleccioná un grupo existente o ingresá el nombre de uno nuevo."
            )
        if nuevo and GrupoPrecio.objects.filter(
            empresa=self.empresa, nombre__iexact=nuevo,
        ).exists():
            raise forms.ValidationError("Ya existe un grupo de precios con ese nombre.")
        return data

@require_http_methods(["GET", "POST"])
def registro_empresa(request):
    if request.user.is_authenticated and not (
        request.user.is_active and request.user.is_superuser and request.user.is_staff and request.user.empresa_id is None
    ):
        raise PermissionDenied
    form = RegistroEmpresaForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        try:
            empresa, sucursal, dominio, propietario = registrar_empresa_con_propietario(
                datos_empresa={k: data[k] for k in ("nombre", "razon_social", "cuit", "nombre_contacto", "email_contacto", "telefono_contacto")},
                datos_sucursal={"nombre": data["nombre_sucursal"], "direccion": data["direccion"], "telefono": data["telefono_sucursal"], "email": data["email_sucursal"]},
                datos_dominio=data["subdominio"],
                datos_propietario={k: data[k] for k in ("username", "first_name", "last_name", "email")},
                password=data["password"],
            )
        except ValidationError as error:
            if hasattr(error, "message_dict"):
                for field, errors in error.message_dict.items():
                    target = field if field in form.fields else None
                    for message in errors:
                        form.add_error(target, message)
            else:
                form.add_error(None, error)
        else:
            response = render(request, "businesses/registro_empresa_ok.html", {
                "empresa": empresa, "sucursal": sucursal, "dominio": dominio,
                "propietario": propietario,
                "dominio_base": getattr(settings, "GESTIA_DOMINIO_BASE", "gestia.com"),
            })
            response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            response["Pragma"] = "no-cache"
            response["Expires"] = "0"
            return response
    return render(request, "businesses/registro_empresa.html", {
        "form": form, "dominio_base": getattr(settings, "GESTIA_DOMINIO_BASE", "gestia.com"),
    })

@login_required(login_url="core:login")
@require_http_methods(["GET", "POST"])
def crear_sucursal(request):
    actor = request.user
    if not actor.is_active or actor.empresa_id is None or actor.rol not in (
        Usuario.Rol.PROPIETARIO, Usuario.Rol.ADMINISTRADOR,
    ):
        raise PermissionDenied("No tenés autorización para crear sucursales.")
    if actor.rol == Usuario.Rol.ADMINISTRADOR and not actor.puede_crear_sucursales:
        raise PermissionDenied("El Propietario no te otorgó permiso para crear sucursales.")
    empresa = Empresa.objects.get(pk=actor.empresa_id)
    empresa_host = obtener_empresa_del_subdominio(request)
    if empresa_host is None or empresa_host.pk != empresa.pk:
        raise PermissionDenied("La empresa del dominio no coincide con tu cuenta.")
    form = CrearSucursalForm(request.POST or None, empresa=empresa)
    if request.method == "POST" and form.is_valid():
        datos = {
            "nombre": form.cleaned_data["nombre"],
            "direccion": form.cleaned_data["direccion"],
            "telefono": form.cleaned_data["telefono"],
            "email": form.cleaned_data["email"],
        }
        try:
            sucursal = registrar_sucursal(
                empresa_id=empresa.pk,
                actor=actor,
                datos_sucursal=datos,
                grupo_precio_id=form.cleaned_data["grupo_precio"].pk if form.cleaned_data["grupo_precio"] else None,
                nuevo_grupo_precio=form.cleaned_data["nuevo_grupo_precio"],
            )
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, f"La sucursal {sucursal.nombre} fue registrada y quedó pendiente de activación central.")
            return redirect("businesses:crear_sucursal")
    sucursales = Sucursal.objects.filter(empresa=empresa).select_related(
        "asignacion_grupo_precios__grupo"
    ).order_by("nombre")
    return render(request, "businesses/crear_sucursal.html", {"form": form, "empresa": empresa, "sucursales": sucursales})
