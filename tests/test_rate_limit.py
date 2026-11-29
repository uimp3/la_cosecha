"""Tests de rate limiting en POST /auth/login: exceder el límite devuelve 429."""

import pytest

datos = {"username": "nadie@example.com", "password": "clave-errada"}


def test_login_bajo_limite_no_bloquea(cliente):
    # menos de 5 intentos: el límite no interviene (fallan por credenciales, 401)
    for _ in range(4):
        respuesta = cliente.post("/auth/login", data=datos)
        assert respuesta.status_code == 401


def test_login_excede_limite_devuelve_429(cliente):
    codigos = []
    for _ in range(6):  # el límite es 5 por minuto
        respuesta = cliente.post("/auth/login", data=datos)
        codigos.append(respuesta.status_code)
    assert codigos[:5] == [401] * 5
    assert codigos[5] == 429
    assert "demasiadas" in respuesta.json()["detail"].lower()
    assert "Retry-After" in respuesta.headers


def test_login_429_no_aplica_a_otras_rutas(cliente):
    # el límite es solo de /auth/login: el resto de la API sigue respondiendo
    assert cliente.get("/").status_code == 200


def test_limite_cuenta_por_ip_del_proxy(cliente):
    # detrás del proxy la IP real viene en X-Forwarded-For: dos "clientes"
    # distintos tienen límites independientes y no se bloquean entre sí
    con_proxy = {"X-Forwarded-For": "203.0.113.10"}
    for _ in range(5):
        cliente.post("/auth/login", data=datos, headers=con_proxy)
    respuesta = cliente.post("/auth/login", data=datos, headers=con_proxy)
    assert respuesta.status_code == 429  # esta IP ya gastó su límite

    otra_ip = cliente.post("/auth/login", data=datos, headers={"X-Forwarded-For": "203.0.113.99"})
    assert otra_ip.status_code == 401  # falla por credenciales, no por el límite


def test_sin_header_de_proxy_usa_la_ip_del_cliente(cliente):
    # sin X-Forwarded-For el límite no cambia: todos los intentos caen en la
    # misma bolsa (la IP directa), igual que antes de la confianza al proxy
    for _ in range(5):
        cliente.post("/auth/login", data=datos)
    respuesta = cliente.post("/auth/login", data=datos)
    assert respuesta.status_code == 429


@pytest.mark.parametrize("spoof", ["texto-que-no-es-ip", "999.999.1.1", ""])
def test_header_de_proxy_invalido_se_ignora(cliente, spoof):
    # un X-Forwarded-For con basura no se confía: la bolsa es la IP directa,
    # igual que si el header no existiera
    headers_con_basura = {"X-Forwarded-For": spoof}
    for _ in range(5):
        cliente.post("/auth/login", data=datos, headers=headers_con_basura)
    respuesta = cliente.post("/auth/login", data=datos, headers=headers_con_basura)
    assert respuesta.status_code == 429  # misma IP directa: límite agotado


def test_trust_proxy_headers_false_usa_la_ip_directa(cliente):
    # con la confianza al proxy apagada, ni un X-Forwarded-For válido cambia
    # la bolsa: todos los intentos caen en la IP directa
    from app.config.settings import settings

    settings.trust_proxy_headers = False
    try:
        for _ in range(5):
            cliente.post("/auth/login", data=datos, headers={"X-Forwarded-For": "203.0.113.77"})
        respuesta = cliente.post("/auth/login", data=datos, headers={"X-Forwarded-For": "203.0.113.77"})
        assert respuesta.status_code == 429

        # y una IP de proxy distinta NO abre bolsa nueva: la llave es la directa
        respuesta_otra = cliente.post("/auth/login", data=datos, headers={"X-Forwarded-For": "203.0.113.99"})
        assert respuesta_otra.status_code == 429
    finally:
        settings.trust_proxy_headers = True
