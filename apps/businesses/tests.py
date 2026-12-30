from django.core.exceptions import ValidationError, PermissionDenied
from django.test import SimpleTestCase, TestCase, RequestFactory
from django.contrib.auth import get_user_model

from apps.accounts.models import autorizar_cambios_cuenta
from apps.accounts.services import (
    desactivar_usuario,
    cambiar_permiso_asignar_sucursales,
    cambiar_permiso_cambiar_dominio,
    desbloquear_selector_sucursales,
)

from .models import (
    validar_cuit,
    Empresa,
    Sucursal,
    DominioEmpresa,
    AsignacionSucursal,
    RegistroCambioAsignacionSucursal,
)

from apps.businesses.models import (
    RegistroCambioEstado,
    RegistroCambioDominio,
)

from django.contrib import admin
from django.urls import reverse

from .assignment_services import (
    asignar_usuario_sucursal,
    desasignar_usuario_sucursal,
)
from apps.accounts.managers import autorizar_cambios_bloqueo

from .services import (
    registrar_empresa as _registrar_empresa,
    registrar_sucursal,
    desactivar_empresa,
    activar_empresa,
    desactivar_sucursal,
    activar_sucursal,
    cambiar_dominio_empresa,
)

from django.contrib.auth.models import Permission
from .guards import (
    permitir_cambio_estado,
    permitir_registro_cambio_dominio,
)
from unittest.mock import patch


def registrar_empresa(*, datos_empresa, datos_sucursal, datos_dominio):
    """
    Ayuda de fixtures: convierte los antiguos flags de estado en
    llamadas explícitas a los servicios centrales de activación.
    """
    datos_empresa = dict(datos_empresa)
    datos_sucursal = dict(datos_sucursal)
    activar_empresa_fixture = datos_empresa.pop("activa", False)
    activar_sucursal_fixture = datos_sucursal.pop("activa", False)

    empresa, sucursal, dominio = _registrar_empresa(
        datos_empresa=datos_empresa,
        datos_sucursal=datos_sucursal,
        datos_dominio=datos_dominio,
    )

    if activar_empresa_fixture or activar_sucursal_fixture:
        nombre_admin = f"__fixture_central_{empresa.pk}__"
        actor = get_user_model().objects.create_superuser(
            username=nombre_admin,
            password="FixtureCentral123!Seguro",
        )
        activar_empresa(empresa_id=empresa.pk, actor=actor)

        if activar_sucursal_fixture:
            activar_sucursal(sucursal_id=sucursal.pk, actor=actor)

        # Los servicios modifican instancias propias; sincronizamos los fixtures.
        empresa.refresh_from_db()
        sucursal.refresh_from_db()

    return empresa, sucursal, dominio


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
        empresa, sucursal, dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa de prueba",
                "cuit": "20-28652048-1",
                "nombre_contacto": "Juan Pérez",
                "email_contacto": "juan@ejemplo.com",
                "telefono_contacto": "3511234567",
            },
            datos_sucursal={
                "nombre": "Centro",
            },
            datos_dominio="empresa-prueba",
        )

        self.assertEqual(empresa.cuit, "20286520481")
        self.assertTrue(
            Empresa.objects.filter(pk=empresa.pk).exists()
        )

    def test_no_crear_empresa_con_cuit_invalido(self):
        with self.assertRaises(ValidationError):
            registrar_empresa(
                datos_empresa={
                    "nombre": "Empresa inválida",
                    "cuit": "20286520482",
                    "nombre_contacto": "Juan Pérez",
                    "email_contacto": "juan@ejemplo.com",
                    "telefono_contacto": "3511234567",
                },
                datos_sucursal={
                    "nombre": "Centro",
                },
                datos_dominio="empresa-invalida",
            )

        self.assertEqual(Empresa.objects.count(), 0)

    def test_empresa_no_permite_bulk_update_de_activa(self):
        empresa, sucursal, dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa prueba",
                "nombre_contacto": "Juan Pérez",
                "email_contacto": "juan@ejemplo.com",
                "telefono_contacto": "3511234567",
            },
            datos_sucursal={
                "nombre": "Centro",
            },
            datos_dominio="empresa-prueba",
        )

        empresa.activa = True

        with self.assertRaises(ValidationError):
            Empresa.objects.bulk_update([empresa], ["activa"])


class SucursalTests(TestCase):

    def setUp(self):
        self.empresa, self.sucursal_inicial, self.dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa de prueba",
                "nombre_contacto": "Juan Pérez",
                "email_contacto": "juan@ejemplo.com",
                "telefono_contacto": "3511234567",
                "activa": True,
            },
            datos_sucursal={
                "nombre": "Centro",
            },
            datos_dominio="empresa-prueba",
        )

        self.actor = get_user_model().objects.create_user(
            username="propietario_prueba",
            password="clave_prueba",
            empresa=self.empresa,
            rol=get_user_model().Rol.PROPIETARIO,
        )

    def test_no_permitir_nombres_repetidos_en_una_empresa(self):
        with self.assertRaises(ValidationError):
            registrar_sucursal(
                empresa_id=self.empresa.pk,
                datos_sucursal={
                    "nombre": "Centro",
                },
                actor=self.actor,
            )

    def test_dos_empresas_pueden_tener_sucursales_con_mismo_nombre(self):
        otra_empresa, otra_sucursal, otro_dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Otra empresa",
                "nombre_contacto": "María López",
                "email_contacto": "maria@ejemplo.com",
                "telefono_contacto": "3519876543",
                "activa": True,
            },
            datos_sucursal={
                "nombre": "Centro",
            },
            datos_dominio="otra-empresa",
        )

        self.assertEqual(
            self.sucursal_inicial.nombre,
            otra_sucursal.nombre,
        )
        self.assertNotEqual(
            self.sucursal_inicial.empresa,
            otra_sucursal.empresa,
        )

    def test_crear_primera_sucursal_en_empresa_inactiva(self):
        empresa_inactiva, sucursal, dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa nueva",
                "nombre_contacto": "Pedro Gómez",
                "email_contacto": "pedro@ejemplo.com",
                "telefono_contacto": "3511111111",
                "activa": False,
            },
            datos_sucursal={
                "nombre": "Local principal",
            },
            datos_dominio="empresa-nueva",
        )

        self.assertFalse(empresa_inactiva.activa)
        self.assertEqual(sucursal.empresa, empresa_inactiva)
        self.assertFalse(sucursal.activa)
        self.assertEqual(empresa_inactiva.sucursales.count(), 1)

    def test_no_crear_sucursal_adicional_en_empresa_inactiva(self):
        empresa_inactiva, sucursal, dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa inactiva",
                "nombre_contacto": "Pedro Gómez",
                "email_contacto": "pedro@ejemplo.com",
                "telefono_contacto": "3511111111",
                "activa": False,
            },
            datos_sucursal={
                "nombre": "Centro",
            },
            datos_dominio="empresa-inactiva",
        )

        propietario = get_user_model().objects.create_user(
            username="propietario_inactivo",
            password="clave_prueba",
            empresa=empresa_inactiva,
            rol=get_user_model().Rol.PROPIETARIO,
        )

        with self.assertRaises(ValidationError):
            registrar_sucursal(
                empresa_id=empresa_inactiva.pk,
                datos_sucursal={
                    "nombre": "Norte",
                },
                actor=propietario,
            )

        self.assertEqual(empresa_inactiva.sucursales.count(), 1)

    def test_sucursal_no_permite_bulk_update_de_activa(self):
        self.sucursal_inicial.activa = True

        with self.assertRaises(ValidationError):
            Sucursal.objects.bulk_update(
                [self.sucursal_inicial],
                ["activa"],
            )

    def test_no_permitir_cambiar_empresa_de_sucursal(self):
        otra_empresa, otra_sucursal, otro_dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Otra empresa",
                "nombre_contacto": "María López",
                "email_contacto": "maria@ejemplo.com",
                "telefono_contacto": "3519876543",
                "activa": True,
            },
            datos_sucursal={
                "nombre": "Centro",
            },
            datos_dominio="otra-empresa",
        )

        self.sucursal_inicial.empresa = otra_empresa

        with self.assertRaises(ValidationError):
            self.sucursal_inicial.save()

        self.sucursal_inicial.refresh_from_db()

        self.assertEqual(
            self.sucursal_inicial.empresa,
            self.empresa,
        )



