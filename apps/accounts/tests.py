from django.contrib.auth import authenticate
from django.test import TestCase, RequestFactory
from django.urls import reverse

from apps.accounts.models import Usuario, autorizar_cambios_cuenta
from apps.accounts.managers import autorizar_cambios_bloqueo
from apps.businesses.services import (
    registrar_empresa,
    activar_empresa,
    activar_sucursal,
)
from apps.businesses.assignment_services import asignar_usuario_sucursal

from django.core.exceptions import PermissionDenied, ValidationError

from apps.accounts.services import (
    desbloquear_usuario,
    activar_usuario,
    desactivar_usuario,
    cambiar_permiso_activar_desactivar_usuarios,
    restablecer_password_usuario,
)

from django.conf import settings
from django.contrib.auth.models import AnonymousUser
from django.contrib.sessions.middleware import SessionMiddleware

from apps.accounts.session_services import iniciar_sesion_exclusiva

from datetime import timedelta

from django.contrib.sessions.models import Session
from django.utils import timezone

from django.test import Client


def iniciar_sesion_cliente(client, usuario, host, backend):
    """
    Inicia una sesión exclusiva y entrega su cookie
    al cliente de pruebas.
    """

    request = RequestFactory().post(
        "/",
        HTTP_HOST=host,
    )

    middleware = SessionMiddleware(lambda request: None)
    middleware.process_request(request)

    request.user = AnonymousUser()
    usuario.backend = backend

    iniciada = iniciar_sesion_exclusiva(request, usuario)

    if not iniciada:
        raise AssertionError(
            "No se pudo iniciar la sesión exclusiva de prueba."
        )

    client.cookies[settings.SESSION_COOKIE_NAME] = (
        request.session.session_key
    )

    return request.session.session_key

