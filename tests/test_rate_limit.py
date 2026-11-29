"""Tests de rate limiting en POST /auth/login: exceder el límite devuelve 429."""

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