class RegistrarEmpresaTests(TestCase):

    def crear_usuario(self, *, empresa, rol, username):
        Usuario = get_user_model()

        return Usuario.objects.create_user(
            username=username,
            password="test1234",
            empresa=empresa,
            rol=rol,
        )

    def test_registrar_empresa_con_primera_sucursal(self):
        empresa, sucursal, dominio = registrar_empresa(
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
            datos_dominio="pizzeria-sancho",
        )

        self.assertEqual(Empresa.objects.count(), 1)
        self.assertEqual(Sucursal.objects.count(), 1)
        self.assertEqual(sucursal.empresa, empresa)
        self.assertFalse(empresa.activa)
        self.assertFalse(sucursal.activa)

        self.assertEqual(DominioEmpresa.objects.count(), 1)
        self.assertEqual(dominio.empresa, empresa)
        self.assertEqual(dominio.subdominio, "pizzeria-sancho")
        self.assertTrue(dominio.vigente)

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
                datos_dominio="empresa-prueba",
            )

        self.assertEqual(Empresa.objects.count(), 0)
        self.assertEqual(Sucursal.objects.count(), 0)
        self.assertEqual(DominioEmpresa.objects.count(), 0)

    def test_revertir_empresa_si_falla_creacion_dominio(self):
        with self.assertRaises(ValidationError):
            registrar_empresa(
                datos_empresa={
                    "nombre": "Empresa de prueba",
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
                datos_dominio="-invalido",
            )

        self.assertEqual(Empresa.objects.count(), 0)
        self.assertEqual(Sucursal.objects.count(), 0)
        self.assertEqual(DominioEmpresa.objects.count(), 0)

    def test_agregar_sucursal_a_empresa_activa(self):
        empresa, sucursal_inicial, dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa de prueba",
                "nombre_contacto": "Juan Pérez",
                "email_contacto": "juan@ejemplo.com",
                "telefono_contacto": "3511234567",
                "activa": True,
            },
            datos_sucursal={
                "nombre": "Centro",
            },
            datos_dominio="empresa-prueba",
        )

        actor = self.crear_usuario(
            empresa=empresa,
            rol=get_user_model().Rol.PROPIETARIO,
            username="propietario",
        )

        sucursal = registrar_sucursal(
            empresa_id=empresa.pk,
            datos_sucursal={
                "nombre": "Norte",
                "direccion": "Zona Norte",
            },
            actor=actor,
        )

        self.assertEqual(sucursal.empresa, empresa)
        self.assertEqual(empresa.sucursales.count(), 2)
        self.assertFalse(sucursal.activa)

    def test_no_agregar_sucursal_a_empresa_inactiva(self):
        empresa, sucursal_inicial, dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa inactiva",
                "nombre_contacto": "Juan Pérez",
                "email_contacto": "juan@ejemplo.com",
                "telefono_contacto": "3511234567",
                "activa": False,
            },
            datos_sucursal={
                "nombre": "Centro",
            },
            datos_dominio="empresa-inactiva",
        )

        actor = self.crear_usuario(
            empresa=empresa,
            rol=get_user_model().Rol.PROPIETARIO,
            username="propietario_inactivo",
        )

        with self.assertRaises(ValidationError):
            registrar_sucursal(
                empresa_id=empresa.pk,
                datos_sucursal={
                    "nombre": "Norte",
                },
                actor=actor,
            )

        self.assertEqual(empresa.sucursales.count(), 1)

    def test_empleado_no_puede_agregar_sucursal(self):
        empresa, sucursal_inicial, dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa de prueba",
                "nombre_contacto": "Juan Pérez",
                "email_contacto": "juan@ejemplo.com",
                "telefono_contacto": "3511234567",
                "activa": True,
            },
            datos_sucursal={
                "nombre": "Centro",
            },
            datos_dominio="empresa-empleado",
        )

        actor = self.crear_usuario(
            empresa=empresa,
            rol=get_user_model().Rol.EMPLEADO,
            username="empleado",
        )

        with self.assertRaises(PermissionDenied):
            registrar_sucursal(
                empresa_id=empresa.pk,
                datos_sucursal={
                    "nombre": "Norte",
                },
                actor=actor,
            )

        self.assertEqual(empresa.sucursales.count(), 1)

    def test_usuario_de_otra_empresa_no_puede_agregar_sucursal(self):
        empresa, sucursal_inicial, dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa destino",
                "nombre_contacto": "Juan Pérez",
                "email_contacto": "juan@ejemplo.com",
                "telefono_contacto": "3511234567",
                "activa": True,
            },
            datos_sucursal={
                "nombre": "Centro",
            },
            datos_dominio="empresa-destino",
        )

        otra_empresa, otra_sucursal, otro_dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Otra empresa",
                "nombre_contacto": "Pedro López",
                "email_contacto": "pedro@ejemplo.com",
                "telefono_contacto": "3517654321",
                "activa": True,
            },
            datos_sucursal={
                "nombre": "Centro",
            },
            datos_dominio="otra-empresa",
        )

        actor = self.crear_usuario(
            empresa=otra_empresa,
            rol=get_user_model().Rol.PROPIETARIO,
            username="propietario_otra_empresa",
        )

        with self.assertRaises(PermissionDenied):
            registrar_sucursal(
                empresa_id=empresa.pk,
                datos_sucursal={
                    "nombre": "Norte",
                },
                actor=actor,
            )

        self.assertEqual(empresa.sucursales.count(), 1)



