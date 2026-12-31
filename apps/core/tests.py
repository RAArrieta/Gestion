from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.http import HttpResponse
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import Usuario, autorizar_cambios_cuenta
from apps.businesses.assignment_services import asignar_usuario_sucursal
from apps.businesses.models import RegistroCambioSucursal
from apps.businesses.services import (
    activar_empresa,
    activar_sucursal,
    registrar_empresa,
    registrar_sucursal,
)
from apps.accounts.managers import autorizar_cambios_bloqueo
from .views import seleccionar_sucursal


class BloqueoSelectorSucursalTests(TestCase):
    def setUp(self):
        self.central = Usuario.objects.create_superuser(
            username="central_selector",
            password="ClaveCentral123!",
        )
        self.empresa, self.sucursal_actual, _ = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa selector",
                "nombre_contacto": "Contacto",
                "email_contacto": "selector@example.test",
                "telefono_contacto": "3510000000",
            },
            datos_sucursal={"nombre": "Principal"},
            datos_dominio="selector-test",
        )
        activar_empresa(empresa_id=self.empresa.pk, actor=self.central)
        activar_sucursal(sucursal_id=self.sucursal_actual.pk, actor=self.central)
        self.sucursal_nueva = registrar_sucursal(
            empresa_id=self.empresa.pk,
            datos_sucursal={"nombre": "Sucursal dos"},
            actor=self._crear_propietario(),
        )
        activar_sucursal(sucursal_id=self.sucursal_nueva.pk, actor=self.central)
        self.empleado = Usuario.objects.create_user(
            username="empleado_selector",
            password="ClaveEmpleado123!",
            empresa=self.empresa,
            rol=Usuario.Rol.EMPLEADO,
        )
        asignar_usuario_sucursal(
            usuario_id=self.empleado.pk,
            sucursal_id=self.sucursal_actual.pk,
            actor=self.propietario,
        )
        asignar_usuario_sucursal(
            usuario_id=self.empleado.pk,
            sucursal_id=self.sucursal_nueva.pk,
            actor=self.propietario,
        )
        self.empleado.sucursal_actual = self.sucursal_actual
        with autorizar_cambios_cuenta():
            self.empleado.save(update_fields=["sucursal_actual"])
        self.factory = RequestFactory()

    def _crear_propietario(self):
        self.propietario = Usuario.objects.create_user(
            username="propietario_selector",
            password="ClavePropietario123!",
            empresa=self.empresa,
            rol=Usuario.Rol.PROPIETARIO,
        )
        return self.propietario

    def _post_selector(self, password):
        request = self.factory.post(
            "/sucursal/cambiar/",
            {
                "sucursal_id": str(self.sucursal_nueva.pk),
                "password": password,
            },
        )
        request.user = self.empleado
        request.session = {}
        with patch("apps.core.views.messages.error"), patch(
            "apps.core.views.messages.success"
        ), patch("apps.core.views.render", return_value=HttpResponse()):
            return seleccionar_sucursal(request)

    def test_selector_se_bloquea_exactamente_al_tercer_intento(self):
        for intento in (1, 2):
            self._post_selector("ContraseñaIncorrecta123!")
            self.empleado.refresh_from_db()
            self.assertFalse(self.empleado.selector_bloqueado)
            self.assertEqual(self.empleado.intentos_cambio_sucursal, intento)

        self._post_selector("ContraseñaIncorrecta123!")
        self.empleado.refresh_from_db()
        self.assertTrue(self.empleado.selector_bloqueado)
        self.assertEqual(self.empleado.intentos_cambio_sucursal, 0)

    def test_orm_directo_no_puede_modificar_el_bloqueo_del_selector(self):
        with self.assertRaises(ValidationError):
            Usuario.objects.filter(pk=self.empleado.pk).update(
                selector_bloqueado=True,
            )

    def test_un_selector_bloqueado_no_acumula_mas_intentos(self):
        with autorizar_cambios_bloqueo():
            self.empleado.selector_bloqueado = True
            self.empleado.save(update_fields=["selector_bloqueado"])

        self._post_selector("ContraseñaIncorrecta123!")
        self.empleado.refresh_from_db()
        self.assertTrue(self.empleado.selector_bloqueado)
        self.assertEqual(self.empleado.intentos_cambio_sucursal, 0)

    def test_contrasena_correcta_cambia_sucursal_y_registra_auditoria(self):
        response = self._post_selector("ClaveEmpleado123!")
        self.empleado.refresh_from_db()
        self.assertEqual(self.empleado.sucursal_actual_id, self.sucursal_nueva.pk)
        self.assertEqual(
            RegistroCambioSucursal.objects.filter(usuario=self.empleado).count(),
            1,
        )
        self.assertEqual(response.status_code, 302)

    def test_no_muestra_selector_si_solo_tiene_una_sucursal(self):
        from apps.businesses.assignment_services import desasignar_usuario_sucursal
        desasignar_usuario_sucursal(
            usuario_id=self.empleado.pk,
            sucursal_id=self.sucursal_nueva.pk,
            actor=self.propietario,
        )
        request = self.factory.get("/sucursal/cambiar/")
        request.user = self.empleado
        request.session = {}
        response = seleccionar_sucursal(request)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("core:home"))
        self.empleado.refresh_from_db()
        self.assertEqual(self.empleado.sucursal_actual_id, self.sucursal_actual.pk)


