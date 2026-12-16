from django.core.exceptions import ValidationError, PermissionDenied
from django.test import SimpleTestCase, TestCase, RequestFactory
from django.contrib.auth import get_user_model

from .models import validar_cuit, Empresa, Sucursal

from apps.businesses.models import RegistroCambioEstado

from django.contrib import admin
from django.urls import reverse

from .services import (
    registrar_empresa,
    registrar_sucursal,
    desactivar_empresa,
    activar_empresa,
    desactivar_sucursal,
    activar_sucursal,
)
from django.contrib.auth.models import Permission

class ValidarCuitTests(SimpleTestCase):

    def test_cuit_valido(self):
        resultado = validar_cuit("20286520481")
        self.assertIsNone(resultado)

    def test_cuit_vacio_es_aceptado(self):
        resultado = validar_cuit("")
        self.assertIsNone(resultado)

    def test_cuits_con_formato_incorrecto(self):
        cuits_invalidos = [
            "123",
            "2028652048",
            "202865204810",
            "20A86520481",
            "2028-6520481",
        ]

        for cuit in cuits_invalidos:
            with self.subTest(cuit=cuit):
                with self.assertRaises(ValidationError):
                    validar_cuit(cuit)

    def test_cuit_con_digito_verificador_incorrecto(self):
        with self.assertRaises(ValidationError):
            validar_cuit("20286520482")


class EmpresaTests(TestCase):

    def test_crear_empresa_con_cuit_formateado(self):
        empresa = Empresa.objects.create(
            nombre="Empresa de prueba",
            cuit="20-28652048-1",
            nombre_contacto="Juan Pérez",
            email_contacto="juan@ejemplo.com",
            telefono_contacto="3511234567",
        )

        self.assertEqual(empresa.cuit, "20286520481")
        self.assertTrue(
            Empresa.objects.filter(pk=empresa.pk).exists()
        )

    def test_no_crear_empresa_con_cuit_invalido(self):
        with self.assertRaises(ValidationError):
            Empresa.objects.create(
                nombre="Empresa inválida",
                cuit="20286520482",
                nombre_contacto="Juan Pérez",
                email_contacto="juan@ejemplo.com",
                telefono_contacto="3511234567",
            )

        self.assertEqual(Empresa.objects.count(), 0)


class SucursalTests(TestCase):

    def setUp(self):
        self.empresa = Empresa.objects.create(
            nombre="Empresa de prueba",
            nombre_contacto="Juan Pérez",
            email_contacto="juan@ejemplo.com",
            telefono_contacto="3511234567",
            activa=True,
        )

    def test_no_permitir_nombres_repetidos_en_una_empresa(self):
        Sucursal.objects.create(
            empresa=self.empresa,
            nombre="Centro",
        )

        with self.assertRaises(ValidationError):
            Sucursal.objects.create(
                empresa=self.empresa,
                nombre="Centro",
            )

    def test_dos_empresas_pueden_tener_sucursales_con_mismo_nombre(self):
        otra_empresa = Empresa.objects.create(
            nombre="Otra empresa",
            nombre_contacto="María López",
            email_contacto="maria@ejemplo.com",
            telefono_contacto="3519876543",
            activa=True,
        )

        sucursal_1 = Sucursal.objects.create(
            empresa=self.empresa,
            nombre="Centro",
        )

        sucursal_2 = Sucursal.objects.create(
            empresa=otra_empresa,
            nombre="Centro",
        )

        self.assertEqual(sucursal_1.nombre, sucursal_2.nombre)
        self.assertNotEqual(sucursal_1.empresa, sucursal_2.empresa)

    def test_crear_primera_sucursal_en_empresa_inactiva(self):
        empresa_inactiva = Empresa.objects.create(
            nombre="Empresa nueva",
            nombre_contacto="Pedro Gómez",
            email_contacto="pedro@ejemplo.com",
            telefono_contacto="3511111111",
            activa=False,
        )

        sucursal = Sucursal.objects.create(
            empresa=empresa_inactiva,
            nombre="Local principal",
        )

        self.assertEqual(sucursal.empresa, empresa_inactiva)
        self.assertEqual(empresa_inactiva.sucursales.count(), 1)

    def test_no_crear_sucursal_adicional_en_empresa_inactiva(self):
        empresa_inactiva = Empresa.objects.create(
            nombre="Empresa inactiva",
            nombre_contacto="Pedro Gómez",
            email_contacto="pedro@ejemplo.com",
            telefono_contacto="3511111111",
            activa=False,
        )

        Sucursal.objects.create(
            empresa=empresa_inactiva,
            nombre="Centro",
        )

        with self.assertRaises(ValidationError):
            Sucursal.objects.create(
                empresa=empresa_inactiva,
                nombre="Norte",
            )