class ActivacionEmpresaTests(TestCase):

    def setUp(self):
        self.empresa, self.sucursal, self.dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa de prueba",
                "nombre_contacto": "Juan Pérez",
                "email_contacto": "juan@ejemplo.com",
                "telefono_contacto": "3511234567",
                "activa": True,
            },
            datos_sucursal={
                "nombre": "Centro",
                "activa": True,
            },
            datos_dominio="activacion-empresa",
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

class ActivacionSucursalTests(TestCase):

    def setUp(self):
        self.actor = get_user_model().objects.create_superuser(
            username="admin_central",
            email="admin@gestia.com",
            password="test1234",
        )

        self.empresa, self.sucursal, self.dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa de prueba",
                "nombre_contacto": "Juan Pérez",
                "email_contacto": "juan@ejemplo.com",
                "telefono_contacto": "3511234567",
                "activa": True,
            },
            datos_sucursal={
                "nombre": "Sucursal Centro",
            },
            datos_dominio="activacion-sucursal",
        )

    def test_activar_sucursal_de_empresa_activa(self):
        sucursal = activar_sucursal(
            sucursal_id=self.sucursal.id,
            actor=self.actor,
        )

        self.sucursal.refresh_from_db()

        self.assertTrue(sucursal.activa)
        self.assertTrue(self.sucursal.activa)

        auditoria = RegistroCambioEstado.objects.get(
            empresa=self.empresa,
            sucursal=self.sucursal,
        )

        self.assertFalse(auditoria.estado_anterior)
        self.assertTrue(auditoria.estado_nuevo)
        self.assertEqual(auditoria.actor, self.actor)

    def test_no_activar_sucursal_de_empresa_inactiva(self):
        with permitir_cambio_estado():
            self.empresa.activa = False
            self.empresa.save(update_fields=["activa"])

        cantidad_auditorias = RegistroCambioEstado.objects.count()

        with self.assertRaises(ValidationError):
            activar_sucursal(
                sucursal_id=self.sucursal.id,
                actor=self.actor,
            )

        self.sucursal.refresh_from_db()

        self.assertFalse(self.sucursal.activa)
        self.assertEqual(
            RegistroCambioEstado.objects.count(),
            cantidad_auditorias,
        )

class NoEliminarRegistrosTests(TestCase):

    def setUp(self):
        self.empresa, self.sucursal, self.dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa de prueba",
                "nombre_contacto": "Juan Pérez",
                "email_contacto": "juan@ejemplo.com",
                "telefono_contacto": "3511234567",
                "activa": True,
            },
            datos_sucursal={
                "nombre": "Centro",
            },
            datos_dominio="empresa-prueba",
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

        self.empresa, self.sucursal, self.dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa de prueba",
                "nombre_contacto": "Juan Pérez",
                "email_contacto": "juan@ejemplo.com",
                "telefono_contacto": "3511234567",
                "activa": True,
            },
            datos_sucursal={
                "nombre": "Centro",
                "activa": True,
            },
            datos_dominio="permisos-activacion",
        )

        self.usuario_comun = Usuario.objects.create_user(
            username="usuario_comun",
            password="ClaveSegura123!",
            is_staff=False,
            is_superuser=False,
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
        self.empresa, _, _ = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa inactiva",
                "nombre_contacto": "Juan Pérez",
                "email_contacto": "juan2@ejemplo.com",
                "telefono_contacto": "3511234567",
                "activa": False,
            },
            datos_sucursal={"nombre": "Centro"},
            datos_dominio="empresa-inactiva-permisos",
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
        self.sucursal = registrar_sucursal(
            empresa_id=self.empresa.pk,
            datos_sucursal={
                "nombre": "Sucursal inactiva",
            },
            actor=get_user_model().objects.create_user(
                username="propietario_permisos",
                password="ClaveSegura123!",
                empresa=self.empresa,
                rol=get_user_model().Rol.PROPIETARIO,
            ),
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

        self.empresa, self.sucursal_1, self.dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa auditoria",
                "nombre_contacto": "Juan Pérez",
                "email_contacto": "juan@ejemplo.com",
                "telefono_contacto": "3511234567",
                "activa": True,
            },
            datos_sucursal={
                "nombre": "Centro",
                "activa": True,
            },
            datos_dominio="empresa-auditoria",
        )

        propietario = Usuario.objects.create_user(
            username="propietario_auditoria",
            password="ClaveSegura123!",
            empresa=self.empresa,
            rol=Usuario.Rol.PROPIETARIO,
        )

        self.sucursal_2 = registrar_sucursal(
            empresa_id=self.empresa.pk,
            datos_sucursal={
                "nombre": "Norte",
            },
            actor=propietario,
        )

        activar_sucursal(
            sucursal_id=self.sucursal_2.pk,
            actor=self.admin_central,
        )

    def test_desactivar_empresa_registra_cambio(self):
        desactivar_empresa(
            empresa_id=self.empresa.pk,
            actor=self.admin_central,
        )

        registro = RegistroCambioEstado.objects.get(
            empresa=self.empresa,
            sucursal__isnull=True,
            estado_nuevo=False,
        )

        self.assertTrue(registro.estado_anterior)
        self.assertFalse(registro.estado_nuevo)
        self.assertEqual(registro.actor, self.admin_central)

    def test_desactivar_empresa_registra_sus_sucursales(self):
        ids_anteriores = set(
            RegistroCambioEstado.objects.values_list("pk", flat=True)
        )

        desactivar_empresa(
            empresa_id=self.empresa.pk,
            actor=self.admin_central,
        )

        registros_sucursales = RegistroCambioEstado.objects.filter(
            empresa=self.empresa,
            sucursal__isnull=False,
        ).exclude(pk__in=ids_anteriores)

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
        self.empresa, self.sucursal, self.dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa protegida",
                "nombre_contacto": "Juan Pérez",
                "email_contacto": "juan@ejemplo.com",
                "telefono_contacto": "3511234567",
                "activa": True,
            },
            datos_sucursal={
                "nombre": "Sucursal protegida",
                "activa": True,
            },
            datos_dominio="empresa-protegida",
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

        self.empresa, self.sucursal, self.dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa Admin",
                "nombre_contacto": "Juan Pérez",
                "email_contacto": "juan@ejemplo.com",
                "telefono_contacto": "3511234567",
                "activa": False,
            },
            datos_sucursal={
                "nombre": "Sucursal Admin",
                "activa": False,
            },
            datos_dominio="empresa-admin",
        )

        respuesta = self.client.post(
            reverse("admin_login_central"),
            {
                "username": "admin_pruebas",
                "password": "ClaveSegura123!",
            },
            HTTP_HOST="localhost",
        )

        self.assertEqual(respuesta.status_code, 302)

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
            HTTP_HOST="localhost",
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

    def test_staff_no_superusuario_no_puede_ver_dominio_ni_auditoria(self):
        request = RequestFactory().get("/admin/")
        request.user = self.usuario_staff

        for modelo in (DominioEmpresa, RegistroCambioEstado, RegistroCambioDominio):
            model_admin = admin.site._registry[modelo]
            self.assertFalse(model_admin.has_module_permission(request))
            self.assertFalse(model_admin.has_view_permission(request))