class AutenticacionEmpresaTests(TestCase):

    def setUp(self):

        self.admin = Usuario.objects.create_superuser(
            username="admin_pruebas",
            password="ClaveCentralPrueba123!"
        )

        self.empresa, self.sucursal, self.dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa de prueba",
                "nombre_contacto": "Contacto de prueba",
                "email_contacto": "contacto@example.com",
                "telefono_contacto": "3510000000",
            },
            datos_sucursal={
                "nombre": "Sucursal principal",
            },
            datos_dominio="pruebas",
        )

        activar_empresa(
            empresa_id=self.empresa.pk,
            actor=self.admin,
        )

        self.usuario = Usuario.objects.create_user(
            username="empleado_prueba",
            password="ClaveEmpresaPrueba123!",
            empresa=self.empresa,
            rol=Usuario.Rol.EMPLEADO,
        )

        self.factory = RequestFactory()

    def autenticar_empresa(self, password):

        request = self.factory.post(
            "/",
            HTTP_HOST="pruebas.localhost",
        )

        return authenticate(
            request,
            username="empleado_prueba",
            password=password,
        )

    def test_primer_intento_fallido(self):

        self.assertIsNone(
            self.autenticar_empresa("incorrecta")
        )

        self.usuario.refresh_from_db()

        self.assertEqual(self.usuario.intentos_fallidos, 1)
        self.assertFalse(self.usuario.bloqueado_por_intentos)

    def test_segundo_intento_fallido(self):

        self.autenticar_empresa("incorrecta")
        self.autenticar_empresa("incorrecta")

        self.usuario.refresh_from_db()

        self.assertEqual(self.usuario.intentos_fallidos, 2)
        self.assertFalse(self.usuario.bloqueado_por_intentos)

    def test_tercer_intento_fallido_bloquea_usuario(self):

        for _ in range(3):
            self.autenticar_empresa("incorrecta")

        self.usuario.refresh_from_db()

        self.assertEqual(self.usuario.intentos_fallidos, 3)
        self.assertTrue(self.usuario.bloqueado_por_intentos)

    def test_contrasena_correcta_reinicia_intentos(self):

        self.autenticar_empresa("incorrecta")
        self.autenticar_empresa("incorrecta")

        usuario = self.autenticar_empresa(
            "ClaveEmpresaPrueba123!"
        )

        self.usuario.refresh_from_db()

        self.assertEqual(usuario.pk, self.usuario.pk)
        self.assertEqual(self.usuario.intentos_fallidos, 0)
        self.assertFalse(self.usuario.bloqueado_por_intentos)

    def test_usuario_bloqueado_no_puede_autenticarse(self):

        with autorizar_cambios_bloqueo():


            self.usuario.intentos_fallidos = 3


            self.usuario.bloqueado_por_intentos = True


            self.usuario.save(


                update_fields=[


                    "intentos_fallidos",


                    "bloqueado_por_intentos",


                ]


            )

        usuario = self.autenticar_empresa(
            "ClaveEmpresaPrueba123!"
        )

        self.assertIsNone(usuario)

    def test_usuario_inactivo_no_puede_autenticarse(self):

        desactivar_usuario(usuario_id=self.usuario.pk, actor=self.admin)

        usuario = self.autenticar_empresa("incorrecta")

        self.usuario.refresh_from_db()

        self.assertIsNone(usuario)
        self.assertEqual(self.usuario.intentos_fallidos, 0)

    def test_sesion_existente_se_cierra_al_bloquear_usuario(self):

        iniciar_sesion_cliente(
            self.client,
            self.usuario,
            "pruebas.localhost",
            "apps.accounts.backends.AutenticacionEmpresaBackend",
        )

        with autorizar_cambios_bloqueo():


            self.usuario.intentos_fallidos = 3


            self.usuario.bloqueado_por_intentos = True


            self.usuario.save(


                update_fields=[


                    "intentos_fallidos",


                    "bloqueado_por_intentos",


                ]


            )

        response = self.client.get(
            reverse("core:home"),
            HTTP_HOST="pruebas.localhost",
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("core:login"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_autenticacion_central_sigue_funcionando(self):

        request = self.factory.post(
            "/",
            HTTP_HOST="localhost",
        )

        usuario = authenticate(
            request,
            username="admin_pruebas",
            password="ClaveCentralPrueba123!",
        )

        self.assertIsNotNone(usuario)
        self.assertEqual(usuario.pk, self.admin.pk)

        self.admin.refresh_from_db()

        self.assertEqual(self.admin.intentos_fallidos, 0)
        self.assertFalse(self.admin.bloqueado_por_intentos)


class DesbloquearUsuarioTests(TestCase):

    def setUp(self):

        self.admin = Usuario.objects.create_superuser(
            username="admin_pruebas",
            password="ClaveCentralPrueba123!",
        )

        self.administrador_central = Usuario.objects.create_user(
            username="administrador_central_prueba",
            password="ClaveCentralPrueba123!",
            is_staff=True,
            is_superuser=False,
        )

        self.empresa, self.sucursal, self.dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa de prueba",
                "nombre_contacto": "Contacto de prueba",
                "email_contacto": "contacto@example.com",
                "telefono_contacto": "3510000000",
            },
            datos_sucursal={
                "nombre": "Sucursal principal",
            },
            datos_dominio="pruebas",
        )

        activar_empresa(
            empresa_id=self.empresa.pk,
            actor=self.admin,
        )

        self.usuario = Usuario.objects.create_user(
            username="empleado_prueba",
            password="ClaveEmpresaPrueba123!",
            empresa=self.empresa,
            rol=Usuario.Rol.EMPLEADO,
        )

        with autorizar_cambios_bloqueo():


            self.usuario.intentos_fallidos = 3


            self.usuario.bloqueado_por_intentos = True


            self.usuario.save(


                update_fields=[


                    "intentos_fallidos",


                    "bloqueado_por_intentos",


                ]


            )

        self.propietario = Usuario.objects.create_user(
            username="propietario_prueba",
            password="ClavePropietario123!",
            empresa=self.empresa,
            rol=Usuario.Rol.PROPIETARIO,
        )


    def test_propietario_puede_desbloquear(self):

        usuario = desbloquear_usuario(
            usuario_id=self.usuario.pk,
            actor=self.propietario,
        )

        self.assertFalse(usuario.bloqueado_por_intentos)
        self.assertEqual(usuario.intentos_fallidos, 0)

    def test_administrador_puede_desbloquear(self):

        usuario = desbloquear_usuario(
            usuario_id=self.usuario.pk,
            actor=self.usuario_administrador(),
        )

        self.assertFalse(usuario.bloqueado_por_intentos)
        self.assertEqual(usuario.intentos_fallidos, 0)

    def test_empleado_no_puede_desbloquear(self):

        with self.assertRaises(PermissionDenied):
            desbloquear_usuario(
                usuario_id=self.usuario.pk,
                actor=self.usuario,
            )

        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.bloqueado_por_intentos)

    def test_usuario_de_otra_empresa_no_puede_desbloquear(self):

        otra_empresa, _, _ = registrar_empresa(
            datos_empresa={
                "nombre": "Otra empresa",
                "nombre_contacto": "Otro contacto",
                "email_contacto": "otro@example.com",
                "telefono_contacto": "3511111111",
            },
            datos_sucursal={
                "nombre": "Sucursal principal",
            },
            datos_dominio="otraempresa",
        )

        otro_propietario = Usuario.objects.create_user(
            username="propietario_otra",
            password="ClavePropietario123!",
            empresa=otra_empresa,
            rol=Usuario.Rol.PROPIETARIO,
        )

        with self.assertRaises(PermissionDenied):
            desbloquear_usuario(
                usuario_id=self.usuario.pk,
                actor=otro_propietario,
            )

    def test_no_se_puede_desbloquear_usuario_que_no_esta_bloqueado(self):

        with autorizar_cambios_bloqueo():
            self.usuario.bloqueado_por_intentos = False
            self.usuario.intentos_fallidos = 0
            self.usuario.save(
                update_fields=[
                    "bloqueado_por_intentos",
                    "intentos_fallidos",
                ]
            )

        with self.assertRaises(ValidationError):
            desbloquear_usuario(
                usuario_id=self.usuario.pk,
                actor=self.propietario,
            )

    def test_desbloquear_no_reactiva_usuario_inactivo(self):

        desactivar_usuario(usuario_id=self.usuario.pk, actor=self.admin)

        usuario = desbloquear_usuario(
            usuario_id=self.usuario.pk,
            actor=self.propietario,
        )

        self.assertFalse(usuario.is_active)
        self.assertFalse(usuario.bloqueado_por_intentos)

    def usuario_administrador(self):
        return Usuario.objects.create_user(
            username="administrador_prueba",
            password="ClaveAdministrador123!",
            empresa=self.empresa,
            rol=Usuario.Rol.ADMINISTRADOR,
        )

    def test_administrador_central_no_puede_desbloquear(self):
        with self.assertRaises(PermissionDenied):
            desbloquear_usuario(
                usuario_id=self.usuario.pk,
                actor=self.administrador_central,
            )

        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.bloqueado_por_intentos)

    def test_propietario_inactivo_no_puede_desbloquear(self):
        Usuario.objects.create_user(username="segundo_propietario_prueba", password="ClavePropietario123!", empresa=self.empresa, rol=Usuario.Rol.PROPIETARIO)
        desactivar_usuario(usuario_id=self.propietario.pk, actor=self.admin)

        with self.assertRaises(PermissionDenied):
            desbloquear_usuario(
                usuario_id=self.usuario.pk,
                actor=self.propietario,
            )

        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.bloqueado_por_intentos)


