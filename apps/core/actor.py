"""LV-624: quién está haciendo la petición en curso, para reglas que viven en señales.

Una señal (`post_save`) no recibe la petición. Pasar el usuario a mano obliga a que cada
vista que guarda se acuerde, y la que se olvida abre la puerta sin avisar. Fuera de una
petición (comandos, importadores, pruebas) no hay actor y devuelve `None`.
"""

from contextvars import ContextVar

_actor = ContextVar("aerocontrol_actor", default=None)


def current_actor():
    user = _actor.get()
    return user if user is not None and user.is_authenticated else None


class ActorMiddleware:
    """Va después de `AuthenticationMiddleware`."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = _actor.set(request.user)
        try:
            return self.get_response(request)
        finally:
            _actor.reset(token)