class DominioEmpresaTests(TestCase):

    def setUp(self):
        self.empresa, self.sucursal, self.dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa de prueba",
                "nombre_contacto": "Juan Pérez",
                "email_contacto": "juan@ejemplo.com",
                "telefono_contacto": "3511234567",
                "activa": True,
            },
            datos_sucursal={"nombre": "Centro"},
            datos_dominio="sancho",
        )

    def test_crear_dominio_valido(self):
        self.assertEqual(self.dominio.subdominio, "sancho")
        self.assertTrue(self.dominio.vigente)

    def test_normalizar_subdominio_a_minusculas(self):
        _, _, dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa normalizacion",
                "nombre_contacto": "Juan Pérez",
                "email_contacto": "normalizacion@ejemplo.com",
                "telefono_contacto": "3511234567",
            },
            datos_sucursal={"nombre": "Centro"},
            datos_dominio="MiEmpresa",
        )

        self.assertEqual(dominio.subdominio, "miempresa")

    def test_rechazar_subdominios_invalidos(self):
        subdominios_invalidos = [
            "",
            "-sancho",
            "sancho-",
            "sancho.local",
            "sancho_123",
            "a" * 64,
        ]

        for subdominio in subdominios_invalidos:
            with self.subTest(subdominio=subdominio):
                with self.assertRaises(ValidationError):
                    registrar_empresa(
                        datos_empresa={
                            "nombre": "Empresa inválida",
                            "nombre_contacto": "Juan Pérez",
                            "email_contacto": "invalida@ejemplo.com",
                            "telefono_contacto": "3511234567",
                        },
                        datos_sucursal={"nombre": "Centro"},
                        datos_dominio=subdominio,
                    )

    def test_no_permitir_subdominio_duplicado(self):
        with self.assertRaises(ValidationError):
            registrar_empresa(
                datos_empresa={
                    "nombre": "Otra empresa",
                    "nombre_contacto": "Pedro López",
                    "email_contacto": "pedro@ejemplo.com",
                    "telefono_contacto": "3519876543",
                },
                datos_sucursal={"nombre": "Centro"},
                datos_dominio="sancho",
            )

    def test_no_permitir_cambiar_subdominio_registrado(self):
        dominio = self.dominio
        dominio.subdominio = "quijote"

        with self.assertRaises(ValidationError):
            dominio.save()

    def test_no_permitir_cambiar_empresa_del_dominio(self):
        otra_empresa, _, _ = registrar_empresa(
            datos_empresa={
                "nombre": "Otra empresa",
                "nombre_contacto": "Pedro López",
                "email_contacto": "pedro@ejemplo.com",
                "telefono_contacto": "3519876543",
            },
            datos_sucursal={"nombre": "Centro"},
            datos_dominio="otra-empresa",
        )

        self.dominio.empresa = otra_empresa

        with self.assertRaises(ValidationError):
            self.dominio.save()

    def test_no_permitir_cambiar_vigencia_sin_autorizacion(self):
        self.dominio.vigente = False

        with self.assertRaises(ValidationError):
            self.dominio.save()

    def test_permitir_cambiar_vigencia_con_autorizacion(self):
        with permitir_cambio_estado():
            self.dominio.vigente = False
            self.dominio.save(update_fields=["vigente"])

        self.dominio.refresh_from_db()
        self.assertFalse(self.dominio.vigente)

    def test_no_permitir_eliminar_dominio(self):
        with self.assertRaises(ValidationError):
            self.dominio.delete()

        with self.assertRaises(ValidationError):
            DominioEmpresa.objects.filter(
                pk=self.dominio.pk
            ).delete()

    def test_no_permitir_update_del_queryset(self):
        with self.assertRaises(ValidationError):
            DominioEmpresa.objects.filter(
                pk=self.dominio.pk
            ).update(vigente=False)

    def test_no_permitir_bulk_update(self):
        self.dominio.vigente = False

        with self.assertRaises(ValidationError):
            DominioEmpresa.objects.bulk_update(
                [self.dominio],
                ["vigente"],
            )

    def test_no_permitir_bulk_create_de_dominios(self):
        dominios = [
            DominioEmpresa(
                empresa=self.empresa,
                subdominio="prueba1",
            ),
            DominioEmpresa(
                empresa=self.empresa,
                subdominio="prueba2",
            ),
        ]

        with self.assertRaises(ValidationError):
            DominioEmpresa.objects.bulk_create(dominios)

        self.assertEqual(
            DominioEmpresa.objects.filter(
                empresa=self.empresa
            ).count(),
            1,
        )

