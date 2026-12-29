from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction, IntegrityError
from django.contrib.auth.validators import UnicodeUsernameValidator
from .services import registrar_empresa

@transaction.atomic
def registrar_empresa_con_propietario(*, datos_empresa, datos_sucursal, datos_dominio, datos_propietario, password):
    """Registra empresa, primera sucursal, dominio y primer Propietario en una transacción."""
    campos = {"username", "first_name", "last_name", "email"}
    if not isinstance(datos_propietario, dict) or set(datos_propietario) - campos:
        raise ValidationError("Los datos del Propietario no son válidos.")
    username = datos_propietario.get("username", "").strip()
    if not username:
        raise ValidationError({"username": "El nombre de usuario es obligatorio."})
    UnicodeUsernameValidator()(username)
    if not isinstance(password, str) or not password:
        raise ValidationError({"password": "La contraseña es obligatoria."})
    empresa, sucursal, dominio = registrar_empresa(datos_empresa=datos_empresa, datos_sucursal=datos_sucursal, datos_dominio=datos_dominio)
    User = get_user_model()
    propietario = User(
        username=username, empresa=empresa, rol=User.Rol.PROPIETARIO,
        first_name=datos_propietario.get("first_name", "").strip(),
        last_name=datos_propietario.get("last_name", "").strip(),
        email=datos_propietario.get("email", "").strip(),
        is_active=True, is_staff=False, is_superuser=False,
    )
    validate_password(password, user=propietario)
    propietario.set_password(password)
    try:
        propietario.save()
    except IntegrityError:
        raise ValidationError({"username": "Ese nombre de usuario ya está registrado en esta empresa."})
    return empresa, sucursal, dominio, propietario
