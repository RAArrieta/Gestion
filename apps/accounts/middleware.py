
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

        # Estas operaciones no requieren una sucursal operativa.
        rutas_sin_contexto = {
            "core:login",
            "core:logout",
            "core:home",
            "core:sin_sucursales",
            "core:seleccionar_sucursal",
            "accounts:cambiar_password",
            "accounts:cambiar_password_inicial",
            "accounts:desbloquear_selector_sucursales",
            "businesses:cambiar_dominio",
            "businesses:crear_sucursal",
            "businesses:historial_empresa",
        }
        if nombre_ruta in rutas_sin_contexto:
            return None

        from apps.accounts.models import Usuario
        from apps.businesses.models import Sucursal, AsignacionSucursal

        sucursales_activas = Sucursal.objects.filter(
            empresa_id=usuario.empresa_id,
            empresa__activa=True,
            activa=True,
        )
        if usuario.rol == Usuario.Rol.PROPIETARIO:
            sucursales_disponibles = sucursales_activas
        else:
            ids_asignados = AsignacionSucursal.objects.filter(
                usuario_id=usuario.pk,
                activa=True,
                sucursal__activa=True,
                sucursal__empresa_id=usuario.empresa_id,
                sucursal__empresa__activa=True,
            ).values_list("sucursal_id", flat=True)
            sucursales_disponibles = sucursales_activas.filter(
                pk__in=ids_asignados
            )

        cantidad_disponibles = sucursales_disponibles.count()

        # Sin sucursales disponibles no se permite entrar a módulos operativos.
        # Propietarios y Administradores conservan las pantallas de gestión
        # necesarias para corregir asignaciones o administrar la empresa.
        if cantidad_disponibles == 0:
            es_responsable = usuario.rol in (
                Usuario.Rol.PROPIETARIO,
                Usuario.Rol.ADMINISTRADOR,
            )
            if nombre_ruta and nombre_ruta.startswith("accounts:") and es_responsable:
                return None
            return redirect("core:sin_sucursales")

        # Si la sucursal de la sesión fue desactivada o desasignada,
        # se abandona inmediatamente ese contexto. El escritorio elegirá
        # una sucursal válida disponible.
        sucursal_actual_valida = sucursales_disponibles.filter(
            pk=usuario.sucursal_actual_id
        ).exists()
        if not sucursal_actual_valida:
            if nombre_ruta and nombre_ruta.startswith("accounts:"):
                return redirect("core:home")
            return redirect("core:home")

        return None