class RegistroCambioDominioTests(TestCase):

    def setUp(self):
        self.empresa, self.sucursal, self.dominio_anterior = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa de prueba",
                "nombre_contacto": "Juan Pérez",
                "email_contacto": "juan@ejemplo.com",
                "telefono_contacto": "3511234567",
                "activa": True,
            },
            datos_sucursal={"nombre": "Centro"},
            datos_dominio="sancho",
        )

        self.actor = get_user_model().objects.create_user(
            username="juan",
            password="ClaveSegura123",
            empresa=self.empresa,
            rol=get_user_model().Rol.PROPIETARIO,
        )

        self.dominio_nuevo = cambiar_dominio_empresa(
            empresa_id=self.empresa.pk,
            actor=self.actor,
            nuevo_subdominio="quijote",
        )

    def datos_registro(self):
        return {
            "empresa": self.empresa,
            "dominio_anterior": self.dominio_anterior,
            "dominio_nuevo": self.dominio_nuevo,
            "subdominio_anterior": "sancho",
            "subdominio_nuevo": "quijote",
            "actor": self.actor,
        }

    def test_no_permitir_crear_registro_sin_autorizacion(self):
        with self.assertRaises(ValidationError):
            RegistroCambioDominio.objects.create(
                **self.datos_registro()
            )

    def test_permitir_crear_registro_con_autorizacion(self):
        with permitir_registro_cambio_dominio():
            registro = RegistroCambioDominio.objects.create(
                **self.datos_registro()
            )

        self.assertEqual(registro.empresa, self.empresa)
        self.assertEqual(registro.dominio_anterior, self.dominio_anterior)
        self.assertEqual(registro.dominio_nuevo, self.dominio_nuevo)
        self.assertEqual(registro.actor, self.actor)

    def test_rechazar_empleado_como_responsable(self):
        empleado = get_user_model().objects.create_user(
            username="empleado",
            password="ClaveSegura123",
            empresa=self.empresa,
            rol=get_user_model().Rol.EMPLEADO,
        )

        datos = self.datos_registro()
        datos["actor"] = empleado

        with permitir_registro_cambio_dominio():
            with self.assertRaises(ValidationError):
                RegistroCambioDominio.objects.create(**datos)

    def test_rechazar_responsable_de_otra_empresa(self):
        otra_empresa, _, _ = registrar_empresa(
            datos_empresa={
                "nombre": "Otra empresa",
                "nombre_contacto": "Pedro López",
                "email_contacto": "pedro@ejemplo.com",
                "telefono_contacto": "3519876543",
                "activa": True,
            },
            datos_sucursal={"nombre": "Centro"},
            datos_dominio="otra-empresa",
        )

        otro_propietario = get_user_model().objects.create_user(
            username="otro_propietario",
            password="ClaveSegura123",
            empresa=otra_empresa,
            rol=get_user_model().Rol.PROPIETARIO,
        )

        datos = self.datos_registro()
        datos["actor"] = otro_propietario

        with permitir_registro_cambio_dominio():
            with self.assertRaises(ValidationError):
                RegistroCambioDominio.objects.create(**datos)

    def test_auditoria_historica_sigue_valida_si_cambian_vigencias(self):
        # Registramos el primer cambio: sancho -> quijote.
        with permitir_registro_cambio_dominio():
            registro = RegistroCambioDominio.objects.create(
                **self.datos_registro()
            )

        # Realizamos un segundo cambio: quijote -> cordoba.
        cambiar_dominio_empresa(
            empresa_id=self.empresa.pk,
            actor=self.actor,
            nuevo_subdominio="cordoba",
        )

        # La auditoría del primer cambio debe seguir siendo válida.
        registro.full_clean()

        self.assertEqual(registro.subdominio_anterior, "sancho")
        self.assertEqual(registro.subdominio_nuevo, "quijote")


    def test_rechazar_dos_dominios_iguales(self):
        datos = self.datos_registro()
        datos["dominio_nuevo"] = self.dominio_anterior
        datos["subdominio_nuevo"] = "sancho"

        with permitir_registro_cambio_dominio():
            with self.assertRaises(ValidationError):
                RegistroCambioDominio.objects.create(**datos)

    def test_rechazar_subdominios_que_no_coinciden(self):
        datos = self.datos_registro()
        datos["subdominio_nuevo"] = "otro"

        with permitir_registro_cambio_dominio():
            with self.assertRaises(ValidationError):
                RegistroCambioDominio.objects.create(**datos)

    def test_no_permitir_modificar_registro(self):
        with permitir_registro_cambio_dominio():
            registro = RegistroCambioDominio.objects.create(
                **self.datos_registro()
            )

        registro.subdominio_nuevo = "otro"

        with permitir_registro_cambio_dominio():
            with self.assertRaises(ValidationError):
                registro.save()

    def test_no_permitir_eliminar_registro(self):
        with permitir_registro_cambio_dominio():
            registro = RegistroCambioDominio.objects.create(
                **self.datos_registro()
            )

        with self.assertRaises(ValidationError):
            registro.delete()

    def test_no_permitir_eliminar_registros_por_queryset(self):
        with permitir_registro_cambio_dominio():
            registro = RegistroCambioDominio.objects.create(
                **self.datos_registro()
            )

        with self.assertRaises(ValidationError):
            RegistroCambioDominio.objects.filter(
                pk=registro.pk
            ).delete()

    def test_no_permitir_update_del_queryset(self):
        with permitir_registro_cambio_dominio():
            registro = RegistroCambioDominio.objects.create(
                **self.datos_registro()
            )

        with self.assertRaises(ValidationError):
            RegistroCambioDominio.objects.filter(
                pk=registro.pk
            ).update(subdominio_nuevo="otro")