@override_settings(GESTIA_DOMINIO_BASE="localhost")
class ControlAccesoPorSucursalTests(TestCase):
    def setUp(self):
        self.central = Usuario.objects.create_superuser(
            username="central_control_sucursal",
            password="Central123!Seguro",
        )
        self.empresa, self.sucursal, _ = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa control sucursal",
                "nombre_contacto": "Contacto",
                "email_contacto": "control-sucursal@example.test",
                "telefono_contacto": "3510000000",
            },
            datos_sucursal={"nombre": "Principal"},
            datos_dominio="control-sucursal",
        )
        activar_empresa(empresa_id=self.empresa.pk, actor=self.central)
        activar_sucursal(sucursal_id=self.sucursal.pk, actor=self.central)
        self.empleado = Usuario.objects.create_user(
            username="empleado_sin_sucursal",
            password="Empleado123!Seguro",
            empresa=self.empresa,
            rol=Usuario.Rol.EMPLEADO,
        )
        self.host = "control-sucursal.localhost"

    def _iniciar_sesion(self):
        response = self.client.post(
            "/login/",
            {
                "username": self.empleado.username,
                "password": "Empleado123!Seguro",
            },
            HTTP_HOST=self.host,
        )
        self.assertEqual(response.status_code, 302)

    def test_usuario_sin_sucursales_no_puede_navegar_por_modulos(self):
        self._iniciar_sesion()
        response = self.client.get(
            reverse("accounts:lista_usuarios"),
            HTTP_HOST=self.host,
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("core:sin_sucursales"))

        response = self.client.get(
            reverse("core:sin_sucursales"),
            HTTP_HOST=self.host,
        )
        self.assertEqual(response.status_code, 403)
        self.assertContains(
            response,
            "Tu cuenta no tiene asignada ninguna sucursal activa de la empresa.",
            status_code=403,
        )
        self.assertNotContains(response, "Caja", status_code=403)
        self.assertNotContains(response, "Productos", status_code=403)

    def test_propietario_y_administrador_sin_sucursales_no_pueden_administrar_usuarios(self):
        from apps.businesses.services import desactivar_sucursal

        desactivar_sucursal(
            sucursal_id=self.sucursal.pk,
            actor=self.central,
        )

        for rol, username in (
            (Usuario.Rol.PROPIETARIO, "propietario_sin_sucursal"),
            (Usuario.Rol.ADMINISTRADOR, "administrador_sin_sucursal"),
        ):
            with self.subTest(rol=rol):
                usuario = Usuario.objects.create_user(
                    username=username,
                    password="Clave123!Seguro",
                    empresa=self.empresa,
                    rol=rol,
                )
                response = self.client.post(
                    "/login/",
                    {"username": username, "password": "Clave123!Seguro"},
                    HTTP_HOST=self.host,
                )
                self.assertEqual(response.status_code, 302)

                response = self.client.get(
                    reverse("accounts:lista_usuarios"),
                    HTTP_HOST=self.host,
                )
                self.assertEqual(response.status_code, 302)
                self.assertEqual(
                    response.url,
                    reverse("core:sin_sucursales"),
                )

                # Tampoco puede administrar sucursales, dominio ni historiales.
                for ruta in (
                    "businesses:crear_sucursal",
                    "businesses:cambiar_dominio",
                    "businesses:historial_empresa",
                ):
                    response = self.client.get(
                        reverse(ruta),
                        HTTP_HOST=self.host,
                    )
                    self.assertEqual(response.status_code, 302)
                    self.assertEqual(
                        response.url,
                        reverse("core:sin_sucursales"),
                    )

                # La cuenta conserva el acceso a su propia contraseña.
                response = self.client.get(
                    reverse("accounts:cambiar_password"),
                    HTTP_HOST=self.host,
                )
                self.assertEqual(response.status_code, 200)

                # Y también puede cerrar sesión.
                response = self.client.post(
                    reverse("core:logout"),
                    HTTP_HOST=self.host,
                )
                self.assertEqual(response.status_code, 302)
                self.assertEqual(response.url, reverse("core:login"))


    def test_sucursal_desactivada_se_abandona_en_la_siguiente_peticion(self):
        propietario = Usuario.objects.create_user(
            username="propietario_control_sucursal",
            password="Propietario123!Seguro",
            empresa=self.empresa,
            rol=Usuario.Rol.PROPIETARIO,
        )
        segunda = registrar_sucursal(
            empresa_id=self.empresa.pk,
            datos_sucursal={"nombre": "Segunda"},
            actor=propietario,
        )
        activar_sucursal(sucursal_id=segunda.pk, actor=self.central)
        asignar_usuario_sucursal(
            usuario_id=self.empleado.pk,
            sucursal_id=self.sucursal.pk,
            actor=propietario,
        )
        asignar_usuario_sucursal(
            usuario_id=self.empleado.pk,
            sucursal_id=segunda.pk,
            actor=propietario,
        )
        self.empleado.sucursal_actual = self.sucursal
        with autorizar_cambios_cuenta():
            self.empleado.save(update_fields=["sucursal_actual"])

        self._iniciar_sesion()
        from apps.businesses.services import desactivar_sucursal
        desactivar_sucursal(sucursal_id=self.sucursal.pk, actor=self.central)

        response = self.client.get("/", HTTP_HOST=self.host)
        self.assertEqual(response.status_code, 200)
        self.empleado.refresh_from_db()
        self.assertEqual(self.empleado.sucursal_actual_id, segunda.pk)