class GestionUsuariosVistasTests(TestCase):

    def setUp(self):
        self.admin_central = Usuario.objects.create_superuser(
            username="admin_vistas",
            email="admin@gestia.test",
            password="ClaveCentral123!",
        )

        self.empresa, self.sucursal, self.dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa de prueba",
                "nombre_contacto": "Contacto",
                "email_contacto": "contacto@prueba.test",
                "telefono_contacto": "3511234567",
            },
            datos_sucursal={
                "nombre": "Sucursal principal",
            },
            datos_dominio="pruebas",
        )

        activar_empresa(
            empresa_id=self.empresa.pk,
            actor=self.admin_central,
        )
        activar_sucursal(
            sucursal_id=self.sucursal.pk,
            actor=self.admin_central,
        )

        self.propietario = Usuario.objects.create_user(
            username="propietario_vistas",
            password="Clave123!",
            empresa=self.empresa,
            rol=Usuario.Rol.PROPIETARIO,
        )

        self.administrador = Usuario.objects.create_user(
            username="admin_empresa_vistas",
            password="Clave123!",
            empresa=self.empresa,
            rol=Usuario.Rol.ADMINISTRADOR,
        )

        self.empleado = Usuario.objects.create_user(
            username="empleado_vistas",
            password="Clave123!",
            empresa=self.empresa,
            rol=Usuario.Rol.EMPLEADO,
        )

        # La prueba de permisos debe superar primero el control de sucursales.
        asignar_usuario_sucursal(
            usuario_id=self.empleado.pk,
            sucursal_id=self.sucursal.pk,
            actor=self.propietario,
        )
        asignar_usuario_sucursal(
            usuario_id=self.administrador.pk,
            sucursal_id=self.sucursal.pk,
            actor=self.propietario,
        )

        self.usuario_bloqueado = Usuario.objects.create_user(
            username="bloqueado_vistas",
            password="Clave123!",
            empresa=self.empresa,
            rol=Usuario.Rol.EMPLEADO,
        )
        with autorizar_cambios_bloqueo():

            self.usuario_bloqueado.intentos_fallidos = 3

            self.usuario_bloqueado.bloqueado_por_intentos = True

            self.usuario_bloqueado.save(

                update_fields=[

                    "intentos_fallidos",

                    "bloqueado_por_intentos",

                ]

            )

        self.otra_empresa, self.otra_sucursal, self.otro_dominio = (
            registrar_empresa(
                datos_empresa={
                    "nombre": "Otra empresa",
                    "nombre_contacto": "Otro contacto",
                    "email_contacto": "otro@prueba.test",
                    "telefono_contacto": "3517654321",
                },
                datos_sucursal={
                    "nombre": "Sucursal principal",
                },
                datos_dominio="otra",
            )
        )

        activar_empresa(
            empresa_id=self.otra_empresa.pk,
            actor=self.admin_central,
        )

        self.usuario_otra_empresa = Usuario.objects.create_user(
            username="usuario_otra_empresa",
            password="Clave123!",
            empresa=self.otra_empresa,
            rol=Usuario.Rol.EMPLEADO,
        )

        self.backend = (
            "apps.accounts.backends.AutenticacionEmpresaBackend"
        )

    def ingresar_como(self, usuario, host="pruebas.localhost"):
        iniciar_sesion_cliente(
            self.client,
            usuario,
            host,
            self.backend,
        )

        # En el flujo real, el usuario pasa por el escritorio al iniciar
        # sesión; allí se establece su sucursal actual antes de navegar.
        respuesta_home = self.client.get(
            reverse("core:home"),
            HTTP_HOST=host,
        )
        if respuesta_home.status_code != 200:
            raise AssertionError(
                "El usuario de prueba no pudo establecer su sucursal actual."
            )

        return self.client.get(
            reverse("accounts:lista_usuarios"),
            HTTP_HOST=host,
        )

    def test_propietario_puede_ver_listado(self):
        response = self.ingresar_como(self.propietario)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "propietario_vistas")
        self.assertContains(response, "bloqueado_vistas")

    def test_administrador_puede_ver_listado(self):
        response = self.ingresar_como(self.administrador)

        self.assertEqual(response.status_code, 200)

    def test_empleado_no_puede_ver_listado(self):
        response = self.ingresar_como(self.empleado)

        self.assertEqual(response.status_code, 403)

    def test_no_puede_ingresar_desde_otro_subdominio(self):
        # La sesión se inicia en el dominio legítimo; luego se intenta
        # reutilizarla desde un subdominio perteneciente a otra empresa.
        iniciar_sesion_cliente(
            self.client,
            self.propietario,
            "pruebas.localhost",
            self.backend,
        )

        response = self.client.get(
            reverse("accounts:lista_usuarios"),
            HTTP_HOST="otra.localhost",
        )

        self.assertEqual(response.status_code, 403)

    def test_no_puede_ver_usuario_de_otra_empresa(self):
        self.ingresar_como(self.propietario)

        response = self.client.get(
            reverse(
                "accounts:detalle_usuario",
                args=[self.usuario_otra_empresa.pk],
            ),
            HTTP_HOST="pruebas.localhost",
        )

        self.assertEqual(response.status_code, 404)

    def test_propietario_puede_desbloquear_usuario(self):
        self.ingresar_como(self.propietario)

        response = self.client.post(
            reverse(
                "accounts:desbloquear_usuario",
                args=[self.usuario_bloqueado.pk],
            ),
            HTTP_HOST="pruebas.localhost",
        )

        self.assertEqual(response.status_code, 302)

        self.usuario_bloqueado.refresh_from_db()

        self.assertEqual(self.usuario_bloqueado.intentos_fallidos, 0)
        self.assertFalse(
            self.usuario_bloqueado.bloqueado_por_intentos
        )

    def test_desbloqueo_no_acepta_get(self):
        self.ingresar_como(self.propietario)

        response = self.client.get(
            reverse(
                "accounts:desbloquear_usuario",
                args=[self.usuario_bloqueado.pk],
            ),
            HTTP_HOST="pruebas.localhost",
        )

        self.assertEqual(response.status_code, 405)