class CambiarDominioEmpresaTests(TestCase):

    def setUp(self):
        self.empresa, self.sucursal, self.dominio_anterior = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa de prueba",
                "nombre_contacto": "Juan Pérez",
                "email_contacto": "juan@ejemplo.com",
                "telefono_contacto": "3511234567",
                "activa": True,
            },
            datos_sucursal={"nombre": "Centro"},
            datos_dominio="sancho",
        )

        self.actor = get_user_model().objects.create_user(
            username="juan",
            password="ClaveSegura123",
            empresa=self.empresa,
            rol=get_user_model().Rol.PROPIETARIO,
        )

    def test_cambiar_dominio_correctamente(self):
        dominio_nuevo = cambiar_dominio_empresa(
            empresa_id=self.empresa.pk,
            actor=self.actor,
            nuevo_subdominio="quijote",
        )

        self.dominio_anterior.refresh_from_db()

        self.assertFalse(self.dominio_anterior.vigente)
        self.assertTrue(dominio_nuevo.vigente)
        self.assertEqual(dominio_nuevo.subdominio, "quijote")

        self.assertEqual(
            DominioEmpresa.objects.filter(
                empresa=self.empresa,
                vigente=True,
            ).count(),
            1,
        )

        registro = RegistroCambioDominio.objects.get(
            empresa=self.empresa,
        )

        self.assertEqual(registro.dominio_anterior, self.dominio_anterior)
        self.assertEqual(registro.dominio_nuevo, dominio_nuevo)
        self.assertEqual(registro.actor, self.actor)
        self.assertEqual(registro.subdominio_anterior, "sancho")
        self.assertEqual(registro.subdominio_nuevo, "quijote")

    def test_rechazar_usuario_empleado(self):
        empleado = get_user_model().objects.create_user(
            username="empleado",
            password="ClaveSegura123",
            empresa=self.empresa,
            rol="empleado",
        )

        with self.assertRaises(PermissionDenied):
            cambiar_dominio_empresa(
                empresa_id=self.empresa.pk,
                actor=empleado,
                nuevo_subdominio="quijote",
            )

    def test_rechazar_usuario_de_otra_empresa(self):
        otra_empresa, _, _ = registrar_empresa(
            datos_empresa={
                "nombre": "Otra empresa",
                "nombre_contacto": "Pedro López",
                "email_contacto": "pedro@ejemplo.com",
                "telefono_contacto": "3519876543",
                "activa": True,
            },
            datos_sucursal={"nombre": "Centro"},
            datos_dominio="otra-empresa",
        )

        otro_usuario = get_user_model().objects.create_user(
            username="pedro",
            password="ClaveSegura123",
            empresa=otra_empresa,
            rol="propietario",
        )

        with self.assertRaises(PermissionDenied):
            cambiar_dominio_empresa(
                empresa_id=self.empresa.pk,
                actor=otro_usuario,
                nuevo_subdominio="quijote",
            )

    def test_rechazar_usuario_inactivo(self):
        segundo_propietario = get_user_model().objects.create_user(
            username="segundo_propietario",
            password="ClaveSegura123",
            empresa=self.empresa,
            rol=get_user_model().Rol.PROPIETARIO,
        )
        desactivar_usuario(
            usuario_id=self.actor.pk,
            actor=segundo_propietario,
        )

        with self.assertRaises(PermissionDenied):
            cambiar_dominio_empresa(
                empresa_id=self.empresa.pk,
                actor=self.actor,
                nuevo_subdominio="quijote",
            )

    def test_rechazar_empresa_inactiva(self):
        with permitir_cambio_estado():
            self.empresa.activa = False
            self.empresa.save(update_fields=["activa"])

        with self.assertRaises(ValidationError):
            cambiar_dominio_empresa(
                empresa_id=self.empresa.pk,
                actor=self.actor,
                nuevo_subdominio="quijote",
            )

    def test_rechazar_subdominio_vacio(self):
        with self.assertRaises(ValidationError):
            cambiar_dominio_empresa(
                empresa_id=self.empresa.pk,
                actor=self.actor,
                nuevo_subdominio="   ",
            )

    def test_rechazar_subdominio_igual_al_actual(self):
        with self.assertRaises(ValidationError):
            cambiar_dominio_empresa(
                empresa_id=self.empresa.pk,
                actor=self.actor,
                nuevo_subdominio="sancho",
            )

    def test_rechazar_subdominio_ya_registrado(self):
        otra_empresa, _, _ = registrar_empresa(
            datos_empresa={
                "nombre": "Otra empresa",
                "nombre_contacto": "Pedro López",
                "email_contacto": "pedro@ejemplo.com",
                "telefono_contacto": "3519876543",
                "activa": True,
            },
            datos_sucursal={"nombre": "Centro"},
            datos_dominio="otra-empresa",
        )
        actor_otra_empresa = get_user_model().objects.create_user(
            username="pedro",
            password="ClaveSegura123",
            empresa=otra_empresa,
            rol=get_user_model().Rol.PROPIETARIO,
        )

        cambiar_dominio_empresa(
            empresa_id=otra_empresa.pk,
            actor=actor_otra_empresa,
            nuevo_subdominio="quijote",
        )

        with self.assertRaises(ValidationError):
            cambiar_dominio_empresa(
                empresa_id=self.empresa.pk,
                actor=self.actor,
                nuevo_subdominio="quijote",
            )

    def test_rechazar_subdominio_con_formato_invalido(self):
        with self.assertRaises(ValidationError):
            cambiar_dominio_empresa(
                empresa_id=self.empresa.pk,
                actor=self.actor,
                nuevo_subdominio="-invalido-",
            )

    @patch(
        "apps.businesses.services.RegistroCambioDominio.objects.create"
    )

    def test_revertir_cambio_si_falla_auditoria(self, mock_crear):
        mock_crear.side_effect = ValidationError(
            "Error simulado al crear auditoría."
        )

        with self.assertRaises(ValidationError):
            cambiar_dominio_empresa(
                empresa_id=self.empresa.pk,
                actor=self.actor,
                nuevo_subdominio="quijote",
            )

        self.dominio_anterior.refresh_from_db()

        self.assertTrue(self.dominio_anterior.vigente)

        self.assertFalse(
            DominioEmpresa.objects.filter(
                empresa=self.empresa,
                subdominio="quijote",
            ).exists()
        )

        self.assertEqual(
            RegistroCambioDominio.objects.filter(
                empresa=self.empresa,
            ).count(),
            0,
        )

    def test_empresa_puede_recuperar_su_subdominio_historico(self):
        dominio_intermedio = cambiar_dominio_empresa(
            empresa_id=self.empresa.pk,
            actor=self.actor,
            nuevo_subdominio="quijote",
        )

        dominio_recuperado = cambiar_dominio_empresa(
            empresa_id=self.empresa.pk,
            actor=self.actor,
            nuevo_subdominio="sancho",
        )

        self.dominio_anterior.refresh_from_db()
        dominio_intermedio.refresh_from_db()

        self.assertEqual(dominio_recuperado.pk, self.dominio_anterior.pk)
        self.assertEqual(dominio_recuperado.subdominio, "sancho")
        self.assertTrue(dominio_recuperado.vigente)
        self.assertFalse(dominio_intermedio.vigente)
        self.assertEqual(
            DominioEmpresa.objects.filter(empresa=self.empresa).count(),
            2,
        )
        self.assertEqual(
            DominioEmpresa.objects.filter(
                empresa=self.empresa,
                vigente=True,
            ).count(),
            1,
        )

        historial = list(
            RegistroCambioDominio.objects.filter(
                empresa=self.empresa,
            ).order_by("fecha_hora")
        )
        self.assertEqual(len(historial), 2)
        self.assertEqual(historial[1].dominio_anterior, dominio_intermedio)
        self.assertEqual(historial[1].dominio_nuevo, self.dominio_anterior)
        self.assertEqual(historial[1].subdominio_anterior, "quijote")
        self.assertEqual(historial[1].subdominio_nuevo, "sancho")

    def test_rechazar_subdominio_historico_reservado(self):
        otra_empresa, _, dominio_anterior = registrar_empresa(
            datos_empresa={
                "nombre": "Otra empresa",
                "nombre_contacto": "Pedro López",
                "email_contacto": "pedro@ejemplo.com",
                "telefono_contacto": "3519876543",
                "activa": True,
            },
            datos_sucursal={"nombre": "Centro"},
            datos_dominio="quijote",
        )

        actor_otra_empresa = get_user_model().objects.create_user(
            username="pedro",
            password="ClaveSegura123",
            empresa=otra_empresa,
            rol=get_user_model().Rol.PROPIETARIO,
        )

        cambiar_dominio_empresa(
            empresa_id=otra_empresa.pk,
            actor=actor_otra_empresa,
            nuevo_subdominio="otra-empresa",
        )

        with self.assertRaises(ValidationError):
            cambiar_dominio_empresa(
                empresa_id=self.empresa.pk,
                actor=self.actor,
                nuevo_subdominio="quijote",
            )

    def test_rechazar_empresa_sin_dominio_vigente(self):
        with permitir_cambio_estado():
            self.dominio_anterior.vigente = False
            self.dominio_anterior.save(update_fields=["vigente"])

        with self.assertRaises(ValidationError):
            cambiar_dominio_empresa(
                empresa_id=self.empresa.pk,
                actor=self.actor,
                nuevo_subdominio="quijote",
            )

        self.assertFalse(
            DominioEmpresa.objects.filter(
                empresa=self.empresa,
                vigente=True,
            ).exists()
        )

    @patch(
        "apps.businesses.services.DominioEmpresa.objects.create"
    )

    def test_revertir_cambio_si_falla_creacion_dominio_nuevo(
        self,
        mock_crear,
    ):
        mock_crear.side_effect = ValidationError(
            "Error simulado al crear el nuevo dominio."
        )

        with self.assertRaises(ValidationError):
            cambiar_dominio_empresa(
                empresa_id=self.empresa.pk,
                actor=self.actor,
                nuevo_subdominio="quijote",
            )

        self.dominio_anterior.refresh_from_db()

        self.assertTrue(self.dominio_anterior.vigente)

        self.assertFalse(
            DominioEmpresa.objects.filter(
                empresa=self.empresa,
                subdominio="quijote",
            ).exists()
        )

        self.assertEqual(
            RegistroCambioDominio.objects.filter(
                empresa=self.empresa,
            ).count(),
            0,
        )

    def test_rechazar_subdominio_que_no_sea_texto(self):
        for valor in (None, 123):
            with self.subTest(valor=valor):
                with self.assertRaises(ValidationError):
                    cambiar_dominio_empresa(
                        empresa_id=self.empresa.pk,
                        actor=self.actor,
                        nuevo_subdominio=valor,
                    )

