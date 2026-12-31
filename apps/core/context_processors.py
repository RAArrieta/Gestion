def contexto_sucursales(request):
    """Expone la cantidad de sucursales disponibles para la navegación."""
    usuario = getattr(request, "user", None)
    if not usuario or not usuario.is_authenticated or usuario.empresa_id is None:
        return {"cantidad_sucursales_disponibles": 0}
    from apps.core.views import sucursales_disponibles
    return {
        "cantidad_sucursales_disponibles": sucursales_disponibles(usuario).count()
    }


def contexto_empresa_actual(request):
    """Expone la empresa asociada al subdominio de la solicitud."""
    from apps.businesses.domain_services import obtener_empresa_por_request

    return {"empresa_actual": obtener_empresa_por_request(request)}