class SesionesExclusivasCentralTests(TestCase):

    def setUp(self):
        self.admin_central = Usuario.objects.create_superuser(
            username="admin_sesiones",
            password="ClaveSegura123!",
        )

        self.datos_login = {
            "username": "admin_sesiones",
            "password": "ClaveSegura123!",
        }

        self.url_login = reverse("admin_login_central")
        self.url_logout = reverse("admin_logout_central")

    def test_administrador_central_puede_iniciar_sesion(self):
        respuesta = self.client.post(
            self.url_login,
            self.datos_login,
            HTTP_HOST="localhost",
        )

        self.assertEqual(respuesta.status_code, 302)

        self.admin_central.refresh_from_db()

        clave_sesion = self.client.cookies[
            settings.SESSION_COOKIE_NAME
        ].value

        self.assertEqual(
            self.admin_central.sesion_activa,
            clave_sesion,
        )

        self.assertTrue(
            Session.objects.filter(
                session_key=clave_sesion,
                expire_date__gt=timezone.now(),
            ).exists()
        )

    def test_sesion_central_no_puede_reutilizarse_en_subdominio_empresarial(self):
        respuesta_login = self.client.post(
            self.url_login,
            self.datos_login,
            HTTP_HOST="localhost",
        )
        self.assertEqual(respuesta_login.status_code, 302)

        self.admin_central.refresh_from_db()
        clave_sesion = self.admin_central.sesion_activa

        respuesta = self.client.get(
            reverse("admin:index"),
            HTTP_HOST="empresa-prueba.localhost",
        )

        self.assertEqual(respuesta.status_code, 403)
        self.admin_central.refresh_from_db()
        self.assertEqual(self.admin_central.sesion_activa, clave_sesion)

    def test_segundo_dispositivo_no_puede_iniciar_sesion(self):
        respuesta_primer_login = self.client.post(
            self.url_login,
            self.datos_login,
            HTTP_HOST="localhost",
        )

        self.assertEqual(respuesta_primer_login.status_code, 302)

        self.admin_central.refresh_from_db()
        clave_sesion_original = self.admin_central.sesion_activa

        segundo_cliente = Client()

        respuesta_segundo_login = segundo_cliente.post(
            self.url_login,
            self.datos_login,
            HTTP_HOST="localhost",
        )

        self.assertEqual(respuesta_segundo_login.status_code, 200)

        self.assertContains(
            respuesta_segundo_login,
            "Este usuario ya tiene una sesión activa",
        )

        self.admin_central.refresh_from_db()

        self.assertEqual(
            self.admin_central.sesion_activa,
            clave_sesion_original,
        )

    def test_cerrar_sesion_central_libera_registro(self):
        respuesta_login = self.client.post(
            self.url_login,
            self.datos_login,
            HTTP_HOST="localhost",
        )

        self.assertEqual(respuesta_login.status_code, 302)

        self.admin_central.refresh_from_db()

        self.assertTrue(self.admin_central.sesion_activa)

        respuesta_logout = self.client.post(
            self.url_logout,
            HTTP_HOST="localhost",
        )

        self.assertEqual(respuesta_logout.status_code, 302)

        self.admin_central.refresh_from_db()

        self.assertIsNone(self.admin_central.sesion_activa)


