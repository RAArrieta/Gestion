from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.db import transaction
from decimal import Decimal, InvalidOperation
from django.views.decorators.http import require_POST

from apps.businesses.models import Sucursal

from .forms import (
    AjusteStockForm, CategoriaForm, CategoriaSucursalForm, DescuentoForm,
    EsquemaPrecioForm, PrecioPresentacionSucursalForm, PresentacionPrecioForm,
    ProductoForm, ProductoSucursalAdminForm,
)
from .models import (
    Categoria, CategoriaSucursal, Descuento, EsquemaPrecio,
    GrupoPrecio, GrupoPrecioSucursal, PrecioPresentacionSucursal,
    PresentacionPrecio, Producto, ProductoSucursal,
)
from .services import ajustar_stock_producto, obtener_sucursal_operativa, verificar_administracion_productos


def _contexto_administracion(actor):
    usuario, sucursal = obtener_sucursal_operativa(actor=actor)
    verificar_administracion_productos(actor=usuario, empresa_id=usuario.empresa_id)
    return usuario, sucursal


def _precios_para_producto(producto, sucursal):
    esquema = producto.esquema_precio
    presentaciones = esquema.presentaciones.filter(activa=True).order_by("orden", "cantidad_base")
    precios = PrecioPresentacionSucursal.objects.filter(
        grupo=sucursal.asignacion_grupo_precios.grupo,
        presentacion__in=presentaciones,
        producto__isnull=True if esquema.compartir_precios else False,
    )
    if not esquema.compartir_precios:
        precios = precios.filter(producto=producto)
    precios_por_presentacion = {precio.presentacion_id: precio for precio in precios}
    return [
        (presentacion, precios_por_presentacion.get(presentacion.pk))
        for presentacion in presentaciones
    ]


@login_required(login_url="core:login")
def inicio(request):
    usuario, sucursal = obtener_sucursal_operativa(actor=request.user)
    if usuario.rol in ("propietario", "administrador"):
        return administracion(request)
    categorias = CategoriaSucursal.objects.filter(
        sucursal=sucursal, categoria__empresa_id=usuario.empresa_id, categoria__activa=True,
    ).select_related("categoria").order_by("categoria__orden", "categoria__nombre")
    productos = ProductoSucursal.objects.filter(
        sucursal=sucursal, producto__empresa_id=usuario.empresa_id, producto__activo=True,
    ).select_related("producto", "producto__categoria", "producto__esquema_precio").order_by(
        "producto__categoria__orden", "producto__orden", "producto__nombre"
    )
    for configuracion in productos:
        configuracion.precios_presentaciones = _precios_para_producto(
            configuracion.producto, sucursal
        )
    return render(request, "products/inicio.html", {
        "sucursal": sucursal,
        "categorias": categorias,
        "productos": productos,
        "puede_administrar": usuario.rol in ("propietario", "administrador"),
    })


@login_required(login_url="core:login")
@require_POST
def ajustar_stock(request, producto_sucursal_id):
    form = AjusteStockForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Ingresá una cantidad de stock válida.")
        return redirect("products:inicio")
    try:
        ajustar_stock_producto(
            producto_sucursal_id=producto_sucursal_id,
            actor=request.user,
            nuevo_stock=form.cleaned_data["stock"],
        )
    except (PermissionDenied, ValidationError) as error:
        mensaje = error.messages[0] if isinstance(error, ValidationError) else str(error)
        messages.error(request, mensaje)
    else:
        messages.success(request, "Stock actualizado.")
    return redirect("products:inicio")


@login_required(login_url="core:login")
def administracion(request):
    usuario, sucursal = _contexto_administracion(request.user)
    categorias = list(
        CategoriaSucursal.objects.filter(
            sucursal=sucursal, categoria__empresa_id=usuario.empresa_id,
        ).select_related("categoria").order_by("categoria__orden", "categoria__nombre")
    )
    esquemas_compartidos_mostrados = set()
    for categoria_config in categorias:
        productos = list(
            ProductoSucursal.objects.filter(
                sucursal=sucursal,
                producto__categoria_id=categoria_config.categoria_id,
                producto__empresa_id=usuario.empresa_id,
            ).select_related("producto", "producto__esquema_precio").order_by(
                "producto__orden", "producto__nombre"
            )
        )
        for producto_config in productos:
            esquema = producto_config.producto.esquema_precio
            if esquema.compartir_precios and esquema.pk in esquemas_compartidos_mostrados:
                producto_config.precios_compartidos_en_otro_producto = True
                continue
            if esquema.compartir_precios:
                esquemas_compartidos_mostrados.add(esquema.pk)
            producto_config.precios_presentaciones = _precios_para_producto(
                producto_config.producto, sucursal
            )
        categoria_config.productos_sucursal = productos
        categoria_config.cantidad_productos = len(productos)
    total_productos = sum(categoria.cantidad_productos for categoria in categorias)
    return render(request, "products/administracion.html", {
        "sucursal": sucursal,
        "categorias": categorias,
        "total_categorias": len(categorias),
        "total_productos": total_productos,
    })


