"""Límite de peticiones (rate limiting) con slowapi.

Se aplica sobre `POST /auth/login`, el único endpoint público que consume
credenciales: es la puerta de un ataque de fuerza bruta. La configuración
(ventana y límite) vive en `settings.login_rate_limit`.

El storage `memory://` vive **dentro del proceso**: funciona para la API en un
solo worker (Render hoy). Al pasar a varios workers o varias instancias cada
proceso contaría por su lado y el límite real sería `n × 5` por minuto; en ese
escenario hay que migrar el storage a un Redis compartido (storage_uri de
slowapi, p. ej. `redis://...`).
"""

from ipaddress import ip_address

from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.config.settings import settings


def _primera_ip_de_proxy(request: Request) -> str | None:
    """Primera IP de `X-Forwarded-For`, o None si falta o no es una IP válida.

    El formato del header es `cliente, proxy1, proxy2`; el primer valor es el
    que más cerca estuvo del cliente real (y el único que un cliente honesto
    no puede elegir). Un valor con basura (header mentido con texto, IP
    imposible, cadena vacía por el proxy) no se confía: se cae a la IP directa.
    """
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if not forwarded:
        return None
    try:
        ip_address(forwarded)
    except ValueError:
        return None
    return forwarded


def ip_cliente(request: Request) -> str:
    """IP que identifica el límite.

    En producción la API corre detrás del proxy de Render: `request.client.host`
    es la IP del proxy para todos los clientes, así que sin esto el límite sería
    global y un cliente bloquearía el login de toda la tienda.

    Con `settings.trust_proxy_headers` activo se usa la primera IP válida de
    `X-Forwarded-For`. El costo: un cliente que mienta con ese header se salta
    el límite (puede rotar IPs falsas), pero no puede bloquear el login de
    nadie más ni multiplicar sus propios intentos útiles (la ventana sigue
    aplicando por cada IP que invente).
    """
    if settings.trust_proxy_headers:
        ip_del_proxy = _primera_ip_de_proxy(request)
        if ip_del_proxy is not None:
            return ip_del_proxy
    return get_remote_address(request)


limiter = Limiter(
    key_func=ip_cliente,
    storage_uri="memory://",
)
