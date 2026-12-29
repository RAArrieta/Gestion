from unittest.mock import patch

from django.core.exceptions import PermissionDenied
from django.test import RequestFactory, TestCase, override_settings
from django.http import HttpResponseRedirect

from apps.accounts.models import Usuario
from apps.businesses.services import activar_empresa, registrar_empresa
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
