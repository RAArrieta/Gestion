
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.db.models import Prefetch
from django.views.decorators.http import require_POST

from apps.core.views import obtener_empresa_del_subdominio

from django.contrib.auth import logout, update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm

from .models import Usuario
from apps.businesses.models import Sucursal, AsignacionSucursal, PermisoProductosSucursal
from apps.businesses.assignment_services import (
    asignar_usuario_sucursal,
    desasignar_usuario_sucursal,
    configurar_permisos_productos_sucursal,
)

from .services import (
    cambiar_permiso_creacion_usuarios,
    cambiar_permiso_edicion_usuarios,
    cambiar_permiso_activar_desactivar_usuarios,
    cambiar_permiso_asignar_sucursales,
    cambiar_permiso_crear_sucursales,
    cambiar_permiso_cambiar_dominio,
    activar_usuario,
    desactivar_usuario,
    crear_usuario,
    desbloquear_usuario,
    desbloquear_selector_sucursales,
    editar_datos_usuario,
    restablecer_password_usuario,
)


class DatosPersonalesUsuarioForm(forms.Form):
    first_name = forms.CharField(
        label="Nombre",
        required=False,
        max_length=150,
    )

    last_name = forms.CharField(
        label="Apellido",
        required=False,
        max_length=150,
    )

    email = forms.EmailField(
        label="Correo electrónico",
        required=False,
        max_length=254,
    )


class CrearUsuarioForm(forms.Form):
    username = forms.CharField(
        label="Nombre de usuario",
        max_length=150,
        required=True,
    )

    first_name = forms.CharField(
        label="Nombre",
        required=False,
        max_length=150,
    )

    last_name = forms.CharField(
        label="Apellido",
        required=False,
        max_length=150,
    )

    email = forms.EmailField(
        label="Correo electrónico",
        required=False,
        max_length=254,
    )

    rol = forms.ChoiceField(
        label="Rol",
        required=True,
    )


def verificar_acceso_gestion_usuarios(request):
    usuario = request.user

    if (
        not usuario.is_authenticated
        or not usuario.is_active
        or usuario.empresa_id is None
        or usuario.rol not in (
            Usuario.Rol.PROPIETARIO,
            Usuario.Rol.ADMINISTRADOR,
        )
    ):
        raise PermissionDenied

    empresa = obtener_empresa_del_subdominio(request)

    if empresa is None or empresa.pk != usuario.empresa_id:
        raise PermissionDenied

    return empresa


def puede_editar_datos_usuario(actor, usuario):
    """
    Determina si el actor puede editar los datos personales
    del usuario indicado.
    """

    if (
        actor.rol == Usuario.Rol.PROPIETARIO
        and actor.empresa_id == usuario.empresa_id
    ):
        return True

    if (
        actor.rol == Usuario.Rol.ADMINISTRADOR
        and actor.puede_editar_datos_usuarios
        and actor.empresa_id == usuario.empresa_id
        and usuario.rol == Usuario.Rol.EMPLEADO
    ):
        return True

    return False


@login_required(login_url="core:login")
def lista_usuarios(request):
    empresa = verificar_acceso_gestion_usuarios(request)

    usuarios = list(
        Usuario.objects
        .filter(empresa_id=empresa.pk)
        .order_by("username")
        .prefetch_related(
            Prefetch(
                "asignaciones_sucursal",
                queryset=AsignacionSucursal.objects.filter(
                    activa=True,
                    sucursal__activa=True,
                ).select_related("sucursal"),
            )
        )
    )

    sucursales_activas = list(
        Sucursal.objects.filter(
            empresa_id=empresa.pk,
            activa=True,
        ).order_by("nombre")
    )

    for usuario in usuarios:
        if usuario.rol == Usuario.Rol.PROPIETARIO:
            # El Propietario accede automáticamente a todas las sucursales activas.
            usuario.sucursales_listado = sucursales_activas
        else:
            # Los demás usuarios solo ven sus asignaciones activas a sucursales activas.
            usuario.sucursales_listado = [
                asignacion.sucursal
                for asignacion in usuario.asignaciones_sucursal.all()
            ]
        usuario.sucursales_listado_texto = " ".join(
            sucursal.nombre for sucursal in usuario.sucursales_listado
        )

    return render(
        request,
        "accounts/usuarios.html",
        {"usuarios": usuarios},
    )