@login_required(login_url="core:login")
def administrar_precios(request):
    usuario, sucursal = _contexto_administracion(request.user)
    categorias = list(
        Categoria.objects.filter(empresa_id=usuario.empresa_id).order_by("orden", "nombre")
    )
    for categoria in categorias:
        productos = list(
            Producto.objects.filter(
                empresa_id=usuario.empresa_id, categoria=categoria, activo=True,
            ).select_related("esquema_precio").order_by("orden", "nombre")
        )
        vistos_compartidos = set()
        for producto in productos:
            esquema = producto.esquema_precio
            if esquema.compartir_precios and esquema.pk in vistos_compartidos:
                producto.omitir_precios_repetidos = True
                continue
            if esquema.compartir_precios:
                vistos_compartidos.add(esquema.pk)
            producto.precios_presentaciones = _precios_para_producto(producto, sucursal)
        categoria.productos_precios = productos
    return render(request, "products/precios.html", {
        "sucursal": sucursal,
        "categorias": categorias,
    })


@login_required(login_url="core:login")
@require_POST
@transaction.atomic
def actualizar_categoria_sucursal(request, configuracion_id):
    usuario, sucursal = obtener_sucursal_operativa(actor=request.user)
    configuracion = get_object_or_404(
        CategoriaSucursal.objects.select_for_update(), pk=configuracion_id, sucursal=sucursal,
        categoria__empresa_id=usuario.empresa_id,
    )
    if not configuracion.controla_cantidad:
        messages.error(request, "Esta categoría no tiene control de cantidad.")
        return redirect("products:administracion" if usuario.rol in ("propietario", "administrador") else "products:inicio")
    try:
        cantidad = Decimal(request.POST.get("cantidad_disponible", ""))
        if not cantidad.is_finite() or cantidad < 0:
            raise ValueError
    except (InvalidOperation, ValueError, TypeError):
        messages.error(request, "Ingresá una cantidad válida para la categoría.")
        return redirect("products:administracion" if usuario.rol in ("propietario", "administrador") else "products:inicio")
    configuracion.cantidad_disponible = cantidad
    configuracion.full_clean()
    configuracion.save(update_fields=["cantidad_disponible"])
    messages.success(request, "Cantidad de la categoría actualizada para esta sucursal.")
    return redirect("products:administracion" if usuario.rol in ("propietario", "administrador") else "products:inicio")


@login_required(login_url="core:login")
@require_POST
@transaction.atomic
def actualizar_disponibilidad_categoria(request, configuracion_id):
    usuario, sucursal = obtener_sucursal_operativa(actor=request.user)
    configuracion = get_object_or_404(
        CategoriaSucursal.objects.select_for_update(),
        pk=configuracion_id,
        sucursal=sucursal,
        categoria__empresa_id=usuario.empresa_id,
    )
    configuracion.habilitada_venta = request.POST.get("habilitada_venta") == "on"
    configuracion.save(update_fields=["habilitada_venta"])
    messages.success(request, "Disponibilidad de la categoría actualizada para esta sucursal.")
    return redirect("products:administracion" if usuario.rol in ("propietario", "administrador") else "products:inicio")


@login_required(login_url="core:login")
@require_POST
@transaction.atomic
def actualizar_disponibilidad_producto(request, configuracion_id):
    usuario, sucursal = obtener_sucursal_operativa(actor=request.user)
    configuracion = get_object_or_404(
        ProductoSucursal.objects.select_for_update(),
        pk=configuracion_id,
        sucursal=sucursal,
        producto__empresa_id=usuario.empresa_id,
    )
    configuracion.habilitado_venta = request.POST.get("habilitado_venta") == "on"
    configuracion.save(update_fields=["habilitado_venta"])
    messages.success(request, "Disponibilidad del producto actualizada para esta sucursal.")
    return redirect("products:administracion" if usuario.rol in ("propietario", "administrador") else "products:inicio")