class RegistrarEmpresaTests(TestCase):

    def test_registrar_empresa_con_primera_sucursal(self):
        empresa, sucursal = registrar_empresa(
            datos_empresa={
                "nombre": "Pizzería Sancho",
                "nombre_contacto": "Juan Pérez",
                "email_contacto": "juan@ejemplo.com",
                "telefono_contacto": "3511234567",
            },
            datos_sucursal={
                "nombre": "Centro",
                "direccion": "Córdoba Capital",
                "telefono": "3511234567",
                "email": "centro@ejemplo.com",
            },
        )

        self.assertEqual(Empresa.objects.count(), 1)
        self.assertEqual(Sucursal.objects.count(), 1)
        self.assertEqual(sucursal.empresa, empresa)
        self.assertFalse(empresa.activa)
        self.assertFalse(sucursal.activa)

    def test_revertir_empresa_si_falla_creacion_sucursal(self):
        with self.assertRaises(ValidationError):
            registrar_empresa(
                datos_empresa={
                    "nombre": "Empresa de prueba",
                    "nombre_contacto": "Juan Pérez",
                    "email_contacto": "juan@ejemplo.com",
                    "telefono_contacto": "3511234567",
                },
                datos_sucursal={
                    "nombre": "",
                },
            )

        self.assertEqual(Empresa.objects.count(), 0)
        self.assertEqual(Sucursal.objects.count(), 0)

    def test_agregar_sucursal_a_empresa_activa(self):
        empresa = Empresa.objects.create(
            nombre="Empresa de prueba",
            nombre_contacto="Juan Pérez",
            email_contacto="juan@ejemplo.com",
            telefono_contacto="3511234567",
            activa=True,
        )

        sucursal = registrar_sucursal(
            empresa_id=empresa.pk,
            datos_sucursal={
                "nombre": "Norte",
                "direccion": "Zona Norte",
            },
        )

        self.assertEqual(sucursal.empresa, empresa)
        self.assertEqual(empresa.sucursales.count(), 1)
        self.assertFalse(sucursal.activa)

    def test_no_agregar_sucursal_a_empresa_inactiva(self):
        empresa = Empresa.objects.create(
            nombre="Empresa inactiva",
            nombre_contacto="Juan Pérez",
            email_contacto="juan@ejemplo.com",
            telefono_contacto="3511234567",
            activa=False,
        )

        with self.assertRaises(ValidationError):
            registrar_sucursal(
                empresa_id=empresa.pk,
                datos_sucursal={
                    "nombre": "Norte",
                },
            )

        self.assertEqual(empresa.sucursales.count(), 0)


class ActivacionEmpresaTests(TestCase):

    def setUp(self):
        self.empresa = Empresa.objects.create(
            nombre="Empresa de prueba",
            nombre_contacto="Juan Pérez",
            email_contacto="juan@ejemplo.com",
            telefono_contacto="3511234567",
            activa=True,
        )

        self.sucursal = Sucursal.objects.create(
            empresa=self.empresa,
            nombre="Centro",
            activa=True,
        )

        self.actor = get_user_model().objects.create_superuser(
            username="gestia_admin",
            email="admin@gestia.com",
            password="ClaveSegura123!"
        )

    def test_desactivar_empresa_desactiva_sus_sucursales(self):
        desactivar_empresa(
            empresa_id=self.empresa.pk,
            actor=self.actor,
            )

        self.empresa.refresh_from_db()
        self.sucursal.refresh_from_db()

        self.assertFalse(self.empresa.activa)
        self.assertFalse(self.sucursal.activa)

    def test_reactivar_empresa_no_reactiva_sucursales(self):
        desactivar_empresa(
            empresa_id=self.empresa.pk,
            actor=self.actor,
            )
        activar_empresa(
            empresa_id=self.empresa.pk,
            actor=self.actor,
        )

        self.empresa.refresh_from_db()
        self.sucursal.refresh_from_db()

        self.assertTrue(self.empresa.activa)
        self.assertFalse(self.sucursal.activa)