@login_required(login_url="core:login")
def detalle_usuario(request, usuario_id):
    empresa = verificar_acceso_gestion_usuarios(request)

    usuario = get_object_or_404(
        Usuario,
        pk=usuario_id,
        empresa_id=empresa.pk,
    )

    puede_editar = puede_editar_datos_usuario(
        request.user,
        usuario,
    )

    puede_administrar_permiso = (
        request.user.rol == Usuario.Rol.PROPIETARIO
        and usuario.rol == Usuario.Rol.ADMINISTRADOR
    )

    cantidad_propietarios_activos = Usuario.objects.filter(
        empresa_id=empresa.pk,
        rol=Usuario.Rol.PROPIETARIO,
        is_active=True,
    ).count()

    puede_cambiar_estado = (
        request.user.rol == Usuario.Rol.PROPIETARIO
        and (
            usuario.rol != Usuario.Rol.PROPIETARIO
            or not usuario.is_active
            or cantidad_propietarios_activos > 1
        )
        and (
            usuario.pk != request.user.pk
            or cantidad_propietarios_activos > 1
        )
    ) or (
        request.user.rol == Usuario.Rol.ADMINISTRADOR
        and request.user.puede_activar_desactivar_usuarios
        and usuario.rol == Usuario.Rol.EMPLEADO
    )

    puede_restablecer_password = (
        usuario.pk != request.user.pk
        and (
            request.user.rol == Usuario.Rol.PROPIETARIO
            or (
                request.user.rol == Usuario.Rol.ADMINISTRADOR
                and usuario.rol == Usuario.Rol.EMPLEADO
            )
        )
    )

    return render(
        request,
        "accounts/usuario_detalle.html",
        {
            "usuario": usuario,
            "puede_editar": puede_editar,
            "puede_administrar_permiso": puede_administrar_permiso,
            "puede_restablecer_password": puede_restablecer_password,
            "puede_cambiar_estado": puede_cambiar_estado,
            "puede_reactivar_selector": (
                usuario.selector_bloqueado
                and usuario.pk != request.user.pk
                and (
                    request.user.rol == Usuario.Rol.PROPIETARIO
                    or (
                        request.user.rol == Usuario.Rol.ADMINISTRADOR
                        and request.user.puede_asignar_sucursales
                    )
                )
            ),
        },
    )


@login_required(login_url="core:login")
def crear_usuario_vista(request):
    verificar_acceso_gestion_usuarios(request)

    actor = request.user

    # El Administrador necesita autorización del Propietario.
    if (
        actor.rol == Usuario.Rol.ADMINISTRADOR
        and not actor.puede_crear_usuarios
    ):
        raise PermissionDenied

    # Definimos los roles disponibles según el responsable.
    if actor.rol == Usuario.Rol.PROPIETARIO:
        roles_disponibles = Usuario.Rol.choices
    else:
        roles_disponibles = [
            (Usuario.Rol.EMPLEADO, "Empleado"),
        ]

    if request.method == "POST":
        form = CrearUsuarioForm(request.POST)
    else:
        form = CrearUsuarioForm()

    form.fields["rol"].choices = roles_disponibles

    if request.method == "POST" and form.is_valid():
        try:
            usuario_nuevo, contrasena_temporal = crear_usuario(
                actor=actor,
                username=form.cleaned_data["username"],
                first_name=form.cleaned_data["first_name"],
                last_name=form.cleaned_data["last_name"],
                email=form.cleaned_data["email"],
                rol=form.cleaned_data["rol"],
            )

            response = render(
                request,
                "accounts/usuario_creado.html",
                {
                    "usuario": usuario_nuevo,
                    "contrasena_temporal": contrasena_temporal,
                },
            )

            # Evitamos que el navegador almacene la contraseña en caché.
            response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            response["Pragma"] = "no-cache"
            response["Expires"] = "0"

            return response

        except ValidationError as error:
            form.add_error(None, error)

    return render(
        request,
        "accounts/usuario_crear.html",
        {
            "form": form,
        },
    )