@login_required(login_url="core:login")
@require_POST
def actualizar_producto_sucursal(request, configuracion_id):
    usuario, sucursal = _contexto_administracion(request.user)
    configuracion = get_object_or_404(
        ProductoSucursal.objects.select_related("producto"),
        pk=configuracion_id, sucursal=sucursal,
        producto__empresa_id=usuario.empresa_id,
    )
    form = AjusteStockForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Ingresá un stock válido.")
        return redirect("products:administracion" if usuario.rol in ("propietario", "administrador") else "products:inicio")
    ajustar_stock_producto(
        producto_sucursal_id=configuracion.pk,
        actor=request.user,
        nuevo_stock=form.cleaned_data["stock"],
    )
    messages.success(request, "Stock actualizado para esta sucursal.")
    return redirect("products:administracion" if usuario.rol in ("propietario", "administrador") else "products:inicio")


@login_required(login_url="core:login")
@require_POST
def configurar_precio_producto(request, producto_id, presentacion_id):
    usuario, sucursal = _contexto_administracion(request.user)
    producto = get_object_or_404(
        Producto.objects.select_related("esquema_precio"),
        pk=producto_id, empresa_id=usuario.empresa_id,
    )
    presentacion = get_object_or_404(
        PresentacionPrecio.objects.select_related("esquema"),
        pk=presentacion_id, esquema_id=producto.esquema_precio_id,
    )
    try:
        precio_valor = Decimal(request.POST.get("precio", ""))
        if not precio_valor.is_finite() or precio_valor < 0:
            raise ValueError
    except (InvalidOperation, ValueError, TypeError):
        messages.error(request, "Ingresá un precio válido.")
        return redirect("products:administrar_precios")
    precio_producto = None if producto.esquema_precio.compartir_precios else producto
    precio, _ = PrecioPresentacionSucursal.objects.get_or_create(
        producto=precio_producto, presentacion=presentacion, grupo=sucursal.asignacion_grupo_precios.grupo,
        defaults={"precio": precio_valor},
    )
    if precio.precio != precio_valor:
        precio.precio = precio_valor
        precio.full_clean()
        precio.save(update_fields=["precio"])
    messages.success(request, f"Precio de {presentacion.nombre} actualizado.")
    return redirect("products:administrar_precios")


@login_required(login_url="core:login")
@transaction.atomic
def grupos_precios(request):
    usuario, sucursal_actual = _contexto_administracion(request.user)
    if request.method == "POST":
        if request.POST.get("accion") == "crear_grupo":
            nombre = (request.POST.get("nombre_grupo") or "").strip()
            if not nombre:
                messages.error(request, "Ingresá un nombre para el grupo.")
            elif len(nombre) > 120:
                messages.error(request, "El nombre del grupo no puede superar los 120 caracteres.")
            elif GrupoPrecio.objects.filter(empresa_id=usuario.empresa_id, nombre__iexact=nombre).exists():
                messages.error(request, "Ya existe un grupo con ese nombre.")
            else:
                GrupoPrecio.objects.create(empresa_id=usuario.empresa_id, nombre=nombre)
                messages.success(request, f"El grupo {nombre} fue creado.")
            return redirect("products:grupos_precios")
        sucursal_id = request.POST.get("sucursal_id")
        grupo_id = request.POST.get("grupo_id")
        sucursal = get_object_or_404(
            Sucursal, pk=sucursal_id, empresa_id=usuario.empresa_id,
        )
        grupo = get_object_or_404(
            GrupoPrecio, pk=grupo_id, empresa_id=usuario.empresa_id, activo=True,
        )
        asignacion, creada = GrupoPrecioSucursal.objects.select_for_update().get_or_create(
            sucursal=sucursal, defaults={"grupo": grupo},
        )
        if not creada and asignacion.grupo_id != grupo.pk:
            asignacion.grupo = grupo
            asignacion.save(update_fields=["grupo"])
        messages.success(request, f"El grupo de precios de {sucursal.nombre} fue actualizado.")
        return redirect("products:grupos_precios")
    sucursales = Sucursal.objects.filter(empresa_id=usuario.empresa_id).select_related(
        "asignacion_grupo_precios__grupo"
    ).order_by("nombre")
    return render(request, "products/grupos_precios.html", {
        "sucursal": sucursal_actual,
        "sucursales": sucursales,
        "grupos": GrupoPrecio.objects.filter(empresa_id=usuario.empresa_id, activo=True),
    })


