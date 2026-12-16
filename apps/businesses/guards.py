from contextvars import ContextVar
from contextlib import contextmanager


_cambio_estado_autorizado = ContextVar(
    "cambio_estado_autorizado",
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