@login_required(login_url="core:login")
def editar_usuario(request, usuario_id):
    empresa = verificar_acceso_gestion_usuarios(request)

    usuario = get_object_or_404(
        Usuario,
        pk=usuario_id,
        empresa_id=empresa.pk,
    )

    if not puede_editar_datos_usuario(request.user, usuario):
        raise PermissionDenied

    if request.method == "POST":
        form = DatosPersonalesUsuarioForm(request.POST)

        if form.is_valid():
            try:
                editar_datos_usuario(
                    usuario_id=usuario.pk,
                    actor=request.user,
                    first_name=form.cleaned_data["first_name"],
                    last_name=form.cleaned_data["last_name"],
                    email=form.cleaned_data["email"],
                )

                messages.success(
                    request,
                    "Los datos del usuario se actualizaron correctamente.",
                )

                return redirect(
                    "accounts:detalle_usuario",
                    usuario_id=usuario.pk,
                )

            except ValidationError as error:
                form.add_error(None, error)

    else:
        form = DatosPersonalesUsuarioForm(
            initial={
                "first_name": usuario.first_name,
                "last_name": usuario.last_name,
                "email": usuario.email,
            }
        )

    return render(
        request,
        "accounts/usuario_editar.html",
        {
            "usuario": usuario,
            "form": form,
        },
    )


@login_required(login_url="core:login")
@require_POST
def cambiar_permiso_edicion_usuarios_vista(request, usuario_id):
    empresa = verificar_acceso_gestion_usuarios(request)

    administrador = get_object_or_404(
        Usuario,
        pk=usuario_id,
        empresa_id=empresa.pk,
        rol=Usuario.Rol.ADMINISTRADOR,
    )

    permitir = not administrador.puede_editar_datos_usuarios

    try:
        cambiar_permiso_edicion_usuarios(
            administrador_id=administrador.pk,
            actor=request.user,
            permitir=permitir,
        )

        if permitir:
            messages.success(
                request,
                "Se otorgó el permiso de edición de datos personales."
            )
        else:
            messages.success(
                request,
                "Se quitó el permiso de edición de datos personales."
            )

    except ValidationError as error:
        messages.error(request, error.messages[0])

    return redirect(
        "accounts:detalle_usuario",
        usuario_id=administrador.pk,
    )


@login_required(login_url="core:login")
@require_POST
def cambiar_permiso_creacion_usuarios_vista(request, usuario_id):
    empresa = verificar_acceso_gestion_usuarios(request)

    administrador = get_object_or_404(
        Usuario,
        pk=usuario_id,
        empresa_id=empresa.pk,
        rol=Usuario.Rol.ADMINISTRADOR,
    )

    permitir = not administrador.puede_crear_usuarios

    try:
        cambiar_permiso_creacion_usuarios(
            administrador_id=administrador.pk,
            actor=request.user,
            permitir=permitir,
        )

        if permitir:
            messages.success(
                request,
                "Se otorgó el permiso para crear usuarios."
            )
        else:
            messages.success(
                request,
                "Se quitó el permiso para crear usuarios."
            )

    except ValidationError as error:
        messages.error(request, error.messages[0])

    return redirect(
        "accounts:detalle_usuario",
        usuario_id=administrador.pk,
    )


