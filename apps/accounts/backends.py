from django.conf import settings
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.hashers import check_password, make_password
from django.db.models import F, Value, Case, When, BooleanField, PositiveSmallIntegerField

from apps.businesses.domain_services import obtener_empresa_por_request, obtener_host
from .models import Usuario
from .managers import autorizar_cambios_bloqueo


_DUMMY_PASSWORD_HASH = make_password("gestia-dummy-password-not-used")


class AutenticacionEmpresaBackend(ModelBackend):

    def authenticate(self, request, username=None, password=None, **kwargs):
        if not request or not username or not password:
            return None

        empresa = obtener_empresa_por_request(request)
        if empresa is None:
            return None

        usuario = Usuario.objects.filter(
            username=username, empresa=empresa
        ).first()

        if usuario is None:
            check_password(password, _DUMMY_PASSWORD_HASH)
            return None

        password_correcta = check_password(password, usuario.password)
        if not usuario.is_active or usuario.bloqueado_por_intentos:
            return None

        if not password_correcta:
            with autorizar_cambios_bloqueo():
                Usuario.objects.filter(
                    pk=usuario.pk,
                    is_active=True,
                    bloqueado_por_intentos=False,
                ).update(
                    intentos_fallidos=Case(
                        When(
                            intentos_fallidos__lt=3,
                            then=F("intentos_fallidos") + 1,
                        ),
                        default=Value(3),
                        output_field=PositiveSmallIntegerField(),
                    ),
                    bloqueado_por_intentos=Case(
                        When(intentos_fallidos__gte=2, then=Value(True)),
                        default=F("bloqueado_por_intentos"),
                        output_field=BooleanField(),
                    ),
                )
            return None

        with autorizar_cambios_bloqueo():
            actualizado = Usuario.objects.filter(
                pk=usuario.pk,
                is_active=True,
                bloqueado_por_intentos=False,
            ).update(intentos_fallidos=0)

        if actualizado != 1 or not self.user_can_authenticate(usuario):
            return None
        return usuario


class AutenticacionCentralBackend(ModelBackend):

    def authenticate(self, request, username=None, password=None, **kwargs):
        if not request or not username or not password:
            return None

        dominio_base = getattr(
            settings, "GESTIA_DOMINIO_BASE", "gestia.com"
        ).strip().lower().strip(".")
        host = obtener_host(request)

        if host not in {dominio_base, "localhost", "127.0.0.1"}:
            return None

        usuario = Usuario.objects.filter(
            username=username,
            empresa__isnull=True,
            is_staff=True,
            is_superuser=True,
            is_active=True,
        ).first()

        if usuario is None:
            check_password(password, _DUMMY_PASSWORD_HASH)
            return None

        password_correcta = check_password(password, usuario.password)
        if password_correcta and self.user_can_authenticate(usuario):
            return usuario
        return None