class PrivilegiosDeUsuarioTests(TestCase):

    def setUp(self):
        self.admin_central = Usuario.objects.create_superuser(
            username="admin_privilegios",
            password="ClaveCentral123!",
        )
        self.empresa, _, _ = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa de privilegios",
                "nombre_contacto": "Contacto",
                "email_contacto": "contacto@ejemplo.test",
                "telefono_contacto": "3510000000",
            },
            datos_sucursal={"nombre": "Principal"},
            datos_dominio="empresa-privilegios",
        )
        activar_empresa(
            empresa_id=self.empresa.pk,
            actor=self.admin_central,
        )

    def test_usuario_empresarial_no_puede_ser_staff(self):
        with self.assertRaises(ValidationError):
            Usuario.objects.create_user(
                username="staff_empresa",
                password="ClaveEmpresa123!",
                empresa=self.empresa,
                rol=Usuario.Rol.EMPLEADO,
                is_staff=True,
            )

    def test_usuario_empresarial_no_puede_ser_superusuario(self):
        with self.assertRaises(ValidationError):
            Usuario.objects.create_user(
                username="super_empresa",
                password="ClaveEmpresa123!",
                empresa=self.empresa,
                rol=Usuario.Rol.EMPLEADO,
                is_superuser=True,
            )


