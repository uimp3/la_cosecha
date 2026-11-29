"""Límite de peticiones (rate limiting) con slowapi.

Se aplica sobre `POST /auth/login`, el único endpoint público que consume
credenciales: es la puerta de un ataque de fuerza bruta. La configuración
(ventana y límite) vive en `settings.login_rate_limit`.
"""

from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.config.settings import settings


def ip_cliente(request: Request) -> str:
    """IP que identifica el límite.

    En producción la API corre detrás del proxy de Render: `request.client.host`
    es la IP del proxy para todos los clientes, así que sin esto el límite sería
    global y un cliente bloquearía el login de toda la tienda.

    Con `settings.trust_proxy_headers` activo se usa el primer valor de
    `X-Forwarded-For`. El costo: un cliente que mienta con ese header se salta
    el límite (puede rotar IPs falsas), pero no puede bloquear el login de
    nadie más ni multiplicar sus propios intentos útiles (la ventana sigue
    aplicando por cada IP que invente).
    """
    if settings.trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return get_remote_address(request)


limiter = Limiter(
    key_func=ip_cliente,
    storage_uri="memory://",
)
