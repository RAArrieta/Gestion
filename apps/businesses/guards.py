from contextvars import ContextVar
from contextlib import contextmanager


_cambio_estado_autorizado = ContextVar(
    "cambio_estado_autorizado",
    default=False,
)

_registro_cambio_dominio_autorizado = ContextVar(
    "registro_cambio_dominio_autorizado",
    default=False,
)

_registro_cambio_estado_autorizado = ContextVar(
    "registro_cambio_estado_autorizado",
    default=False,
)

_registro_empresa_autorizado = ContextVar(
    "registro_empresa_autorizado",
    default=False,
)

_registro_sucursal_autorizado = ContextVar(
    "registro_sucursal_autorizado",
    default=False,
)

_registro_dominio_autorizado = ContextVar(
    "registro_dominio_autorizado",
    default=False,
)


def cambio_estado_autorizado():
    return _cambio_estado_autorizado.get()


@contextmanager
def permitir_cambio_estado():
    token = _cambio_estado_autorizado.set(True)

    try:
        yield
    finally:
        _cambio_estado_autorizado.reset(token)


def registro_cambio_dominio_autorizado():
    return _registro_cambio_dominio_autorizado.get()


@contextmanager
def permitir_registro_cambio_dominio():
    token = _registro_cambio_dominio_autorizado.set(True)

    try:
        yield
    finally:
        _registro_cambio_dominio_autorizado.reset(token)


def registro_cambio_estado_autorizado():
    return _registro_cambio_estado_autorizado.get()


@contextmanager
def permitir_registro_cambio_estado():
    token = _registro_cambio_estado_autorizado.set(True)

    try:
        yield
    finally:
        _registro_cambio_estado_autorizado.reset(token)

def registro_empresa_autorizado():
    return _registro_empresa_autorizado.get()


@contextmanager
def permitir_registro_empresa():
    token = _registro_empresa_autorizado.set(True)

    try:
        yield
    finally:
        _registro_empresa_autorizado.reset(token)


def registro_sucursal_autorizado():
    return _registro_sucursal_autorizado.get()


@contextmanager
def permitir_registro_sucursal():
    token = _registro_sucursal_autorizado.set(True)

    try:
        yield
    finally:
        _registro_sucursal_autorizado.reset(token)


def registro_dominio_autorizado():
    return _registro_dominio_autorizado.get()


@contextmanager
def permitir_registro_dominio():
    token = _registro_dominio_autorizado.set(True)

    try:
        yield
    finally:
        _registro_dominio_autorizado.reset(token)