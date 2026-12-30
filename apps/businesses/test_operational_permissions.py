from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase

from apps.accounts.models import Usuario
from .assignment_services import (
    asignar_usuario_sucursal,
    configurar_permisos_productos_sucursal,
)
from .models import (
    PermisoProductosSucursal,
    RegistroCambioPermisoProductosSucursal,
)
from .operational_permissions import tiene_permiso_producto
from .services import activar_empresa, activar_sucursal, registrar_empresa


class PermisosProductosSucursalTests(TestCase):
    def setUp(self):
        self.central = Usuario.objects.create_superuser(
            username="central_permisos_productos",
            password="ClaveCentral123!",
        )
        self.empresa, self.sucursal, _ = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa permisos productos",
                "nombre_contacto": "Contacto",
                "email_contacto": "permisos-productos@example.test",
                "telefono_contacto": "3510000000",
            },
            datos_sucursal={"nombre": "Principal"},
            datos_dominio="permisos-productos",
        )
        activar_empresa(empresa_id=self.empresa.pk, actor=self.central)
        activar_sucursal(sucursal_id=self.sucursal.pk, actor=self.central)
        self.propietario = Usuario.objects.create_user(
            username="propietario_permisos",
            password="ClavePropietario123!",
            empresa=self.empresa,
            rol=Usuario.Rol.PROPIETARIO,
        )
        self.administrador = Usuario.objects.create_user(
            username="admin_permisos",
            password="ClaveAdmin123!",
            empresa=self.empresa,
            rol=Usuario.Rol.ADMINISTRADOR,
        )
        self.empleado = Usuario.objects.create_user(
            username="empleado_permisos",
            password="ClaveEmpleado123!",
            empresa=self.empresa,
            rol=Usuario.Rol.EMPLEADO,
        )
        self.asignacion = asignar_usuario_sucursal(
            usuario_id=self.empleado.pk,
            sucursal_id=self.sucursal.pk,
            actor=self.propietario,
        )
        self.permisos = {
            "puede_consultar": True,
            "puede_crear": True,
            "puede_modificar": False,
            "puede_activar": False,
            "puede_desactivar": False,
        }

    def test_sin_configuracion_el_empleado_no_tiene_permisos(self):
        for accion in ("consultar", "crear", "modificar", "activar", "desactivar"):
            self.assertFalse(
                tiene_permiso_producto(
                    usuario=self.empleado,
                    sucursal=self.sucursal,
                    accion=accion,
                )
            )

    def test_propietario_configura_permisos_y_quedan_auditados(self):
        configurar_permisos_productos_sucursal(
            usuario_id=self.empleado.pk,
            sucursal_id=self.sucursal.pk,
            actor=self.propietario,
            permisos=self.permisos,
        )
        self.assertTrue(tiene_permiso_producto(usuario=self.empleado, sucursal=self.sucursal, accion="consultar"))
        self.assertTrue(tiene_permiso_producto(usuario=self.empleado, sucursal=self.sucursal, accion="crear"))
        self.assertFalse(tiene_permiso_producto(usuario=self.empleado, sucursal=self.sucursal, accion="modificar"))
        self.assertEqual(
            RegistroCambioPermisoProductosSucursal.objects.filter(asignacion=self.asignacion).count(),
            1,
        )

    def test_cambios_de_permisos_conservan_valores_anteriores_y_nuevos(self):
        configurar_permisos_productos_sucursal(
            usuario_id=self.empleado.pk,
            sucursal_id=self.sucursal.pk,
            actor=self.propietario,
            permisos=self.permisos,
        )
        nuevos = {**self.permisos, "puede_modificar": True}
        configurar_permisos_productos_sucursal(
            usuario_id=self.empleado.pk,
            sucursal_id=self.sucursal.pk,
            actor=self.propietario,
            permisos=nuevos,
        )
        registros = RegistroCambioPermisoProductosSucursal.objects.filter(
            asignacion=self.asignacion,
        ).order_by("fecha_hora", "pk")
        self.assertEqual(registros.count(), 2)
        self.assertIsNone(registros[0].permisos_anteriores)
        self.assertEqual(registros[1].permisos_anteriores, self.permisos)
        self.assertEqual(registros[1].permisos_nuevos, nuevos)

    def test_administrador_necesita_permiso_delegado_para_configurar(self):
        with self.assertRaises(PermissionDenied):
            configurar_permisos_productos_sucursal(
                usuario_id=self.empleado.pk,
                sucursal_id=self.sucursal.pk,
                actor=self.administrador,
                permisos=self.permisos,
            )

    def test_administrador_delegado_puede_configurar_permisos(self):
        from apps.accounts.services import cambiar_permiso_asignar_sucursales
        cambiar_permiso_asignar_sucursales(
            administrador_id=self.administrador.pk,
            actor=self.propietario,
            permitir=True,
        )
        configurar_permisos_productos_sucursal(
            usuario_id=self.empleado.pk,
            sucursal_id=self.sucursal.pk,
            actor=self.administrador,
            permisos=self.permisos,
        )
        self.assertTrue(tiene_permiso_producto(usuario=self.empleado, sucursal=self.sucursal, accion="consultar"))

    def test_propietario_tiene_acceso_completo_sin_asignacion(self):
        for accion in ("consultar", "crear", "modificar", "activar", "desactivar"):
            self.assertTrue(
                tiene_permiso_producto(
                    usuario=self.propietario,
                    sucursal=self.sucursal,
                    accion=accion,
                )
            )

    def test_permiso_no_se_puede_modificar_directamente(self):
        with self.assertRaises(ValidationError):
            PermisoProductosSucursal.objects.create(
                asignacion=self.asignacion,
                **self.permisos,
            )
