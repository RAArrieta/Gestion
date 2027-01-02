from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.businesses.services import registrar_empresa, activar_empresa, activar_sucursal
from .models import (
    Categoria,
    CategoriaSucursal,
    Descuento,
    EsquemaPrecio,
    PrecioPresentacionSucursal,
    PresentacionPrecio,
    Producto,
    ProductoSucursal,
)
from .services import calcular_precio_composicion


class ProductsModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        Usuario = get_user_model()
        cls.central = Usuario.objects.create_superuser(
            username="central-products-test",
            email="central@example.com",
            password="ClaveSegura123!",
        )
        cls.empresa, cls.sucursal, _ = registrar_empresa(
            datos_empresa={
                "nombre": "Empresa Productos",
                "nombre_contacto": "Contacto",
                "email_contacto": "contacto@example.com",
                "telefono_contacto": "3510000000",
            },
            datos_sucursal={"nombre": "Sucursal Centro"},
            datos_dominio="empresa-productos",
        )
        activar_empresa(empresa_id=cls.empresa.pk, actor=cls.central)
        activar_sucursal(sucursal_id=cls.sucursal.pk, actor=cls.central)

    def crear_esquema_empanadas(self):
        esquema = EsquemaPrecio.objects.create(
            empresa=self.empresa,
            nombre="Empanadas",
            modo_calculo=EsquemaPrecio.ModoCalculo.COMPOSICION,
        )
        presentaciones = [
            PresentacionPrecio.objects.create(
                esquema=esquema, nombre="unidad", cantidad_base=Decimal("1"), orden=1
            ),
            PresentacionPrecio.objects.create(
                esquema=esquema, nombre="media", cantidad_base=Decimal("6"), orden=2
            ),
            PresentacionPrecio.objects.create(
                esquema=esquema, nombre="docena", cantidad_base=Decimal("12"), orden=3
            ),
        ]
        precios = [Decimal("2000"), Decimal("11000"), Decimal("20000")]
        for presentacion, precio in zip(presentaciones, precios):
            PrecioPresentacionSucursal.objects.create(
                presentacion=presentacion, sucursal=self.sucursal, precio=precio
            )
        return esquema

    def test_esquema_compartido_por_sabores_y_calculo_surtido(self):
        esquema = self.crear_esquema_empanadas()
        categoria = Categoria.objects.create(
            empresa=self.empresa, nombre="Empanadas", unidad_medida="empanada"
        )
        carne = Producto.objects.create(
            empresa=self.empresa, categoria=categoria,
            esquema_precio=esquema, nombre="Carne",
        )
        pollo = Producto.objects.create(
            empresa=self.empresa, categoria=categoria,
            esquema_precio=esquema, nombre="Pollo",
        )
        self.assertEqual(carne.esquema_precio_id, pollo.esquema_precio_id)

        resultado = calcular_precio_composicion(
            esquema=esquema, sucursal=self.sucursal, cantidad_total=Decimal("15")
        )
        self.assertEqual(resultado["total"], Decimal("26000"))
        self.assertEqual(
            [(item["presentacion"].nombre, item["cantidad"]) for item in resultado["desglose"]],
            [("docena", 1), ("unidad", 3)],
        )

    def test_producto_y_categoria_deben_pertenecer_a_la_misma_empresa(self):
        otra, sucursal_otra, _ = registrar_empresa(
            datos_empresa={
                "nombre": "Otra Empresa",
                "nombre_contacto": "Contacto",
                "email_contacto": "otra@example.com",
                "telefono_contacto": "3510000001",
            },
            datos_sucursal={"nombre": "Sucursal"},
            datos_dominio="otra-empresa-products",
        )
        esquema = EsquemaPrecio.objects.create(empresa=self.empresa, nombre="Unitario")
        categoria = Categoria.objects.create(
            empresa=otra, nombre="Otra", unidad_medida="unidad"
        )
        producto = Producto(
            empresa=self.empresa, categoria=categoria,
            esquema_precio=esquema, nombre="Invalido",
        )
        with self.assertRaises(ValidationError):
            producto.full_clean()

    def test_stock_no_puede_ser_negativo(self):
        esquema = EsquemaPrecio.objects.create(empresa=self.empresa, nombre="Unitario")
        categoria = Categoria.objects.create(
            empresa=self.empresa, nombre="Bebidas", unidad_medida="unidad"
        )
        producto = Producto.objects.create(
            empresa=self.empresa, categoria=categoria,
            esquema_precio=esquema, nombre="Agua",
        )
        config = ProductoSucursal(
            producto=producto, sucursal=self.sucursal, stock=Decimal("-1")
        )
        with self.assertRaises(ValidationError):
            config.full_clean()

    def test_disponibilidad_respeta_stock_y_habilitaciones(self):
        esquema = EsquemaPrecio.objects.create(empresa=self.empresa, nombre="Unitario")
        categoria = Categoria.objects.create(
            empresa=self.empresa, nombre="Bebidas", unidad_medida="unidad"
        )
        producto = Producto.objects.create(
            empresa=self.empresa, categoria=categoria,
            esquema_precio=esquema, nombre="Agua",
        )
        categoria_config = CategoriaSucursal.objects.get(
            categoria=categoria, sucursal=self.sucursal
        )
        categoria_config.controla_cantidad = False
        categoria_config.habilitada_venta = True
        categoria_config.save(update_fields=["controla_cantidad", "habilitada_venta"])
        config = ProductoSucursal.objects.get(
            producto=producto, sucursal=self.sucursal
        )
        config.stock = Decimal("4")
        config.habilitado_venta = True
        config.save(update_fields=["stock", "habilitado_venta"])
        self.assertTrue(config.disponible_para_venta)
        config.habilitado_venta = False
        config.save(update_fields=["habilitado_venta"])
        self.assertFalse(config.disponible_para_venta)

    def test_descuento_es_de_empresa_y_porcentaje_valido(self):
        descuento = Descuento(
            empresa=self.empresa, nombre="Personal", porcentaje=Decimal("10")
        )
        descuento.full_clean()
        descuento.save()
        self.assertTrue(descuento.activo)