class SesionesExclusivasEmpresaTests(TestCase):

    def setUp(self):
        self.admin_central = Usuario.objects.create_superuser(
            username="admin_sesiones_empresa",
            password="ClaveCentral123!",
        )
        self.empresa, _, _ = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa sesiones",
                "nombre_contacto": "Contacto",
                "email_contacto": "contacto@ejemplo.test",
                "telefono_contacto": "3510000000",
            },
            datos_sucursal={"nombre": "Principal"},
            datos_dominio="empresa-sesiones",
        )
        activar_empresa(
            empresa_id=self.empresa.pk,
            actor=self.admin_central,
        )
        self.usuario = Usuario.objects.create_user(
            username="usuario_sesiones",
            password="ClaveEmpresa123!",
            empresa=self.empresa,
            rol=Usuario.Rol.EMPLEADO,
        )
        self.host = "empresa-sesiones.localhost"
        self.url_login = reverse("core:login")
        self.url_logout = reverse("core:logout")
        self.backend = "apps.accounts.backends.AutenticacionEmpresaBackend"

    def iniciar_primera_sesion(self):
        return iniciar_sesion_cliente(
            self.client,
            self.usuario,
            self.host,
            self.backend,
        )

    def test_segundo_dispositivo_no_reemplaza_sesion_empresarial(self):
        clave_original = self.iniciar_primera_sesion()
        segundo_cliente = Client()

        respuesta = segundo_cliente.post(
            self.url_login,
            {
                "username": "usuario_sesiones",
                "password": "ClaveEmpresa123!",
            },
            HTTP_HOST=self.host,
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Este usuario ya tiene una sesión activa")

        self.usuario.refresh_from_db()
        self.assertEqual(self.usuario.sesion_activa, clave_original)

    def test_logout_empresarial_libera_sesion(self):
        self.iniciar_primera_sesion()

        respuesta = self.client.post(
            self.url_logout,
            HTTP_HOST=self.host,
        )

        self.assertEqual(respuesta.status_code, 302)
        self.usuario.refresh_from_db()
        self.assertIsNone(self.usuario.sesion_activa)

    def test_sesion_expirada_permite_nuevo_ingreso(self):
        clave_anterior = self.iniciar_primera_sesion()
        Session.objects.filter(session_key=clave_anterior).delete()

        segundo_cliente = Client()
        respuesta = segundo_cliente.post(
            self.url_login,
            {
                "username": "usuario_sesiones",
                "password": "ClaveEmpresa123!",
            },
            HTTP_HOST=self.host,
        )

        self.assertEqual(respuesta.status_code, 302)
        self.usuario.refresh_from_db()
        self.assertNotEqual(self.usuario.sesion_activa, clave_anterior)
        self.assertTrue(
            Session.objects.filter(
                session_key=self.usuario.sesion_activa,
                expire_date__gt=timezone.now(),
            ).exists()
        )

    def test_sesion_desfasada_no_libera_la_sesion_registrada(self):
        self.iniciar_primera_sesion()
        clave_registrada = "sesion-de-otro-dispositivo"

        Usuario.objects.filter(pk=self.usuario.pk).update(
            sesion_activa=clave_registrada
        )

        respuesta = self.client.get(
            reverse("core:home"),
            HTTP_HOST=self.host,
        )

        self.assertEqual(respuesta.status_code, 302)
        self.usuario.refresh_from_db()
        self.assertEqual(self.usuario.sesion_activa, clave_registrada)

    def test_inactividad_de_120_minutos_libera_sesion(self):
        self.iniciar_primera_sesion()
        sesion = self.client.session
        sesion["ultima_actividad"] = (
            timezone.now().timestamp() - settings.SESSION_COOKIE_AGE - 1
        )
        sesion.save()

        respuesta = self.client.get(
            reverse("core:home"),
            HTTP_HOST=self.host,
        )

        self.assertEqual(respuesta.status_code, 302)
        self.usuario.refresh_from_db()
        self.assertIsNone(self.usuario.sesion_activa)


class ProteccionORMUsuarioTests(TestCase):

    def setUp(self):
        self.admin_central = Usuario.objects.create_superuser(
            username="admin_orm_usuario",
            password="ClaveCentral123!",
        )
        self.empresa, _, _ = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa ORM",
                "nombre_contacto": "Contacto",
                "email_contacto": "contacto@ejemplo.test",
                "telefono_contacto": "3510000000",
            },
            datos_sucursal={"nombre": "Principal"},
            datos_dominio="empresa-orm",
        )
        activar_empresa(
            empresa_id=self.empresa.pk,
            actor=self.admin_central,
        )
        self.usuario = Usuario.objects.create_user(
            username="usuario_orm",
            password="ClaveEmpresa123!",
            empresa=self.empresa,
            rol=Usuario.Rol.EMPLEADO,
        )

    def test_queryset_no_puede_otorgar_superusuario(self):
        with self.assertRaises(ValidationError):
            Usuario.objects.filter(pk=self.usuario.pk).update(
                is_superuser=True,
                is_staff=True,
            )

    def test_queryset_no_puede_cambiar_rol(self):
        with self.assertRaises(ValidationError):
            Usuario.objects.filter(pk=self.usuario.pk).update(
                rol=Usuario.Rol.PROPIETARIO,
            )

    def test_no_se_puede_cambiar_empresa_directamente(self):
        otra_empresa, _, _ = registrar_empresa(
            datos_empresa={
                "nombre": "Otra empresa ORM",
                "nombre_contacto": "Contacto",
                "email_contacto": "otro@ejemplo.test",
                "telefono_contacto": "3510000001",
            },
            datos_sucursal={"nombre": "Principal"},
            datos_dominio="otra-empresa-orm",
        )
        self.usuario.empresa = otra_empresa
        with self.assertRaises(ValidationError):
            self.usuario.save()

    def test_queryset_no_puede_desbloquear_directamente(self):
        with self.assertRaises(ValidationError):
            Usuario.objects.filter(pk=self.usuario.pk).update(
                intentos_fallidos=0,
                bloqueado_por_intentos=False,
            )

    def test_save_no_puede_modificar_bloqueo_directamente(self):
        self.usuario.bloqueado_por_intentos = True
        with self.assertRaises(ValidationError):
            self.usuario.save(update_fields=["bloqueado_por_intentos"])

    def test_bulk_create_de_usuarios_no_esta_permitido(self):
        with self.assertRaises(ValidationError):
            Usuario.objects.bulk_create([
                Usuario(
                    username="usuario_masivo",
                    empresa=self.empresa,
                    rol=Usuario.Rol.EMPLEADO,
                )
            ])


class RestablecimientoPasswordTests(TestCase):

    def setUp(self):
        self.admin_central = Usuario.objects.create_superuser(
            username="admin_reset_password",
            password="ClaveCentral123!",
        )
        self.empresa, _, _ = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa reset",
                "nombre_contacto": "Contacto",
                "email_contacto": "contacto@ejemplo.test",
                "telefono_contacto": "3510000000",
            },
            datos_sucursal={"nombre": "Principal"},
            datos_dominio="empresa-reset",
        )
        activar_empresa(
            empresa_id=self.empresa.pk,
            actor=self.admin_central,
        )
        self.propietario = Usuario.objects.create_user(
            username="propietario_reset",
            password="ClavePropietario123!",
            empresa=self.empresa,
            rol=Usuario.Rol.PROPIETARIO,
        )
        self.empleado = Usuario.objects.create_user(
            username="empleado_reset",
            password="ClaveEmpleado123!",
            empresa=self.empresa,
            rol=Usuario.Rol.EMPLEADO,
        )

    def test_reset_cambia_password_exige_cambio_y_libera_sesion(self):
        self.empleado.sesion_activa = "sesion-anterior-activa"
        self.empleado.save(update_fields=["sesion_activa"])

        usuario, temporal = restablecer_password_usuario(
            usuario_id=self.empleado.pk,
            actor=self.propietario,
        )

        self.assertTrue(usuario.check_password(temporal))
        self.assertTrue(usuario.debe_cambiar_password)
        self.assertIsNone(usuario.sesion_activa)

    def test_propietario_no_puede_restablecer_su_propia_password(self):
        with self.assertRaises(PermissionDenied):
            restablecer_password_usuario(
                usuario_id=self.propietario.pk,
                actor=self.propietario,
            )