@login_required(login_url="core:login")
@require_POST
def cambiar_permiso_activar_desactivar_usuarios_vista(request, usuario_id):
    empresa = verificar_acceso_gestion_usuarios(request)
    administrador = get_object_or_404(
        Usuario,
        pk=usuario_id,
        empresa_id=empresa.pk,
        rol=Usuario.Rol.ADMINISTRADOR,
    )
    permitir = not administrador.puede_activar_desactivar_usuarios
    try:
        cambiar_permiso_activar_desactivar_usuarios(
            administrador_id=administrador.pk,
            actor=request.user,
            permitir=permitir,
        )
        messages.success(
            request,
            "Se otorgó el permiso para activar y desactivar Empleados."
            if permitir else "Se quitó el permiso para activar y desactivar Empleados.",
        )
    except ValidationError as error:
        messages.error(request, error.messages[0])
    return redirect("accounts:detalle_usuario", usuario_id=administrador.pk)


@login_required(login_url="core:login")
@require_POST
def cambiar_permiso_asignar_sucursales_vista(request, usuario_id):
    empresa = verificar_acceso_gestion_usuarios(request)
    administrador = get_object_or_404(
        Usuario, pk=usuario_id, empresa_id=empresa.pk, rol=Usuario.Rol.ADMINISTRADOR,
    )
    permitir = not administrador.puede_asignar_sucursales
    try:
        cambiar_permiso_asignar_sucursales(
            administrador_id=administrador.pk, actor=request.user, permitir=permitir,
        )
        messages.success(request, "Se otorgó el permiso para asignar sucursales." if permitir else "Se quitó el permiso para asignar sucursales.")
    except (ValidationError, PermissionDenied) as error:
        messages.error(request, error.messages[0] if isinstance(error, ValidationError) else str(error))
    return redirect("accounts:detalle_usuario", usuario_id=administrador.pk)


@login_required(login_url="core:login")
def gestionar_sucursales_usuario(request, usuario_id):
    empresa = verificar_acceso_gestion_usuarios(request)
    actor = request.user
    if actor.rol != Usuario.Rol.PROPIETARIO and not (
        actor.rol == Usuario.Rol.ADMINISTRADOR and actor.puede_asignar_sucursales
    ):
        raise PermissionDenied
    usuario = get_object_or_404(Usuario, pk=usuario_id, empresa_id=empresa.pk)
    if usuario.pk == actor.pk:
        raise PermissionDenied("No podés modificar tus propias asignaciones.")
    if usuario.rol == Usuario.Rol.PROPIETARIO:
        return render(request, "accounts/usuario_sucursales.html", {
            "usuario": usuario, "acceso_automatico": True, "sucursales": [],
        })

    if request.method == "POST":
        try:
            sucursal_id = int(request.POST.get("sucursal_id", ""))
            accion = request.POST.get("accion", "")
            if accion == "asignar":
                asignar_usuario_sucursal(usuario_id=usuario.pk, sucursal_id=sucursal_id, actor=actor)
                messages.success(request, "Sucursal asignada correctamente.")
            elif accion == "desasignar":
                desasignar_usuario_sucursal(usuario_id=usuario.pk, sucursal_id=sucursal_id, actor=actor)
                messages.success(request, "Asignación desactivada correctamente.")
            elif accion == "permisos_productos":
                permisos = {
                    "puede_consultar": request.POST.get("puede_consultar") == "on",
                    "puede_crear": request.POST.get("puede_crear") == "on",
                    "puede_modificar": request.POST.get("puede_modificar") == "on",
                    "puede_activar": request.POST.get("puede_activar") == "on",
                    "puede_desactivar": request.POST.get("puede_desactivar") == "on",
                }
                configurar_permisos_productos_sucursal(
                    usuario_id=usuario.pk,
                    sucursal_id=sucursal_id,
                    actor=actor,
                    permisos=permisos,
                )
                messages.success(request, "Permisos de Productos actualizados.")
            else:
                raise ValidationError("La operación solicitada no es válida.")
        except (ValueError, ValidationError, PermissionDenied) as error:
            messages.error(request, error.messages[0] if isinstance(error, ValidationError) else str(error))
        return redirect("accounts:gestionar_sucursales_usuario", usuario_id=usuario.pk)

    asignaciones = {
        asignacion.sucursal_id: asignacion
        for asignacion in AsignacionSucursal.objects.filter(usuario=usuario)
    }
    permisos_productos = {
        permiso.asignacion_id: permiso
        for permiso in PermisoProductosSucursal.objects.filter(
            asignacion__usuario=usuario,
        )
    }
    sucursales = [
        {
            "sucursal": sucursal,
            "asignacion": asignaciones.get(sucursal.pk),
            "permisos_productos": (
                permisos_productos.get(asignaciones[sucursal.pk].pk)
                if sucursal.pk in asignaciones else None
            ),
        }
        for sucursal in Sucursal.objects.filter(empresa_id=empresa.pk).order_by("nombre")
    ]
    return render(request, "accounts/usuario_sucursales.html", {
        "usuario": usuario, "acceso_automatico": False, "sucursales": sucursales,
    })

