from unittest.mock import patch

from django.core.exceptions import PermissionDenied
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.http import HttpResponseRedirect

from apps.accounts.models import Usuario
from apps.businesses.services import activar_empresa, activar_sucursal, registrar_empresa, cambiar_dominio_empresa
from apps.businesses.assignment_services import asignar_usuario_sucursal, desasignar_usuario_sucursal
from .views import cambiar_dominio


@override_settings(GESTIA_DOMINIO_BASE="localhost")
class CambiarDominioVistaTests(TestCase):
    def setUp(self):
        self.central = Usuario.objects.create_superuser(
            username="central_dominio_vista",
            password="ClaveCentral123!",
        )
        self.empresa, _, self.dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa dominio vista",
                "nombre_contacto": "Contacto",
                "email_contacto": "dominio-vista@example.test",
                "telefono_contacto": "3510000000",
            },
            datos_sucursal={"nombre": "Principal"},
            datos_dominio="empresa-vista",
        )
        activar_empresa(empresa_id=self.empresa.pk, actor=self.central)
        self.propietario = Usuario.objects.create_user(
            username="propietario_dominio_vista",
            password="ClavePropietario123!",
            empresa=self.empresa,
            rol=Usuario.Rol.PROPIETARIO,
        )
        self.factory = RequestFactory()

    def _post(self, usuario, subdominio):
        request = self.factory.post(
            "/empresa/dominio/",
            {"subdominio": subdominio},
            HTTP_HOST="empresa-vista.localhost",
        )
        request.user = usuario
        request.session = {}
        with patch("apps.businesses.views.messages.success"), patch(
            "apps.businesses.views.messages.error"
        ), patch("apps.businesses.views.render"):
            return cambiar_dominio(request)

    def test_propietario_cambia_dominio_y_se_redirige_al_nuevo_acceso(self):
        response = self._post(self.propietario, "Nuevo-Nombre")
        self.assertIsInstance(response, HttpResponseRedirect)
        self.assertEqual(response["Location"], "http://nuevo-nombre.localhost/login/?dominio_actualizado=1")
        self.dominio.refresh_from_db()
        self.assertFalse(self.dominio.vigente)
        self.assertTrue(
            self.empresa.dominios.filter(
                subdominio="nuevo-nombre",
                vigente=True,
            ).exists()
        )

    def test_empleado_no_puede_cambiar_dominio(self):
        empleado = Usuario.objects.create_user(
            username="empleado_dominio_vista",
            password="ClaveEmpleado123!",
            empresa=self.empresa,
            rol=Usuario.Rol.EMPLEADO,
        )
        request = self.factory.get(
            "/empresa/dominio/",
            HTTP_HOST="empresa-vista.localhost",
        )
        request.user = empleado
        with self.assertRaises(PermissionDenied):
            cambiar_dominio(request)


    def test_administrador_necesita_permiso_explicito_para_cambiar_dominio(self):
        administrador = Usuario.objects.create_user(
            username="admin_dominio_delegado",
            password="ClaveAdmin123!",
            empresa=self.empresa,
            rol=Usuario.Rol.ADMINISTRADOR,
        )
        with self.assertRaises(PermissionDenied):
            self._post(administrador, "dominio-sin-permiso")

        from apps.accounts.services import cambiar_permiso_cambiar_dominio
        cambiar_permiso_cambiar_dominio(
            administrador_id=administrador.pk,
            actor=self.propietario,
            permitir=True,
        )
        administrador.refresh_from_db()
        response = self._post(administrador, "dominio-autorizado")
        self.assertIsInstance(response, HttpResponseRedirect)
        self.assertIn("dominio-autorizado.localhost", response["Location"])

    def test_cambiar_dominio_invalida_sesiones_empresariales(self):
        from apps.businesses.services import cambiar_dominio_empresa
        segundo_usuario = Usuario.objects.create_user(
            username="empleado_sesion_dominio",
            password="ClaveEmpleado123!",
            empresa=self.empresa,
            rol=Usuario.Rol.EMPLEADO,
        )
        usuario_inactivo = Usuario.objects.create_user(
            username="inactivo_sesion_dominio",
            password="ClaveEmpleado123!",
            empresa=self.empresa,
            rol=Usuario.Rol.EMPLEADO,
            is_active=False,
        )
        self.propietario.sesion_activa = "sesion-propietario-activa"
        self.propietario.save(update_fields=["sesion_activa"])
        segundo_usuario.sesion_activa = "sesion-empleado-activa"
        segundo_usuario.save(update_fields=["sesion_activa"])
        usuario_inactivo.sesion_activa = "sesion-inactiva"
        usuario_inactivo.save(update_fields=["sesion_activa"])

        cambiar_dominio_empresa(
            empresa_id=self.empresa.pk,
            actor=self.propietario,
            nuevo_subdominio="dominio-nuevo-sesiones",
        )
        self.propietario.refresh_from_db()
        segundo_usuario.refresh_from_db()
        self.assertIsNone(self.propietario.sesion_activa)
        self.assertIsNone(segundo_usuario.sesion_activa)
        usuario_inactivo.refresh_from_db()
        self.assertIsNone(usuario_inactivo.sesion_activa)


    def test_historiales_empresariales_se_muestran_en_una_pantalla(self):
        activar_sucursal(sucursal_id=self.empresa.sucursales.get().pk, actor=self.central)
        empleado = Usuario.objects.create_user(
            username="empleado_historial",
            password="ClaveEmpleado123!",
            empresa=self.empresa,
            rol=Usuario.Rol.EMPLEADO,
        )
        sucursal = self.empresa.sucursales.get()
        asignar_usuario_sucursal(
            usuario_id=empleado.pk,
            sucursal_id=sucursal.pk,
            actor=self.propietario,
        )
        desasignar_usuario_sucursal(
            usuario_id=empleado.pk,
            sucursal_id=sucursal.pk,
            actor=self.propietario,
        )
        cambiar_dominio_empresa(
            empresa_id=self.empresa.pk,
            actor=self.propietario,
            nuevo_subdominio="empresa-historial",
        )

        login_response = self.client.post(
            reverse("core:login"),
            {
                "username": self.propietario.username,
                "password": "ClavePropietario123!",
            },
            HTTP_HOST="empresa-historial.localhost",
        )
        self.assertEqual(login_response.status_code, 302)

        # La primera visita al escritorio establece la sucursal actual
        # antes de acceder a las funciones que requieren ese contexto.
        home_response = self.client.get(
            reverse("core:home"),
            HTTP_HOST="empresa-historial.localhost",
        )
        self.assertEqual(home_response.status_code, 200)

        response = self.client.get(
            reverse("businesses:historial_empresa"),
            HTTP_HOST="empresa-historial.localhost",
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Cambios de asignaciones de sucursales")
        self.assertContains(response, "Activaciones y desactivaciones")
        self.assertContains(response, "Cambios de dominio")
        self.assertContains(response, "empresa-vista.localhost")
        self.assertContains(response, "empresa-historial.localhost")
        self.assertNotContains(response, 'class="abrir-sucursal"')
