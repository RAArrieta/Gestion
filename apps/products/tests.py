from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.businesses.services import registrar_empresa, registrar_sucursal, activar_empresa, activar_sucursal
from .forms import ProductoForm
from .models import (
    Categoria,
    CategoriaSucursal,
    Descuento,
    EsquemaPrecio,
    GrupoPrecio, GrupoPrecioSucursal,
    PrecioPresentacionSucursal,
    PresentacionPrecio,
    Producto,
    ProductoSucursal,
)
from .services import (
    calcular_precio_composicion,
    calcular_total_con_descuento,
    descontar_existencias_por_venta,
)


class ProductsTestBase(TestCase):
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
            compartir_precios=True,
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
                presentacion=presentacion, grupo=self.sucursal.asignacion_grupo_precios.grupo, precio=precio
            )
        return esquema

class ProductsFormTests(ProductsTestBase):
    def test_formulario_crea_producto_de_la_empresa_seleccionada(self):
        categoria = Categoria.objects.create(
            empresa=self.empresa, nombre="Pizzas", unidad_medida="pizza"
        )
        esquema = EsquemaPrecio.objects.create(
            empresa=self.empresa, nombre="Precio por presentación"
        )
        form = ProductoForm(data={
            "categoria": str(categoria.pk),
            "esquema_precio": str(esquema.pk),
            "nombre": "Muzzarella",
            "descripcion": "",
            "codigo": "",
            "orden": "1",
            "activo": "on",
        }, empresa=self.empresa)

        self.assertTrue(form.is_valid(), form.errors)
        producto = form.save()
        self.assertEqual(producto.empresa_id, self.empresa.pk)
        self.assertEqual(producto.categoria_id, categoria.pk)
        self.assertEqual(producto.esquema_precio_id, esquema.pk)


class ProductsModelTests(ProductsTestBase):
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


    def test_sucursales_del_mismo_grupo_comparten_precios(self):
        esquema = self.crear_esquema_empanadas()
        Usuario = get_user_model()
        propietario = Usuario.objects.create_user(
            username="propietario-grupos-test",
            password="ClaveSegura123!",
            empresa=self.empresa,
            rol=Usuario.Rol.PROPIETARIO,
        )
        sucursal_nueva = registrar_sucursal(
            empresa_id=self.empresa.pk,
            actor=propietario,
            datos_sucursal={"nombre": "Sucursal Barrio", "direccion": "", "telefono": "", "email": ""},
            grupo_precio_id=self.sucursal.asignacion_grupo_precios.grupo_id,
        )
        resultado = calcular_precio_composicion(
            esquema=esquema, sucursal=sucursal_nueva, cantidad_total=Decimal("6")
        )
        self.assertEqual(resultado["total"], Decimal("11000"))
        self.assertEqual(
            sucursal_nueva.asignacion_grupo_precios.grupo_id,
            self.sucursal.asignacion_grupo_precios.grupo_id,
        )

    def test_sucursales_en_grupos_distintos_conservan_precios_independientes(self):
        esquema = self.crear_esquema_empanadas()
        Usuario = get_user_model()
        propietario = Usuario.objects.create_user(
            username="propietario-grupos-separados",
            password="ClaveSegura123!",
            empresa=self.empresa,
            rol=Usuario.Rol.PROPIETARIO,
        )
        sucursal_shopping = registrar_sucursal(
            empresa_id=self.empresa.pk,
            actor=propietario,
            datos_sucursal={"nombre": "Sucursal Shopping", "direccion": "", "telefono": "", "email": ""},
            nuevo_grupo_precio="Shopping",
        )
        grupo_shopping = sucursal_shopping.asignacion_grupo_precios.grupo
        presentacion_unidad = esquema.presentaciones.get(nombre="unidad")
        PrecioPresentacionSucursal.objects.create(
            presentacion=presentacion_unidad,
            grupo=grupo_shopping,
            precio=Decimal("2500"),
        )
        barrio = calcular_precio_composicion(
            esquema=esquema, sucursal=self.sucursal, cantidad_total=Decimal("1")
        )
        shopping = calcular_precio_composicion(
            esquema=esquema, sucursal=sucursal_shopping, cantidad_total=Decimal("1")
        )
        self.assertEqual(barrio["total"], Decimal("2000"))
        self.assertEqual(shopping["total"], Decimal("2500"))


    def test_precios_por_producto_no_se_comparten_por_usar_el_mismo_esquema(self):
        esquema = EsquemaPrecio.objects.create(
            empresa=self.empresa,
            nombre="Composición por producto",
            modo_calculo=EsquemaPrecio.ModoCalculo.COMPOSICION,
        )
        presentacion = PresentacionPrecio.objects.create(
            esquema=esquema, nombre="unidad", cantidad_base=Decimal("1")
        )
        categoria = Categoria.objects.create(
            empresa=self.empresa, nombre="Sabores", unidad_medida="unidad"
        )
        producto_a = Producto.objects.create(
            empresa=self.empresa, categoria=categoria,
            esquema_precio=esquema, nombre="Sabor A",
        )
        producto_b = Producto.objects.create(
            empresa=self.empresa, categoria=categoria,
            esquema_precio=esquema, nombre="Sabor B",
        )
        PrecioPresentacionSucursal.objects.create(
            producto=producto_a, presentacion=presentacion,
            grupo=self.sucursal.asignacion_grupo_precios.grupo, precio=Decimal("1000"),
        )
        PrecioPresentacionSucursal.objects.create(
            producto=producto_b, presentacion=presentacion,
            grupo=self.sucursal.asignacion_grupo_precios.grupo, precio=Decimal("1500"),
        )
        total_a = calcular_precio_composicion(
            esquema=esquema, sucursal=self.sucursal,
            cantidad_total=Decimal("2"), producto=producto_a,
        )
        total_b = calcular_precio_composicion(
            esquema=esquema, sucursal=self.sucursal,
            cantidad_total=Decimal("2"), producto=producto_b,
        )
        self.assertEqual(total_a["total"], Decimal("2000"))
        self.assertEqual(total_b["total"], Decimal("3000"))

    def test_esquema_compartido_usa_un_precio_comun_explicito(self):
        esquema = self.crear_esquema_empanadas()
        resultado = calcular_precio_composicion(
            esquema=esquema, sucursal=self.sucursal,
            cantidad_total=Decimal("6"),
        )
        self.assertEqual(resultado["total"], Decimal("11000"))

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
        config = ProductoSucursal.objects.get(
            producto=producto, sucursal=self.sucursal
        )
        config.stock = Decimal("-1")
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


