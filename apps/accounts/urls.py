from django.urls import path

from . import views


app_name = "accounts"


urlpatterns = [
    # Listado de usuarios
    path(
        "usuarios/",
        views.lista_usuarios,
        name="lista_usuarios",
    ),

    # Detalle de un usuario
    path(
        "usuarios/<int:usuario_id>/",
        views.detalle_usuario,
        name="detalle_usuario",
    ),

    # Edición de datos personales
    path(
        "usuarios/<int:usuario_id>/editar/",
        views.editar_usuario,
        name="editar_usuario",
    ),

    # Otorgar o quitar permiso de edición a un Administrador
    path(
        "usuarios/<int:usuario_id>/permiso-edicion/",
        views.cambiar_permiso_edicion_usuarios_vista,
        name="cambiar_permiso_edicion",
    ),

    # Otorgar o quitar permiso de creación a un Administrador
    path(
        "usuarios/<int:usuario_id>/permiso-creacion/",
        views.cambiar_permiso_creacion_usuarios_vista,
        name="cambiar_permiso_creacion",
    ),

    # Activar o desactivar una cuenta
    path(
        "usuarios/<int:usuario_id>/estado/",
        views.cambiar_estado_usuario_vista,
        name="cambiar_estado_usuario",
    ),

    # Administrar permiso de activación y desactivación
    path(
        "usuarios/<int:usuario_id>/permiso-estado/",
        views.cambiar_permiso_activar_desactivar_usuarios_vista,
        name="cambiar_permiso_estado",
    ),

    path(
        "usuarios/<int:usuario_id>/permiso-sucursales/",
        views.cambiar_permiso_asignar_sucursales_vista,
        name="cambiar_permiso_sucursales",
    ),
    path(
        "usuarios/<int:usuario_id>/permiso-crear-sucursales/",
        views.cambiar_permiso_crear_sucursales_vista,
        name="cambiar_permiso_crear_sucursales",
    ),
    path(
        "usuarios/<int:usuario_id>/permiso-cambiar-dominio/",
        views.cambiar_permiso_cambiar_dominio_vista,
        name="cambiar_permiso_cambiar_dominio",
    ),
    path(
        "usuarios/<int:usuario_id>/sucursales/",
        views.gestionar_sucursales_usuario,
        name="gestionar_sucursales_usuario",
    ),

    path(
        "usuarios/<int:usuario_id>/desbloquear-selector-sucursales/",
        views.desbloquear_selector_sucursales_vista,
        name="desbloquear_selector_sucursales",
    ),

    # Desbloqueo de usuario
    path(
        "usuarios/<int:usuario_id>/desbloquear/",
        views.desbloquear_usuario_vista,
        name="desbloquear_usuario",
    ),

    # Crear un nuevo usuario
    path(
        "usuarios/nuevo/",
        views.crear_usuario_vista,
        name="crear_usuario",
    ),

    # Cambio obligatorio de contraseña en el primer ingreso
    path(
        "cambiar-password-inicial/",
        views.cambiar_password_inicial,
        name="cambiar_password_inicial",
    ),

    # Cambio voluntario de contraseña
    path(
        "cambiar-password/",
        views.cambiar_password,
        name="cambiar_password",
    ),

    path(
        "usuarios/<int:usuario_id>/restablecer-password/",
        views.restablecer_password_usuario_vista,
        name="restablecer_password",
    ),

]

