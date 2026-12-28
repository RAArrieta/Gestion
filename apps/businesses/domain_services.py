from django.conf import settings
from django.http.request import split_domain_port

from .models import DominioEmpresa


def obtener_host(request):
    """Devuelve el hostname normalizado, sin puerto ni punto final."""
    host, _puerto = split_domain_port(request.get_host())
    return host.lower().rstrip(".")


def obtener_subdominio(request):
    """Obtiene un único subdominio bajo el dominio base configurado."""
    host = obtener_host(request)
    dominio_base = getattr(
        settings, "GESTIA_DOMINIO_BASE", "gestia.com"
    ).strip().lower().strip(".")
    sufijo = f".{dominio_base}"

    if not dominio_base or not host.endswith(sufijo):
        return None

    subdominio = host[:-len(sufijo)]
    if not subdominio or "." in subdominio:
        return None
    return subdominio


def obtener_empresa_por_request(request):
    """Resuelve el tenant activo asociado al subdominio de la petición."""
    subdominio = obtener_subdominio(request)
    if subdominio is None:
        return None

    dominio = (
        DominioEmpresa.objects.select_related("empresa")
        .filter(
            subdominio=subdominio,
            vigente=True,
            empresa__activa=True,
        )
        .first()
    )
    return dominio.empresa if dominio is not None else None