class NoEliminarRegistrosTests(TestCase):

    def setUp(self):
        self.empresa = Empresa.objects.create(
            nombre="Empresa de prueba",
            nombre_contacto="Juan Pérez",
            email_contacto="juan@ejemplo.com",
            telefono_contacto="3511234567",
            activa=True,
        )

        self.sucursal = Sucursal.objects.create(
            empresa=self.empresa,
            nombre="Centro",
        )

    def test_no_eliminar_empresa_individualmente(self):
        with self.assertRaises(ValidationError):
            self.empresa.delete()

        self.assertTrue(
            Empresa.objects.filter(pk=self.empresa.pk).exists()
        )

    def test_no_eliminar_empresa_masivamente(self):
        with self.assertRaises(ValidationError):
            Empresa.objects.filter(pk=self.empresa.pk).delete()

        self.assertTrue(
            Empresa.objects.filter(pk=self.empresa.pk).exists()
        )

    def test_no_eliminar_sucursal_individualmente(self):
        with self.assertRaises(ValidationError):
            self.sucursal.delete()

        self.assertTrue(
            Sucursal.objects.filter(pk=self.sucursal.pk).exists()
        )

    def test_no_eliminar_sucursal_masivamente(self):
        with self.assertRaises(ValidationError):
            Sucursal.objects.filter(
                empresa=self.empresa
            ).delete()

        self.assertTrue(
            Sucursal.objects.filter(pk=self.sucursal.pk).exists()
        )


class PermisosActivacionTests(TestCase):

    def setUp(self):
        Usuario = get_user_model()

        self.usuario_comun = Usuario.objects.create_user(
            username="usuario_comun",
            password="ClaveSegura123!",
            is_staff=False,
            is_superuser=False,
        )

        self.empresa = Empresa.objects.create(
            nombre="Empresa de prueba",
            nombre_contacto="Juan Pérez",
            email_contacto="juan@ejemplo.com",
            telefono_contacto="3511234567",
            activa=True,
        )

        self.sucursal = Sucursal.objects.create(
            empresa=self.empresa,
            nombre="Centro",
            activa=True,
        )

    def test_usuario_comun_no_puede_desactivar_empresa(self):
        with self.assertRaises(PermissionDenied):
            desactivar_empresa(
                empresa_id=self.empresa.pk,
                actor=self.usuario_comun,
            )

        self.empresa.refresh_from_db()
        self.assertTrue(self.empresa.activa)

    def test_usuario_comun_no_puede_activar_empresa(self):
        self.empresa = Empresa.objects.create(
            nombre="Empresa inactiva",
            nombre_contacto="Juan Pérez",
            email_contacto="juan2@ejemplo.com",
            telefono_contacto="3511234567",
            activa=False,
        )

        with self.assertRaises(PermissionDenied):
            activar_empresa(
                empresa_id=self.empresa.pk,
                actor=self.usuario_comun,
            )

        self.empresa.refresh_from_db()
        self.assertFalse(self.empresa.activa)

    def test_usuario_comun_no_puede_desactivar_sucursal(self):
        with self.assertRaises(PermissionDenied):
            desactivar_sucursal(
                sucursal_id=self.sucursal.pk,
                actor=self.usuario_comun,
            )

        self.sucursal.refresh_from_db()
        self.assertTrue(self.sucursal.activa)

    def test_usuario_comun_no_puede_activar_sucursal(self):
        self.sucursal = Sucursal.objects.create(
            empresa=self.empresa,
            nombre="Sucursal inactiva",
            activa=False,
        )

        with self.assertRaises(PermissionDenied):
            activar_sucursal(
                sucursal_id=self.sucursal.pk,
                actor=self.usuario_comun,
            )

        self.sucursal.refresh_from_db()
        self.assertFalse(self.sucursal.activa)



