from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.businesses.services import activar_empresa, activar_sucursal, registrar_empresa, registrar_sucursal


@override_settings(GESTIA_DOMINIO_BASE="localhost")
class RegistroInicialEmpresaTests(TestCase):
    def datos(self, subdominio="alta-nueva"):
        return {
            "nombre": "Empresa Nueva",
            "razon_social": "Empresa Nueva SRL",
            "cuit": "",
            "nombre_contacto": "Ana Contacto",
            "email_contacto": "contacto@example.test",
            "telefono_contacto": "3511234567",
            "nombre_sucursal": "Casa Central",
            "direccion": "Córdoba",
            "telefono_sucursal": "3511234567",
            "email_sucursal": "sucursal@example.test",
            "subdominio": subdominio,
            "username": "ana.propietaria",
            "first_name": "Ana",
            "last_name": "Propietaria",
            "email": "ana@example.test",
            "password": "R8!pL4#zQ2@vN6",
            "password_confirm": "R8!pL4#zQ2@vN6",
        }

    def test_registro_crea_empresa_sucursal_dominio_y_propietario(self):
        response = self.client.post(reverse("businesses:registro_empresa"), self.datos())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "pendientes de activación")
        User = get_user_model()
        empresa = User.objects.get(username="ana.propietaria").empresa
        self.assertFalse(empresa.activa)
        self.assertEqual(empresa.sucursales.count(), 1)
        self.assertFalse(empresa.sucursales.get().activa)
        self.assertTrue(empresa.dominios.filter(subdominio="alta-nueva", vigente=True).exists())
        propietario = User.objects.get(username="ana.propietaria")
        self.assertEqual(propietario.rol, User.Rol.PROPIETARIO)
        self.assertTrue(propietario.check_password("R8!pL4#zQ2@vN6"))

    def test_registro_rechaza_confirmacion_de_password_distinta(self):
        data = self.datos()
        data["password_confirm"] = "OtraClave123!"
        response = self.client.post(reverse("businesses:registro_empresa"), data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Las contraseñas no coinciden")
        self.assertEqual(get_user_model().objects.filter(username="ana.propietaria").count(), 0)


@override_settings(GESTIA_DOMINIO_BASE="localhost", SESSION_COOKIE_DOMAIN=".localhost")
class AltaSucursalDesdeEmpresaTests(TestCase):
    def setUp(self):
        self.central = get_user_model().objects.create_superuser(
            username="central_sucursal_test", password="Central123!Seguro",
        )
        self.empresa, self.sucursal, self.dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa Sucursales",
                "nombre_contacto": "Contacto",
                "email_contacto": "contacto@sucursales.test",
                "telefono_contacto": "3510000000",
            },
            datos_sucursal={"nombre": "Principal"},
            datos_dominio="empresa-sucursales",
        )
        activar_empresa(empresa_id=self.empresa.pk, actor=self.central)
        activar_sucursal(sucursal_id=self.sucursal.pk, actor=self.central)
        self.propietario = get_user_model().objects.create_user(
            username="propietario_sucursal_test",
            password="Propietario123!Seguro",
            empresa=self.empresa,
            rol=get_user_model().Rol.PROPIETARIO,
        )

    def test_propietario_puede_registrar_sucursal_adicional(self):
        host = "empresa-sucursales.localhost"
        login_response = self.client.post(
            reverse("core:login"),
            {"username": "propietario_sucursal_test", "password": "Propietario123!Seguro"},
            HTTP_HOST=host,
        )
        self.assertEqual(login_response.status_code, 302)
        self.assertEqual(
            self.client.session.get("_auth_user_id"),
            str(self.propietario.pk),
        )

        # El flujo real establece la sucursal actual al visitar el escritorio.
        home_response = self.client.get(
            reverse("core:home"),
            HTTP_HOST=host,
        )
        self.assertEqual(home_response.status_code, 200)

        response = self.client.post(
            reverse("businesses:crear_sucursal"),
            {"nombre": "Sucursal Norte", "direccion": "Av. Norte 123", "telefono": "", "email": ""},
            HTTP_HOST=host,
        )
        self.assertRedirects(
            response,
            reverse("businesses:crear_sucursal"),
            fetch_redirect_response=False,
        )
        nueva = self.empresa.sucursales.get(nombre="Sucursal Norte")
        self.assertFalse(nueva.activa)
        self.assertEqual(
            nueva.asignacion_grupo_precios.grupo.nombre,
            "General",
        )



@override_settings(GESTIA_DOMINIO_BASE="localhost")
class PermisoCreacionSucursalTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.central = User.objects.create_superuser(
            username="central_permiso_crear_sucursal",
            password="Central123!Seguro",
        )
        self.empresa, _, _ = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa permiso crear sucursal",
                "nombre_contacto": "Contacto",
                "email_contacto": "crear-sucursal@example.test",
                "telefono_contacto": "3510000000",
            },
            datos_sucursal={"nombre": "Principal"},
            datos_dominio="permiso-crear-sucursal",
        )
        activar_empresa(empresa_id=self.empresa.pk, actor=self.central)
        self.propietario = User.objects.create_user(
            username="propietario_permiso_sucursal",
            password="Propietario123!Seguro",
            empresa=self.empresa,
            rol=User.Rol.PROPIETARIO,
        )
        self.administrador = User.objects.create_user(
            username="admin_permiso_sucursal",
            password="Admin123!Seguro",
            empresa=self.empresa,
            rol=User.Rol.ADMINISTRADOR,
        )

    def test_administrador_necesita_permiso_explicito_para_crear_sucursal(self):
        with self.assertRaises(PermissionDenied):
            registrar_sucursal(
                empresa_id=self.empresa.pk,
                datos_sucursal={"nombre": "Sucursal bloqueada"},
                actor=self.administrador,
            )

        from apps.accounts.services import cambiar_permiso_crear_sucursales
        cambiar_permiso_crear_sucursales(
            administrador_id=self.administrador.pk,
            actor=self.propietario,
            permitir=True,
        )
        nueva = registrar_sucursal(
            empresa_id=self.empresa.pk,
            datos_sucursal={"nombre": "Sucursal autorizada"},
            actor=self.administrador,
        )
        self.assertFalse(nueva.activa)