class GestionEstadoUsuariosTests(TestCase):

    def setUp(self):
        self.admin_central = Usuario.objects.create_superuser(
            username="admin_estado",
            password="ClaveCentral123!",
        )
        self.empresa, _, _ = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa estado",
                "nombre_contacto": "Contacto",
                "email_contacto": "estado@example.com",
                "telefono_contacto": "3511234567",
            },
            datos_sucursal={"nombre": "Sucursal principal"},
            datos_dominio="estado",
        )
        activar_empresa(empresa_id=self.empresa.pk, actor=self.admin_central)
        self.propietario = Usuario.objects.create_user(
            username="propietario_estado",
            password="Clave123!",
            empresa=self.empresa,
            rol=Usuario.Rol.PROPIETARIO,
        )
        self.administrador = Usuario.objects.create_user(
            username="admin_estado_empresa",
            password="Clave123!",
            empresa=self.empresa,
            rol=Usuario.Rol.ADMINISTRADOR,
        )
        self.empleado = Usuario.objects.create_user(
            username="empleado_estado",
            password="Clave123!",
            empresa=self.empresa,
            rol=Usuario.Rol.EMPLEADO,
        )

    def test_propietario_puede_desactivar_y_activar_empleado(self):
        desactivar_usuario(usuario_id=self.empleado.pk, actor=self.propietario)
        self.empleado.refresh_from_db()
        self.assertFalse(self.empleado.is_active)
        activar_usuario(usuario_id=self.empleado.pk, actor=self.propietario)
        self.empleado.refresh_from_db()
        self.assertTrue(self.empleado.is_active)

    def test_admin_sin_permiso_no_puede_cambiar_estado(self):
        with self.assertRaises(PermissionDenied):
            desactivar_usuario(usuario_id=self.empleado.pk, actor=self.administrador)

    def test_propietario_puede_otorgar_permiso_y_admin_gestiona_empleados(self):
        cambiar_permiso_activar_desactivar_usuarios(
            administrador_id=self.administrador.pk,
            actor=self.propietario,
            permitir=True,
        )
        self.administrador.refresh_from_db()
        self.assertTrue(self.administrador.puede_activar_desactivar_usuarios)
        desactivar_usuario(usuario_id=self.empleado.pk, actor=self.administrador)
        self.empleado.refresh_from_db()
        self.assertFalse(self.empleado.is_active)

    def test_admin_con_permiso_no_puede_desactivar_propietario(self):
        cambiar_permiso_activar_desactivar_usuarios(
            administrador_id=self.administrador.pk,
            actor=self.propietario,
            permitir=True,
        )
        with self.assertRaises(PermissionDenied):
            desactivar_usuario(usuario_id=self.propietario.pk, actor=self.administrador)

    def test_no_se_puede_desactivar_al_ultimo_propietario(self):
        with self.assertRaises(PermissionDenied):
            desactivar_usuario(usuario_id=self.propietario.pk, actor=self.propietario)
        self.propietario.refresh_from_db()
        self.assertTrue(self.propietario.is_active)

    def test_se_puede_desactivar_un_propietario_si_queda_otro_activo(self):
        segundo = Usuario.objects.create_user(
            username="segundo_propietario_estado",
            password="Clave123!",
            empresa=self.empresa,
            rol=Usuario.Rol.PROPIETARIO,
        )
        desactivar_usuario(usuario_id=self.propietario.pk, actor=segundo)
        self.propietario.refresh_from_db()
        self.assertFalse(self.propietario.is_active)
        self.assertTrue(Usuario.objects.filter(
            empresa=self.empresa,
            rol=Usuario.Rol.PROPIETARIO,
            is_active=True,
        ).exists())

    def test_desactivar_invalida_sesion_activa(self):
        self.empleado.sesion_activa = "clave-de-sesion"
        self.empleado.save(update_fields=["sesion_activa"])
        desactivar_usuario(usuario_id=self.empleado.pk, actor=self.propietario)
        self.empleado.refresh_from_db()
        self.assertIsNone(self.empleado.sesion_activa)

    def test_orm_directo_no_puede_cambiar_estado_ni_permiso(self):
        with self.assertRaises(ValidationError):
            Usuario.objects.filter(pk=self.empleado.pk).update(is_active=False)
        self.empleado.is_active = False
        with self.assertRaises(ValidationError):
            self.empleado.save(update_fields=["is_active"])

        with self.assertRaises(ValidationError):
            Usuario.objects.filter(pk=self.administrador.pk).update(
                puede_activar_desactivar_usuarios=True
            )
        self.administrador.puede_activar_desactivar_usuarios = True
        with self.assertRaises(ValidationError):
            self.administrador.save(
                update_fields=["puede_activar_desactivar_usuarios"]
            )

    def test_administrador_central_puede_gestionar_cuenta_empresarial(self):
        desactivar_usuario(usuario_id=self.empleado.pk, actor=self.admin_central)
        self.empleado.refresh_from_db()
        self.assertFalse(self.empleado.is_active)

    def test_superusuario_central_puede_reactivar_propietario_si_no_quedan_activos(self):
        # Simula una cuenta heredada o una contingencia previa a esta protección.
        with autorizar_cambios_cuenta():
            self.propietario.is_active = False
            self.propietario.save(update_fields=["is_active"])

        self.assertFalse(
            Usuario.objects.filter(
                empresa=self.empresa,
                rol=Usuario.Rol.PROPIETARIO,
                is_active=True,
            ).exists()
        )

        activar_usuario(
            usuario_id=self.propietario.pk,
            actor=self.admin_central,
        )

        self.propietario.refresh_from_db()
        self.assertTrue(self.propietario.is_active)
        self.assertTrue(
            Usuario.objects.filter(
                empresa=self.empresa,
                rol=Usuario.Rol.PROPIETARIO,
                is_active=True,
            ).exists()
        )