class AuditoriaEstadoTests(TestCase):

    def setUp(self):
        Usuario = get_user_model()

        self.admin_central = Usuario.objects.create_superuser(
            username="admin_central",
            email="admin@gestia.com",
            password="ClaveSegura123!",
        )

        self.empresa = Empresa.objects.create(
            nombre="Empresa auditoria",
            nombre_contacto="Juan Pérez",
            email_contacto="juan@ejemplo.com",
            telefono_contacto="3511234567",
            activa=True,
        )

        self.sucursal_1 = Sucursal.objects.create(
            empresa=self.empresa,
            nombre="Centro",
            activa=True,
        )

        self.sucursal_2 = Sucursal.objects.create(
            empresa=self.empresa,
            nombre="Norte",
            activa=True,
        )

    def test_desactivar_empresa_registra_cambio(self):
        desactivar_empresa(
            empresa_id=self.empresa.pk,
            actor=self.admin_central,
        )

        registro = RegistroCambioEstado.objects.get(
            empresa=self.empresa,
            sucursal__isnull=True,
        )

        self.assertTrue(registro.estado_anterior)
        self.assertFalse(registro.estado_nuevo)
        self.assertEqual(registro.actor, self.admin_central)

    def test_desactivar_empresa_registra_sus_sucursales(self):
        desactivar_empresa(
            empresa_id=self.empresa.pk,
            actor=self.admin_central,
        )

        registros_sucursales = RegistroCambioEstado.objects.filter(
            empresa=self.empresa,
            sucursal__isnull=False,
        )

        self.assertEqual(registros_sucursales.count(), 2)

        sucursales_registradas = set(
            registros_sucursales.values_list(
                "sucursal_id",
                flat=True,
            )
        )

        self.assertEqual(
            sucursales_registradas,
            {self.sucursal_1.pk, self.sucursal_2.pk},
        )

    def test_desactivar_empresa_dos_veces_no_duplica_registros(self):
        desactivar_empresa(
            empresa_id=self.empresa.pk,
            actor=self.admin_central,
        )

        cantidad_inicial = RegistroCambioEstado.objects.count()

        desactivar_empresa(
            empresa_id=self.empresa.pk,
            actor=self.admin_central,
        )

        self.assertEqual(
            RegistroCambioEstado.objects.count(),
            cantidad_inicial,
        )

    def test_no_se_puede_modificar_registro(self):
        desactivar_empresa(
            empresa_id=self.empresa.pk,
            actor=self.admin_central,
        )

        registro = RegistroCambioEstado.objects.first()

        with self.assertRaises(ValidationError):
            registro.estado_nuevo = True
            registro.save()

    def test_no_se_puede_eliminar_registro(self):
        desactivar_empresa(
            empresa_id=self.empresa.pk,
            actor=self.admin_central,
        )

        registro = RegistroCambioEstado.objects.first()

        with self.assertRaises(ValidationError):
            registro.delete()


class ProteccionCambioEstadoTests(TestCase):

    def setUp(self):
        self.empresa = Empresa.objects.create(
            nombre="Empresa protegida",
            nombre_contacto="Juan Pérez",
            email_contacto="juan@ejemplo.com",
            telefono_contacto="3511234567",
            activa=True,
        )

        self.sucursal = Sucursal.objects.create(
            empresa=self.empresa,
            nombre="Sucursal protegida",
            activa=True,
        )

    def test_empresa_no_puede_cambiar_estado_directamente(self):
        self.empresa.activa = False

        with self.assertRaises(ValidationError):
            self.empresa.save()

    def test_sucursal_no_puede_cambiar_estado_directamente(self):
        self.sucursal.activa = False

        with self.assertRaises(ValidationError):
            self.sucursal.save()

    def test_queryset_no_puede_actualizar_estado_empresa(self):
        with self.assertRaises(ValidationError):
            Empresa.objects.filter(
                pk=self.empresa.pk
            ).update(activa=False)

    def test_queryset_no_puede_actualizar_estado_sucursal(self):
        with self.assertRaises(ValidationError):
            Sucursal.objects.filter(
                pk=self.sucursal.pk
            ).update(activa=False)

    def test_empresa_puede_modificar_otro_campo(self):
        self.empresa.nombre = "Nombre actualizado"
        self.empresa.save()

        self.empresa.refresh_from_db()

        self.assertEqual(
            self.empresa.nombre,
            "Nombre actualizado",
        )

    def test_sucursal_puede_modificar_otro_campo(self):
        self.sucursal.nombre = "Sucursal actualizada"
        self.sucursal.save()

        self.sucursal.refresh_from_db()

        self.assertEqual(
            self.sucursal.nombre,
            "Sucursal actualizada",
        )