class DominioEmpresaAdminTests(TestCase):

    def setUp(self):
        self.site = admin.site

        self.empresa, self.sucursal, self.dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa de prueba",
                "nombre_contacto": "Juan Pérez",
                "email_contacto": "juan@ejemplo.com",
                "telefono_contacto": "3511234567",
                "activa": True,
            },
            datos_sucursal={"nombre": "Centro"},
            datos_dominio="sancho",
        )

        self.actor = get_user_model().objects.create_superuser(
            username="admin_test",
            email="admin@ejemplo.com",
            password="ClaveSegura123",
        )

        self.factory = RequestFactory()
        self.request = self.factory.get("/admin/")
        self.request.user = self.actor

        self.model_admin = self.site._registry[DominioEmpresa]

    def test_no_permitir_agregar_dominio(self):
        self.assertFalse(
            self.model_admin.has_add_permission(self.request)
        )

    def test_no_permitir_modificar_dominio(self):
        self.assertFalse(
            self.model_admin.has_change_permission(
                self.request,
                self.dominio,
            )
        )

    def test_no_permitir_eliminar_dominio(self):
        self.assertFalse(
            self.model_admin.has_delete_permission(
                self.request,
                self.dominio,
            )
        )

class RegistroCambioDominioAdminTests(TestCase):

    def setUp(self):
        self.site = admin.site

        self.empresa, self.sucursal, self.dominio_anterior = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa de prueba",
                "nombre_contacto": "Juan Pérez",
                "email_contacto": "juan@ejemplo.com",
                "telefono_contacto": "3511234567",
                "activa": True,
            },
            datos_sucursal={"nombre": "Centro"},
            datos_dominio="sancho",
        )

        self.propietario = get_user_model().objects.create_user(
            username="propietario_test",
            password="ClaveSegura123",
            empresa=self.empresa,
            rol=get_user_model().Rol.PROPIETARIO,
        )

        self.actor = get_user_model().objects.create_user(
            username="admin_test",
            email="admin@ejemplo.com",
            password="ClaveSegura123",
            empresa=self.empresa,
            rol=get_user_model().Rol.ADMINISTRADOR,
        )

        cambiar_permiso_cambiar_dominio(
            administrador_id=self.actor.pk,
            actor=self.propietario,
            permitir=True,
        )

        self.dominio_nuevo = cambiar_dominio_empresa(
            empresa_id=self.empresa.pk,
            actor=self.actor,
            nuevo_subdominio="quijote",
        )

        self.registro = RegistroCambioDominio.objects.get(
            empresa=self.empresa,
            dominio_anterior=self.dominio_anterior,
            dominio_nuevo=self.dominio_nuevo,
        )

        self.factory = RequestFactory()
        self.request = self.factory.get("/admin/")
        self.request.user = self.actor

        self.model_admin = self.site._registry[
            RegistroCambioDominio
        ]

    def test_no_permitir_agregar_registro(self):
        self.assertFalse(
            self.model_admin.has_add_permission(self.request)
        )

    def test_no_permitir_modificar_registro(self):
        self.assertFalse(
            self.model_admin.has_change_permission(
                self.request,
                self.registro,
            )
        )

    def test_no_permitir_eliminar_registro(self):
        self.assertFalse(
            self.model_admin.has_delete_permission(
                self.request,
                self.registro,
            )
        )

class PermisosAdministradorCentralTests(TestCase):

    def setUp(self):
        self.empresa, self.sucursal, self.dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa de prueba",
                "nombre_contacto": "Juan Pérez",
                "email_contacto": "juan@ejemplo.com",
                "telefono_contacto": "3511234567",
                "activa": False,
            },
            datos_sucursal={"nombre": "Centro"},
            datos_dominio="sancho",
        )

        self.admin = get_user_model().objects.create_superuser(
            username="admin_inactivo",
            email="admin@ejemplo.com",
            password="ClaveSegura123",
        )

        with autorizar_cambios_cuenta():
            self.admin.is_active = False
            self.admin.save(update_fields=["is_active"])

    def test_superusuario_inactivo_no_puede_activar_empresa(self):
        with self.assertRaises(PermissionDenied):
            activar_empresa(
                empresa_id=self.empresa.pk,
                actor=self.admin,
            )

        self.empresa.refresh_from_db()
        self.assertFalse(self.empresa.activa)


class RegistroCambioEstadoTests(TestCase):

    def setUp(self):
        self.empresa, self.sucursal, self.dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa de prueba",
                "nombre_contacto": "Juan Pérez",
                "email_contacto": "juan@ejemplo.com",
                "telefono_contacto": "3511234567",
                "activa": False,
            },
            datos_sucursal={"nombre": "Centro"},
            datos_dominio="sancho",
        )

        self.admin = get_user_model().objects.create_superuser(
            username="admin_auditoria",
            email="admin@ejemplo.com",
            password="ClaveSegura123",
        )

    def test_no_permitir_crear_auditoria_directamente(self):
        with self.assertRaises(ValidationError):
            RegistroCambioEstado.objects.create(
                empresa=self.empresa,
                actor=self.admin,
                estado_anterior=False,
                estado_nuevo=True,
            )

        self.assertEqual(
            RegistroCambioEstado.objects.count(),
            0,
        )

    def test_servicio_autorizado_puede_crear_auditoria(self):
        activar_empresa(
            empresa_id=self.empresa.pk,
            actor=self.admin,
        )

        registro = RegistroCambioEstado.objects.get(
            empresa=self.empresa,
        )

        self.assertFalse(registro.estado_anterior)
        self.assertTrue(registro.estado_nuevo)
        self.assertEqual(registro.actor, self.admin)