@login_required(login_url="core:login")
@require_POST
def cambiar_estado_usuario_vista(request, usuario_id):
    verificar_acceso_gestion_usuarios(request)
    usuario = get_object_or_404(Usuario, pk=usuario_id, empresa_id=request.user.empresa_id)
    try:
        if usuario.is_active:
            desactivar_usuario(usuario_id=usuario.pk, actor=request.user)
            messages.success(request, "La cuenta del usuario fue desactivada.")
        else:
            activar_usuario(usuario_id=usuario.pk, actor=request.user)
            messages.success(request, "La cuenta del usuario fue activada.")
    except ValidationError as error:
        messages.error(request, error.messages[0])
    except PermissionDenied as error:
        messages.error(request, str(error))
    return redirect("accounts:detalle_usuario", usuario_id=usuario.pk)


@login_required(login_url="core:login")
@require_POST
def desbloquear_selector_sucursales_vista(request, usuario_id):
    verificar_acceso_gestion_usuarios(request)
    try:
        usuario = desbloquear_selector_sucursales(
            usuario_id=usuario_id, actor=request.user,
        )
        messages.success(request, "El selector de sucursales fue reactivado.")
    except (ValidationError, PermissionDenied) as error:
        messages.error(request, error.messages[0] if isinstance(error, ValidationError) else str(error))
    return redirect("accounts:detalle_usuario", usuario_id=usuario_id)


@login_required(login_url="core:login")
@require_POST
def desbloquear_usuario_vista(request, usuario_id):
    empresa = verificar_acceso_gestion_usuarios(request)

    usuario = get_object_or_404(
        Usuario,
        pk=usuario_id,
        empresa_id=empresa.pk,
    )

    try:
        desbloquear_usuario(
            usuario_id=usuario.pk,
            actor=request.user,
        )

        messages.success(
            request,
            "Usuario desbloqueado correctamente."
        )

    except ValidationError as error:
        messages.error(request, error.messages[0])

    return redirect(
        "accounts:detalle_usuario",
        usuario_id=usuario.pk,
    )

@login_required(login_url="core:login")
@require_POST
def restablecer_password_usuario_vista(request, usuario_id):

    try:
        verificar_acceso_gestion_usuarios(request)

        usuario, contrasena_temporal = restablecer_password_usuario(
            usuario_id=usuario_id,
            actor=request.user,
        )

    except ValidationError as error:
        messages.error(request, error.messages[0])
        return redirect("accounts:detalle_usuario", usuario_id=usuario_id)

    response = render(
        request,
        "accounts/usuario_password_restablecido.html",
        {
            "usuario": usuario,
            "contrasena_temporal": contrasena_temporal,
        },
    )

    response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response["Pragma"] = "no-cache"
    response["Expires"] = "0"

    return response


