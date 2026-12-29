
import time
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth import logout
from django.http import HttpResponseForbidden
from django.shortcuts import redirect
from django.utils.deprecation import MiddlewareMixin

from apps.accounts.session_services import liberar_sesion_activa
from apps.businesses.domain_services import obtener_empresa_por_request, obtener_host


class BloqueoUsuarioMiddleware(MiddlewareMixin):

    @staticmethod
    def _es_archivo_estatico(path):
        static_path = urlsplit(settings.STATIC_URL).path.strip("/")
        if not static_path:
            return False
        prefijo = f"/{static_path}"
        return path == prefijo or path.startswith(f"{prefijo}/")

    def process_request(self, request):
        # Los archivos estáticos no cuentan como actividad.
        if self._es_archivo_estatico(request.path_info):
            return None

        usuario = request.user

        if not usuario.is_authenticated:
            return None

        es_usuario_central = usuario.empresa_id is None

        # Una sesión solo puede utilizarse en el dominio al que pertenece.
        # No cerramos la sesión válida al detectar una petición desde otro host:
        # así evitamos que la reutilización de una cookie provoque un cierre
        # de sesión remoto por denegación de servicio.
        host = obtener_host(request)
        if es_usuario_central:
            dominio_base = getattr(
                settings, "GESTIA_DOMINIO_BASE", "gestia.com"
            ).strip().lower().strip(".")
            if host not in {dominio_base, "localhost", "127.0.0.1"}:
                return HttpResponseForbidden(
                    "La sesión central no puede utilizarse en este dominio."
                )
        else:
            empresa_request = obtener_empresa_por_request(request)
            if (
                empresa_request is None
                or empresa_request.pk != usuario.empresa_id
            ):
                return HttpResponseForbidden(
                    "La sesión no pertenece a esta empresa."
                )

        clave_sesion = request.session.session_key

        # Verificar que esta sea la sesión registrada del usuario.
        if (
            not clave_sesion
            or usuario.sesion_activa != clave_sesion
        ):
            logout(request)

            if es_usuario_central:
                return redirect("/admin/login/")

            return redirect("core:login")

        # Bloqueo por intentos fallidos.
        if (
            usuario.empresa_id is not None
            and usuario.bloqueado_por_intentos
        ):
            liberar_sesion_activa(usuario, clave_sesion)
            logout(request)
            return redirect("core:login")

        # Control de inactividad.
        ahora = time.time()
        ultima_actividad = request.session.get("ultima_actividad")

        tiempo_maximo = settings.SESSION_COOKIE_AGE

        if ultima_actividad is not None:
            tiempo_inactivo = ahora - ultima_actividad

            if tiempo_inactivo >= tiempo_maximo:

                liberar_sesion_activa(usuario, clave_sesion)
                logout(request)

                if es_usuario_central:
                    return redirect("/admin/login/")

                return redirect("core:login")

        # Registrar la actividad actual.
        request.session["ultima_actividad"] = ahora

        return None

    def process_view(self, request, view_func, view_args, view_kwargs):
        usuario = request.user
        if not usuario.is_authenticated or usuario.empresa_id is None:
            return None
        if self._es_archivo_estatico(request.path_info):
            return None

        nombre_ruta = getattr(request.resolver_match, "view_name", None)

        # Mientras el cambio obligatorio de contraseña esté pendiente,
        # solo se permite cambiarla o cerrar sesión.
        if usuario.debe_cambiar_password:
            rutas_permitidas = {
                "accounts:cambiar_password_inicial",
                "core:logout",
            }
            if nombre_ruta not in rutas_permitidas:
                return redirect("accounts:cambiar_password_inicial")
            return None

        # El selector y las rutas de cambio de contraseña no requieren
        # tener una sucursal seleccionada.
        rutas_sin_contexto = {
            "core:login",
            "core:logout",
            "core:seleccionar_sucursal",
            "accounts:cambiar_password",
            "accounts:cambiar_password_inicial",
            "accounts:desbloquear_selector_sucursales",
            "businesses:cambiar_dominio",
            "businesses:crear_sucursal",
        }
        if nombre_ruta in rutas_sin_contexto:
            return None

        # Las pantallas de administración de cuentas y asignaciones no son
        # módulos operativos: conservan sus propios controles de autorización.
        if nombre_ruta and nombre_ruta.startswith("accounts:"):
            return None

        from apps.accounts.models import Usuario
        from apps.businesses.models import Sucursal, AsignacionSucursal

        sucursales_activas = Sucursal.objects.filter(
            empresa_id=usuario.empresa_id,
            empresa__activa=True,
            activa=True,
        )
        if usuario.rol == Usuario.Rol.PROPIETARIO:
            permitido = sucursales_activas.filter(
                pk=usuario.sucursal_actual_id
            ).exists()
        else:
            permitido = AsignacionSucursal.objects.filter(
                usuario_id=usuario.pk,
                activa=True,
                sucursal_id=usuario.sucursal_actual_id,
                sucursal__activa=True,
                sucursal__empresa_id=usuario.empresa_id,
                sucursal__empresa__activa=True,
            ).exists()

        if not permitido:
            return redirect("core:seleccionar_sucursal")

        return None
