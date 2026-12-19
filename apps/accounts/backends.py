from django.conf import settings
from django.contrib.auth.backends import ModelBackend

from apps.businesses.models import DominioEmpresa
from .models import Usuario


class AutenticacionEmpresaBackend(ModelBackend):

    def authenticate(self, request, username=None, password=None, **kwargs):

        if not request or not username or not password:
            return None

        dominio_base = getattr(
            settings,
            "GESTIA_DOMINIO_BASE",
            "gestia.com"
        )

        host = request.get_host().split(":")[0].lower()
        sufijo = f".{dominio_base}"

        if not host.endswith(sufijo):
            return None

        subdominio = host[:-len(sufijo)]

        if not subdominio or "." in subdominio:
            return None

        dominio = (
            DominioEmpresa.objects
            .select_related("empresa")
            .filter(
                subdominio=subdominio,
                vigente=True,
                empresa__activa=True
            )
            .first()
        )

        if dominio is None:
            return None

        usuario = (
            Usuario.objects
            .filter(
                username=username,
                empresa=dominio.empresa
            )
            .first()
        )

        if (
            usuario is not None
            and usuario.check_password(password)
            and self.user_can_authenticate(usuario)
        ):
            return usuario

        return None


class AutenticacionCentralBackend(ModelBackend):

    def authenticate(self, request, username=None, password=None, **kwargs):

        if not request or not username or not password:
            return None

        dominio_base = getattr(
            settings,
            "GESTIA_DOMINIO_BASE",
            "gestia.com"
        )

        host = request.get_host().split(":")[0].lower()

        hosts_centrales = {
            dominio_base,
            "localhost",
            "127.0.0.1",
        }

        if host not in hosts_centrales:
            return None

        usuario = (
            Usuario.objects
            .filter(
                username=username,
                empresa__isnull=True,
                is_staff=True
            )
            .first()
        )

        if (
            usuario is not None
            and usuario.check_password(password)
            and self.user_can_authenticate(usuario)
        ):
            return usuario

        return None