@login_required(login_url="core:login")
def cambiar_password_inicial(request):

    usuario = request.user

    # Esta pantalla es exclusiva para usuarios empresariales.
    if usuario.empresa_id is None:
        return redirect("core:home")

    # Si ya cambió la contraseña, no necesita volver a esta pantalla.
    if not usuario.debe_cambiar_password:
        return redirect("core:home")

    if request.method == "POST":

        form = PasswordChangeForm(usuario, request.POST)

        if form.is_valid():

            usuario = form.save()

            usuario.debe_cambiar_password = False
            usuario.save(update_fields=["debe_cambiar_password"])

            # Conservamos la sesión después de cambiar la contraseña.
            update_session_auth_hash(request, usuario)

            messages.success(
                request,
                "Tu contraseña fue actualizada correctamente."
            )

            return redirect("core:home")

    else:
        form = PasswordChangeForm(usuario)

    response = render(
        request,
        "accounts/cambiar_password_inicial.html",
        {"form": form},
    )

    response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response["Pragma"] = "no-cache"
    response["Expires"] = "0"

    return response

@login_required(login_url="core:login")
def cambiar_password(request):

    usuario = request.user

    # Esta función es exclusiva para usuarios empresariales.
    if usuario.empresa_id is None:
        return redirect("core:home")

    # Verificamos que el usuario esté ingresando desde su empresa.
    empresa = obtener_empresa_del_subdominio(request)

    if empresa is None or empresa.pk != usuario.empresa_id:
        logout(request)
        return redirect("core:login")

    if request.method == "POST":

        form = PasswordChangeForm(usuario, request.POST)

        if form.is_valid():

            usuario = form.save()

            # Conservamos la sesión después del cambio.
            update_session_auth_hash(request, usuario)

            messages.success(
                request,
                "Tu contraseña fue actualizada correctamente."
            )

            return redirect("core:home")

    else:
        form = PasswordChangeForm(usuario)

    response = render(
        request,
        "accounts/cambiar_password.html",
        {"form": form},
    )

    response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response["Pragma"] = "no-cache"
    response["Expires"] = "0"

    return response

@login_required(login_url="core:login")
@require_POST
def cambiar_permiso_crear_sucursales_vista(request, usuario_id):
    empresa = verificar_acceso_gestion_usuarios(request)
    administrador = get_object_or_404(
        Usuario, pk=usuario_id, empresa_id=empresa.pk,
        rol=Usuario.Rol.ADMINISTRADOR,
    )
    permitir = not administrador.puede_crear_sucursales
    try:
        cambiar_permiso_crear_sucursales(
            administrador_id=administrador.pk,
            actor=request.user,
            permitir=permitir,
        )
        messages.success(
            request,
            "Se otorgó el permiso para crear sucursales."
            if permitir else "Se quitó el permiso para crear sucursales.",
        )
    except (ValidationError, PermissionDenied) as error:
        messages.error(
            request,
            error.messages[0] if isinstance(error, ValidationError) else str(error),
        )
    return redirect("accounts:detalle_usuario", usuario_id=administrador.pk)


@login_required(login_url="core:login")
@require_POST
def cambiar_permiso_cambiar_dominio_vista(request, usuario_id):
    empresa = verificar_acceso_gestion_usuarios(request)
    administrador = get_object_or_404(
        Usuario, pk=usuario_id, empresa_id=empresa.pk,
        rol=Usuario.Rol.ADMINISTRADOR,
    )
    permitir = not administrador.puede_cambiar_dominio
    try:
        cambiar_permiso_cambiar_dominio(
            administrador_id=administrador.pk,
            actor=request.user,
            permitir=permitir,
        )
        messages.success(
            request,
            "Se otorgó el permiso para cambiar el dominio."
            if permitir else "Se quitó el permiso para cambiar el dominio.",
        )
    except (ValidationError, PermissionDenied) as error:
        messages.error(
            request,
            error.messages[0] if isinstance(error, ValidationError) else str(error),
        )
    return redirect("accounts:detalle_usuario", usuario_id=administrador.pk)