class ValidacionesDeRegistroSeguroTests(TestCase):

    def datos_empresa(self):
        return {
            "nombre": "Empresa segura",
            "nombre_contacto": "Contacto",
            "email_contacto": "contacto@ejemplo.test",
            "telefono_contacto": "3510000000",
        }

    def datos_sucursal(self):
        return {"nombre": "Principal"}

    def test_registro_no_acepta_estado_activo_en_empresa(self):
        with self.assertRaises(ValidationError):
            _registrar_empresa(
                datos_empresa={**self.datos_empresa(), "activa": True},
                datos_sucursal=self.datos_sucursal(),
                datos_dominio="empresa-segura",
            )
        self.assertEqual(Empresa.objects.count(), 0)

    def test_registro_no_acepta_estado_activo_en_sucursal(self):
        with self.assertRaises(ValidationError):
            _registrar_empresa(
                datos_empresa=self.datos_empresa(),
                datos_sucursal={**self.datos_sucursal(), "activa": True},
                datos_dominio="empresa-segura",
            )
        self.assertEqual(Empresa.objects.count(), 0)

    def test_registro_inicial_crea_empresa_y_sucursal_inactivas(self):
        empresa, sucursal, _ = _registrar_empresa(
            datos_empresa=self.datos_empresa(),
            datos_sucursal=self.datos_sucursal(),
            datos_dominio="empresa-segura",
        )
        self.assertFalse(empresa.activa)
        self.assertFalse(sucursal.activa)

    def test_registrar_sucursal_rechaza_campos_no_permitidos(self):
        empresa, _, _ = _registrar_empresa(
            datos_empresa=self.datos_empresa(),
            datos_sucursal=self.datos_sucursal(),
            datos_dominio="empresa-segura",
        )
        actor = get_user_model().objects.create_user(
            username="propietario_seguro",
            password="ClaveSegura123!",
            empresa=empresa,
            rol=get_user_model().Rol.PROPIETARIO,
        )
        with self.assertRaises(ValidationError):
            registrar_sucursal(
                empresa_id=empresa.pk,
                actor=actor,
                datos_sucursal={"nombre": "Anexo", "activa": True},
            )

    def test_queryset_no_permite_actualizar_campos_generales(self):
        empresa, _, _ = _registrar_empresa(
            datos_empresa=self.datos_empresa(),
            datos_sucursal=self.datos_sucursal(),
            datos_dominio="empresa-segura",
        )
        with self.assertRaises(ValidationError):
            Empresa.objects.filter(pk=empresa.pk).update(nombre="Alterada")


class AsignacionSucursalSeguridadTests(TestCase):

    def setUp(self):
        self.empresa, self.sucursal, self.dominio = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa asignaciones",
                "nombre_contacto": "Contacto",
                "email_contacto": "contacto@asignaciones.test",
                "telefono_contacto": "3510000000",
                "activa": True,
            },
            datos_sucursal={"nombre": "Casa central", "activa": True},
            datos_dominio="asignaciones-prueba",
        )
        User = get_user_model()
        self.propietario = User.objects.create_user(
            username="propietario_asignaciones",
            password="ClavePrueba123!",
            empresa=self.empresa,
            rol=User.Rol.PROPIETARIO,
        )
        self.administrador = User.objects.create_user(
            username="admin_asignaciones",
            password="ClavePrueba123!",
            empresa=self.empresa,
            rol=User.Rol.ADMINISTRADOR,
        )
        self.empleado = User.objects.create_user(
            username="empleado_asignaciones",
            password="ClavePrueba123!",
            empresa=self.empresa,
            rol=User.Rol.EMPLEADO,
        )

    def test_propietario_puede_asignar_y_quitar_sucursal(self):
        asignacion = asignar_usuario_sucursal(
            usuario_id=self.empleado.pk,
            sucursal_id=self.sucursal.pk,
            actor=self.propietario,
        )
        self.assertTrue(asignacion.activa)
        self.assertEqual(
            RegistroCambioAsignacionSucursal.objects.filter(
                asignacion=asignacion
            ).count(),
            1,
        )

        desasignar_usuario_sucursal(
            usuario_id=self.empleado.pk,
            sucursal_id=self.sucursal.pk,
            actor=self.propietario,
        )
        asignacion.refresh_from_db()
        self.assertFalse(asignacion.activa)

    def test_reactivar_asignacion_conserva_historial(self):
        asignacion = asignar_usuario_sucursal(
            usuario_id=self.empleado.pk,
            sucursal_id=self.sucursal.pk,
            actor=self.propietario,
        )
        desasignar_usuario_sucursal(
            usuario_id=self.empleado.pk,
            sucursal_id=self.sucursal.pk,
            actor=self.propietario,
        )
        reactivada = asignar_usuario_sucursal(
            usuario_id=self.empleado.pk,
            sucursal_id=self.sucursal.pk,
            actor=self.propietario,
        )
        self.assertEqual(asignacion.pk, reactivada.pk)
        self.assertTrue(reactivada.activa)
        self.assertEqual(
            RegistroCambioAsignacionSucursal.objects.filter(
                asignacion=asignacion
            ).count(),
            3,
        )

    def test_administrador_sin_permiso_no_puede_asignar(self):
        with self.assertRaises(PermissionDenied):
            asignar_usuario_sucursal(
                usuario_id=self.empleado.pk,
                sucursal_id=self.sucursal.pk,
                actor=self.administrador,
            )

    def test_administrador_con_permiso_puede_asignar(self):
        cambiar_permiso_asignar_sucursales(
            administrador_id=self.administrador.pk,
            actor=self.propietario,
            permitir=True,
        )
        asignacion = asignar_usuario_sucursal(
            usuario_id=self.empleado.pk,
            sucursal_id=self.sucursal.pk,
            actor=self.administrador,
        )
        self.assertTrue(asignacion.activa)

    def test_no_se_permite_autoasignacion(self):
        with self.assertRaises(PermissionDenied):
            asignar_usuario_sucursal(
                usuario_id=self.propietario.pk,
                sucursal_id=self.sucursal.pk,
                actor=self.propietario,
            )

    def test_no_se_puede_asignar_sucursal_inactiva(self):
        nueva = registrar_sucursal(
            empresa_id=self.empresa.pk,
            datos_sucursal={"nombre": "Sucursal inactiva"},
            actor=self.propietario,
        )
        with self.assertRaises(ValidationError):
            asignar_usuario_sucursal(
                usuario_id=self.empleado.pk,
                sucursal_id=nueva.pk,
                actor=self.propietario,
            )

    def test_propietario_puede_desbloquear_selector(self):
        with autorizar_cambios_bloqueo():
            self.empleado.selector_bloqueado = True
            self.empleado.intentos_cambio_sucursal = 0
            self.empleado.save(update_fields=[
                "selector_bloqueado", "intentos_cambio_sucursal",
            ])
        desbloquear_selector_sucursales(
            usuario_id=self.empleado.pk,
            actor=self.propietario,
        )
        self.empleado.refresh_from_db()
        self.assertFalse(self.empleado.selector_bloqueado)
        self.assertEqual(self.empleado.intentos_cambio_sucursal, 0)

    def test_administrador_con_permiso_puede_desbloquear_selector(self):
        cambiar_permiso_asignar_sucursales(
            administrador_id=self.administrador.pk,
            actor=self.propietario,
            permitir=True,
        )
        with autorizar_cambios_bloqueo():
            self.empleado.selector_bloqueado = True
            self.empleado.save(update_fields=["selector_bloqueado"])
        desbloquear_selector_sucursales(
            usuario_id=self.empleado.pk,
            actor=self.administrador,
        )
        self.empleado.refresh_from_db()
        self.assertFalse(self.empleado.selector_bloqueado)

    def test_administrador_sin_permiso_no_puede_desbloquear_selector(self):
        with autorizar_cambios_bloqueo():
            self.empleado.selector_bloqueado = True
            self.empleado.save(update_fields=["selector_bloqueado"])
        with self.assertRaises(PermissionDenied):
            desbloquear_selector_sucursales(
                usuario_id=self.empleado.pk,
                actor=self.administrador,
            )