@login_required(login_url="core:login")
def configuracion_catalogo(request):
    usuario, sucursal = _contexto_administracion(request.user)
    return render(request, "products/configuracion_catalogo.html", {
        "sucursal": sucursal,
        "categorias": Categoria.objects.filter(empresa_id=usuario.empresa_id),
        "configuraciones_categorias": CategoriaSucursal.objects.filter(sucursal=sucursal),
        "productos": Producto.objects.filter(empresa_id=usuario.empresa_id).select_related("categoria"),
        "esquemas": EsquemaPrecio.objects.filter(empresa_id=usuario.empresa_id).prefetch_related("presentaciones"),
        "descuentos": Descuento.objects.filter(empresa_id=usuario.empresa_id),
    })


@login_required(login_url="core:login")
def crear_categoria(request):
    usuario, sucursal = _contexto_administracion(request.user)
    form = CategoriaForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        categoria = form.save(commit=False)
        categoria.empresa_id = usuario.empresa_id
        categoria.save()
        messages.success(request, "Categoría creada.")
        return redirect("products:administracion" if usuario.rol in ("propietario", "administrador") else "products:inicio")
    return render(request, "products/formulario.html", {"form": form, "titulo": "Nueva categoría", "sucursal": sucursal})


@login_required(login_url="core:login")
def crear_esquema(request):
    usuario, sucursal = _contexto_administracion(request.user)
    form = EsquemaPrecioForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        esquema = form.save(commit=False)
        esquema.empresa_id = usuario.empresa_id
        esquema.save()
        messages.success(request, "Esquema creado. Ahora agregá sus presentaciones.")
        return redirect("products:administracion" if usuario.rol in ("propietario", "administrador") else "products:inicio")
    return render(request, "products/formulario.html", {"form": form, "titulo": "Nuevo esquema de precios", "sucursal": sucursal})


@login_required(login_url="core:login")
def crear_presentacion(request, esquema_id):
    usuario, sucursal = _contexto_administracion(request.user)
    esquema = get_object_or_404(EsquemaPrecio, pk=esquema_id, empresa_id=usuario.empresa_id)
    form = PresentacionPrecioForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        presentacion = form.save(commit=False)
        presentacion.esquema = esquema
        presentacion.save()
        messages.success(request, "Presentación agregada.")
        return redirect("products:administracion" if usuario.rol in ("propietario", "administrador") else "products:inicio")
    return render(request, "products/formulario.html", {"form": form, "titulo": f"Presentación para {esquema.nombre}", "sucursal": sucursal})


@login_required(login_url="core:login")
def crear_producto(request):
    usuario, sucursal = _contexto_administracion(request.user)
    form = ProductoForm(request.POST or None, request.FILES or None, empresa=usuario.empresa)
    if request.method == "POST" and form.is_valid():
        producto = form.save(commit=False)
        producto.empresa_id = usuario.empresa_id
        producto.save()
        messages.success(request, "Producto creado y preparado para las sucursales de la empresa.")
        return redirect("products:administracion" if usuario.rol in ("propietario", "administrador") else "products:inicio")
    return render(request, "products/formulario.html", {"form": form, "titulo": "Nuevo producto", "sucursal": sucursal})


@login_required(login_url="core:login")
def crear_descuento(request):
    usuario, sucursal = _contexto_administracion(request.user)
    form = DescuentoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        descuento = form.save(commit=False)
        descuento.empresa_id = usuario.empresa_id
        descuento.save()
        messages.success(request, "Descuento creado para toda la empresa.")
        return redirect("products:administracion" if usuario.rol in ("propietario", "administrador") else "products:inicio")
    return render(request, "products/formulario.html", {"form": form, "titulo": "Nuevo descuento", "sucursal": sucursal})


