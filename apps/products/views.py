from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import AjusteStockForm
from .models import CategoriaSucursal, ProductoSucursal
from .services import ajustar_stock_producto, obtener_sucursal_operativa


@login_required(login_url="core:login")
def inicio(request):
    usuario, sucursal = obtener_sucursal_operativa(actor=request.user)
    categorias = (
        CategoriaSucursal.objects.filter(
            sucursal=sucursal,
            categoria__empresa_id=usuario.empresa_id,
            categoria__activa=True,
        )
        .select_related("categoria")
        .prefetch_related("categoria__productos__configuraciones_sucursal")
        .order_by("categoria__orden", "categoria__nombre")
    )
    productos = (
        ProductoSucursal.objects.filter(
            sucursal=sucursal,
            producto__empresa_id=usuario.empresa_id,
            producto__activo=True,
        )
        .select_related("producto", "producto__categoria", "producto__esquema_precio")
        .order_by("producto__categoria__orden", "producto__orden", "producto__nombre")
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
