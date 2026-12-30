def contexto_sucursales(request):
    """Expone la cantidad de sucursales disponibles para la navegación."""
    usuario = getattr(request, "user", None)
    if not usuario or not usuario.is_authenticated or usuario.empresa_id is None:
        return {"cantidad_sucursales_disponibles": 0}
    from apps.core.views import sucursales_disponibles
    return {
        "cantidad_sucursales_disponibles": sucursales_disponibles(usuario).count()
    }