@login_required(login_url="core:login")
def configurar_categoria_sucursal(request, configuracion_id):
    usuario, sucursal = _contexto_administracion(request.user)
    configuracion = get_object_or_404(
        CategoriaSucursal.objects.select_related("categoria"),
        pk=configuracion_id, sucursal=sucursal, categoria__empresa_id=usuario.empresa_id,
    )
    form = CategoriaSucursalForm(request.POST or None, instance=configuracion)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Configuración de categoría actualizada.")
        return redirect("products:administracion" if usuario.rol in ("propietario", "administrador") else "products:inicio")
    return render(request, "products/formulario.html", {"form": form, "titulo": f"Categoría: {configuracion.categoria.nombre}", "sucursal": sucursal})


@login_required(login_url="core:login")
def configurar_producto_sucursal(request, configuracion_id):
    usuario, sucursal = _contexto_administracion(request.user)
    configuracion = get_object_or_404(
        ProductoSucursal.objects.select_related("producto"),
        pk=configuracion_id, sucursal=sucursal, producto__empresa_id=usuario.empresa_id,
    )
    form = ProductoSucursalAdminForm(request.POST or None, instance=configuracion)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Disponibilidad manual del producto actualizada.")
        return redirect("products:administracion" if usuario.rol in ("propietario", "administrador") else "products:inicio")
    return render(request, "products/formulario.html", {"form": form, "titulo": f"Producto: {configuracion.producto.nombre}", "sucursal": sucursal})


@login_required(login_url="core:login")
def editar_categoria(request, categoria_id):
    usuario, sucursal = _contexto_administracion(request.user)
    categoria = get_object_or_404(Categoria, pk=categoria_id, empresa_id=usuario.empresa_id)
    form = CategoriaForm(request.POST or None, instance=categoria)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Categoría actualizada.")
        return redirect("products:administracion" if usuario.rol in ("propietario", "administrador") else "products:inicio")
    return render(request, "products/formulario.html", {"form": form, "titulo": "Editar categoría", "sucursal": sucursal})


@login_required(login_url="core:login")
def editar_esquema(request, esquema_id):
    usuario, sucursal = _contexto_administracion(request.user)
    esquema = get_object_or_404(EsquemaPrecio, pk=esquema_id, empresa_id=usuario.empresa_id)
    form = EsquemaPrecioForm(request.POST or None, instance=esquema)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Esquema de precios actualizado.")
        return redirect("products:administracion" if usuario.rol in ("propietario", "administrador") else "products:inicio")
    return render(request, "products/formulario.html", {"form": form, "titulo": "Editar esquema de precios", "sucursal": sucursal})


@login_required(login_url="core:login")
def editar_presentacion(request, presentacion_id):
    usuario, sucursal = _contexto_administracion(request.user)
    presentacion = get_object_or_404(
        PresentacionPrecio.objects.select_related("esquema"),
        pk=presentacion_id, esquema__empresa_id=usuario.empresa_id,
    )
    form = PresentacionPrecioForm(request.POST or None, instance=presentacion)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Presentación actualizada.")
        return redirect("products:administracion" if usuario.rol in ("propietario", "administrador") else "products:inicio")
    return render(request, "products/formulario.html", {"form": form, "titulo": "Editar presentación", "sucursal": sucursal})


@login_required(login_url="core:login")
def editar_producto(request, producto_id):
    usuario, sucursal = _contexto_administracion(request.user)
    producto = get_object_or_404(Producto, pk=producto_id, empresa_id=usuario.empresa_id)
    form = ProductoForm(
        request.POST or None, request.FILES or None,
        empresa=usuario.empresa, instance=producto,
    )
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Producto actualizado.")
        return redirect("products:administracion" if usuario.rol in ("propietario", "administrador") else "products:inicio")
    return render(request, "products/formulario.html", {"form": form, "titulo": "Editar producto", "sucursal": sucursal})


@login_required(login_url="core:login")
def editar_descuento(request, descuento_id):
    usuario, sucursal = _contexto_administracion(request.user)
    descuento = get_object_or_404(Descuento, pk=descuento_id, empresa_id=usuario.empresa_id)
    form = DescuentoForm(request.POST or None, instance=descuento)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Descuento actualizado para toda la empresa.")
        return redirect("products:administracion" if usuario.rol in ("propietario", "administrador") else "products:inicio")
    return render(request, "products/formulario.html", {"form": form, "titulo": "Editar descuento", "sucursal": sucursal})