class ProductsStockServiceTests(ProductsTestBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        Usuario = get_user_model()
        cls.propietario = Usuario.objects.create_user(
            username="propietario-products-test",
            password="ClaveSegura123!",
            empresa=cls.empresa,
            rol=Usuario.Rol.PROPIETARIO,
            sucursal_actual=cls.sucursal,
        )

    def test_venta_descuenta_stock_y_capacidad_de_categoria(self):
        esquema = EsquemaPrecio.objects.create(empresa=self.empresa, nombre="Pizzas")
        categoria = Categoria.objects.create(
            empresa=self.empresa, nombre="Pizzas", unidad_medida="pizza"
        )
        producto = Producto.objects.create(
            empresa=self.empresa, categoria=categoria,
            esquema_precio=esquema, nombre="Muzzarella",
        )
        categoria_sucursal = CategoriaSucursal.objects.get(
            categoria=categoria, sucursal=self.sucursal
        )
        categoria_sucursal.controla_cantidad = True
        categoria_sucursal.cantidad_disponible = Decimal("10")
        categoria_sucursal.save()
        producto_sucursal = ProductoSucursal.objects.get(
            producto=producto, sucursal=self.sucursal
        )
        producto_sucursal.stock = Decimal("5")
        producto_sucursal.save()

        descontar_existencias_por_venta(
            producto_sucursal_id=producto_sucursal.pk,
            cantidad_base=Decimal("0.5"),
            actor=self.propietario,
        )

        producto_sucursal.refresh_from_db()
        categoria_sucursal.refresh_from_db()
        self.assertEqual(producto_sucursal.stock, Decimal("4.500"))
        self.assertEqual(categoria_sucursal.cantidad_disponible, Decimal("9.500"))

    def test_categoria_sin_capacidad_impide_venta_y_no_cambia_stock(self):
        esquema = EsquemaPrecio.objects.create(empresa=self.empresa, nombre="Pizzas")
        categoria = Categoria.objects.create(
            empresa=self.empresa, nombre="Pizzas", unidad_medida="pizza"
        )
        producto = Producto.objects.create(
            empresa=self.empresa, categoria=categoria,
            esquema_precio=esquema, nombre="Muzzarella",
        )
        categoria_sucursal = CategoriaSucursal.objects.get(
            categoria=categoria, sucursal=self.sucursal
        )
        categoria_sucursal.controla_cantidad = True
        categoria_sucursal.cantidad_disponible = Decimal("0")
        categoria_sucursal.save()
        producto_sucursal = ProductoSucursal.objects.get(
            producto=producto, sucursal=self.sucursal
        )
        producto_sucursal.stock = Decimal("3")
        producto_sucursal.save()

        with self.assertRaises(ValidationError):
            descontar_existencias_por_venta(
                producto_sucursal_id=producto_sucursal.pk,
                cantidad_base=Decimal("1"),
                actor=self.propietario,
            )
        producto_sucursal.refresh_from_db()
        self.assertEqual(producto_sucursal.stock, Decimal("3.000"))


class ProductsDiscountCalculationTests(ProductsTestBase):
    def test_descuento_se_aplica_solo_a_productos_y_no_al_envio(self):
        descuento = Descuento.objects.create(
            empresa=self.empresa, nombre="Diez por ciento", porcentaje=Decimal("10")
        )
        resultado = calcular_total_con_descuento(
            empresa_id=self.empresa.pk,
            subtotal_productos=Decimal("30000"),
            costo_envio=Decimal("2000"),
            descuento=descuento,
        )
        self.assertEqual(resultado["monto_descuento"], Decimal("3000.00"))
        self.assertEqual(resultado["costo_envio"], Decimal("2000"))
        self.assertEqual(resultado["total"], Decimal("29000.00"))