class PermisosDelegadosSucursalesDominioTests(TestCase):
    def setUp(self):
        self.central = Usuario.objects.create_superuser(
            username="central_permisos_delegados",
            password="Central123!Seguro",
        )
        self.empresa, _, _ = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa permisos delegados",
                "nombre_contacto": "Contacto",
                "email_contacto": "delegados@example.test",
                "telefono_contacto": "3510000000",
            },
            datos_sucursal={"nombre": "Principal"},
            datos_dominio="permisos-delegados",
        )
        activar_empresa(empresa_id=self.empresa.pk, actor=self.central)
        self.propietario = Usuario.objects.create_user(
            username="propietario_permisos_delegados",
            password="Propietario123!Seguro",
            empresa=self.empresa,
            rol=Usuario.Rol.PROPIETARIO,
        )
        self.administrador = Usuario.objects.create_user(
            username="admin_permisos_delegados",
            password="Admin123!Seguro",
            empresa=self.empresa,
            rol=Usuario.Rol.ADMINISTRADOR,
        )

    def test_permisos_de_sucursal_y_dominio_comienzan_denegados(self):
        self.assertFalse(self.administrador.puede_crear_sucursales)
        self.assertFalse(self.administrador.puede_cambiar_dominio)

    def test_propietario_puede_otorgar_y_quitar_ambos_permisos(self):
        from apps.accounts.services import (
            cambiar_permiso_crear_sucursales,
            cambiar_permiso_cambiar_dominio,
        )
        cambiar_permiso_crear_sucursales(
            administrador_id=self.administrador.pk,
            actor=self.propietario,
            permitir=True,
        )
        cambiar_permiso_cambiar_dominio(
            administrador_id=self.administrador.pk,
            actor=self.propietario,
            permitir=True,
        )
        self.administrador.refresh_from_db()
        self.assertTrue(self.administrador.puede_crear_sucursales)
        self.assertTrue(self.administrador.puede_cambiar_dominio)

        cambiar_permiso_crear_sucursales(
            administrador_id=self.administrador.pk,
            actor=self.propietario,
            permitir=False,
        )
        cambiar_permiso_cambiar_dominio(
            administrador_id=self.administrador.pk,
            actor=self.propietario,
            permitir=False,
        )
        self.administrador.refresh_from_db()
        self.assertFalse(self.administrador.puede_crear_sucursales)
        self.assertFalse(self.administrador.puede_cambiar_dominio)

    def test_administrador_no_puede_otorgarse_permisos(self):
        from apps.accounts.services import (
            cambiar_permiso_crear_sucursales,
            cambiar_permiso_cambiar_dominio,
        )
        with self.assertRaises(PermissionDenied):
            cambiar_permiso_crear_sucursales(
                administrador_id=self.administrador.pk,
                actor=self.administrador,
                permitir=True,
            )
        with self.assertRaises(PermissionDenied):
            cambiar_permiso_cambiar_dominio(
                administrador_id=self.administrador.pk,
                actor=self.administrador,
                permitir=True,
            )

    def test_orm_directo_no_puede_modificar_permisos_delegados(self):
        with self.assertRaises(ValidationError):
            Usuario.objects.filter(pk=self.administrador.pk).update(
                puede_crear_sucursales=True,
            )
        with self.assertRaises(ValidationError):
            Usuario.objects.filter(pk=self.administrador.pk).update(
                puede_cambiar_dominio=True,
            )

    def test_no_se_puede_crear_administrador_con_permisos_preasignados(self):
        with self.assertRaises(ValidationError):
            Usuario.objects.create_user(
                username="admin_con_permiso_directo",
                password="Admin123!Seguro",
                empresa=self.empresa,
                rol=Usuario.Rol.ADMINISTRADOR,
                puede_crear_sucursales=True,
            )
