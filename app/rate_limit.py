"""Límite de peticiones (rate limiting) con slowapi.

Se aplica sobre `POST /auth/login`, el único endpoint público que consume
credenciales: es la puerta de un ataque de fuerza bruta. La configuración
(ventana y límite) vive en `settings.login_rate_limit`.
"""

from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(
    key_func=get_remote_address,  # límite por IP del cliente
    storage_uri="memory://",
)