class DjangoAdminProteccionTests(TestCase):

    def setUp(self):
        Usuario = get_user_model()

        self.admin_central = Usuario.objects.create_superuser(
            username="admin_pruebas",
            email="admin@gestia.com",
            password="ClaveSegura123!",
        )

        self.usuario_staff = Usuario.objects.create_user(
            username="staff_pruebas",
            email="staff@gestia.com",
            password="ClaveSegura123!",
            is_staff=True,
            is_superuser=False,
        )

        self.empresa = Empresa.objects.create(
            nombre="Empresa Admin",
            nombre_contacto="Juan Pérez",
            email_contacto="juan@ejemplo.com",
            telefono_contacto="3511234567",
            activa=False,
        )

        self.sucursal = Sucursal.objects.create(
            empresa=self.empresa,
            nombre="Sucursal Admin",
            activa=False,
        )

        self.client.force_login(self.admin_central)

    def test_activa_es_readonly_en_empresa(self):
        model_admin = admin.site._registry[Empresa]

        readonly = model_admin.get_readonly_fields(
            request=None,
            obj=self.empresa,
        )

        self.assertIn("activa", readonly)

    def test_activa_es_readonly_en_sucursal(self):
        model_admin = admin.site._registry[Sucursal]

        readonly = model_admin.get_readonly_fields(
            request=None,
            obj=self.sucursal,
        )

        self.assertIn("activa", readonly)

    def test_historial_no_permite_agregar(self):
        model_admin = admin.site._registry[RegistroCambioEstado]

        self.assertFalse(
            model_admin.has_add_permission(
                request=None,
            )
        )

    def test_historial_no_permite_modificar(self):
        model_admin = admin.site._registry[RegistroCambioEstado]

        self.assertFalse(
            model_admin.has_change_permission(
                request=None,
            )
        )

    def test_historial_no_permite_eliminar(self):
        model_admin = admin.site._registry[RegistroCambioEstado]

        self.assertFalse(
            model_admin.has_delete_permission(
                request=None,
            )
        )

    def test_superusuario_puede_activar_empresa_desde_admin(self):
        url = reverse(
            "admin:businesses_empresa_changelist"
        )

        response = self.client.post(
            url,
            {
                "action": "activar_seleccionados",
                "_selected_action": [self.empresa.pk],
            },
        )

        self.assertEqual(response.status_code, 302)

        self.empresa.refresh_from_db()

        self.assertTrue(self.empresa.activa)

        self.assertTrue(
            RegistroCambioEstado.objects.filter(
                empresa=self.empresa,
                actor=self.admin_central,
                estado_anterior=False,
                estado_nuevo=True,
            ).exists()
        )


    def test_staff_no_superusuario_no_puede_activar_empresa(self):
        permiso = Permission.objects.get(
            codename="change_empresa",
            content_type__app_label="businesses",
        )
        self.usuario_staff.user_permissions.add(permiso)

        request = RequestFactory().post(
            reverse("admin:businesses_empresa_changelist")
        )
        request.user = self.usuario_staff

        model_admin = admin.site._registry[Empresa]

        # Las acciones no deben estar disponibles.
        acciones = model_admin.get_actions(request)
        self.assertNotIn("activar_seleccionados", acciones)
        self.assertNotIn("desactivar_seleccionados", acciones)

        # La protección interna también debe impedir la ejecución directa.
        with self.assertRaises(PermissionDenied):
            model_admin.activar_seleccionados(
                request,
                Empresa.objects.filter(pk=self.empresa.pk),
            )

        self.empresa.refresh_from_db()
        self.assertFalse(self.empresa.activa)

    def test_staff_no_superusuario_no_puede_activar_sucursal(self):
        permiso = Permission.objects.get(
            codename="change_sucursal",
            content_type__app_label="businesses",
        )
        self.usuario_staff.user_permissions.add(permiso)

        request = RequestFactory().post(
            reverse("admin:businesses_sucursal_changelist")
        )
        request.user = self.usuario_staff

        model_admin = admin.site._registry[Sucursal]

        # Las acciones no deben estar disponibles.
        acciones = model_admin.get_actions(request)
        self.assertNotIn("activar_seleccionados", acciones)
        self.assertNotIn("desactivar_seleccionados", acciones)

        # La protección interna también debe impedir la ejecución directa.
        with self.assertRaises(PermissionDenied):
            model_admin.activar_seleccionados(
                request,
                Sucursal.objects.filter(pk=self.sucursal.pk),
            )

        self.sucursal.refresh_from_db()
        self.assertFalse(self.sucursal.activa)
