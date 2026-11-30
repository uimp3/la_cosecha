"""Tests de POST /productos/importar-api: importación desde DistriOfertas.

La API externa se simula con `httpx.MockTransport`: ningún test toca la red real.
El cliente HTTP del service se sustituye por uno con transporte simulado, igual
a como respondería el proveedor (JSON `{data: [...], meta: {...}}`).
"""

import httpx
import pytest

from app.models.producto_model import Producto
from app.services import importacion_api_service

PRODUCTO = {
    "id": 1,
    "codigo": "D001",
    "name": '"AROMA" CHOCOLATE TRADICIONAL.*500GRS CJ*50',
    "descripcion": "",
    "unit": "UND",
    "stock": 40,
    "image": "",
    "brand": "AROMA",
    "category": "CH",
    "grupo_id": 7,
    "price": 9500,
    "packings": [],
    "nomlista": "P1",
}


def armar_paginas(por_pagina: dict[int, list[dict]], pages: int | None = None, q_esperado: str | None = None):
    """Construye un httpx.MockTransport que sirve las páginas dadas, como la API real."""
    total_pages = pages if pages is not None else max(por_pagina, default=1)

    def manejador(request: httpx.Request) -> httpx.Response:
        page = int(request.url.params["page"])
        limit = int(request.url.params["limit"])
        assert limit == 100
        if q_esperado is not None:
            assert request.url.params["q"] == q_esperado
        return httpx.Response(
            200,
            json={
                "data": por_pagina.get(page, []),  # página fuera de rango → data vacía, sin error
                "meta": {"total": 3026, "page": page, "limit": limit, "pages": total_pages},
            },
        )

    return httpx.MockTransport(manejador)


@pytest.fixture()
def cliente_api(monkeypatch):
    """Reemplaza el cliente HTTP del service por uno con transporte simulado."""

    def _instalar(transporte: httpx.MockTransport):
        def crear() -> httpx.Client:
            return httpx.Client(base_url="https://mock.distriofertas/api", transport=transporte)

        monkeypatch.setattr(importacion_api_service, "_crear_cliente", crear)
        return crear()

    yield _instalar


def importar(cliente, cabeceras_admin, **cuerpo) -> httpx.Response:
    return cliente.post("/productos/importar-api", json=cuerpo or {"modo": "completo"}, headers=cabeceras_admin)


# --- Importación completa ----------------------------------------------------

def test_importa_completo_dos_paginas(cliente, cliente_api, cabeceras_admin, db):
    paginas = {
        1: [{**PRODUCTO, "id": 1, "name": "ARROZ DIANA 500G", "price": 3200, "category": "GR"}],
        2: [{**PRODUCTO, "id": 2, "name": '"ASOFEL' + '"' + " DETERGENTE 1L", "price": 7800, "category": "AS"}],
    }
    cliente_api(armar_paginas(paginas))

    respuesta = importar(cliente, cabeceras_admin, modo="completo")

    assert respuesta.status_code == 200
    resumen = respuesta.json()
    assert resumen == {"creados": 2, "actualizados": 0, "descartados": 0, "total_recibidos": 2}
    db.expire_all()
    nombres = sorted(p.nombre for p in db.query(Producto).all())
    assert nombres == ["ASOFEL Detergente 1L", "Arroz Diana 500G"]


def test_importacion_es_idempotente_segunda_corrida_no_duplica(cliente, cliente_api, cabeceras_admin, db):
    cliente_api(armar_paginas({1: [PRODUCTO]}))

    primera = importar(cliente, cabeceras_admin)
    segunda = importar(cliente, cabeceras_admin)

    assert primera.json()["creados"] == 1
    resumen = segunda.json()
    assert resumen["creados"] == 0
    assert resumen["actualizados"] == 1
    db.expire_all()
    assert len(db.query(Producto).all()) == 1


def test_actualiza_precio_y_categoria_de_existentes(cliente, cliente_api, cabeceras_admin, db, categoria):
    db.add(Producto(nombre="Arroz Diana 500G", precio=100, stock=3, categoria_id=categoria.id))
    db.commit()
    cliente_api(armar_paginas({1: [{"id": 9, "name": "ARROZ DIANA 500G", "price": 3400, "category": "GR", "stock": 7}]}))

    respuesta = importar(cliente, cabeceras_admin)

    assert respuesta.status_code == 200
    assert respuesta.json()["actualizados"] == 1
    db.expire_all()
    arroz = db.query(Producto).one()
    assert arroz.precio == 3400
    assert arroz.stock == 3  # el stock local manda: el proveedor no lo pisa
    assert arroz.categoria.nombre == "Granos"  # recategorizado según el mapeo de códigos


# --- Búsqueda ----------------------------------------------------------------

def test_importa_por_busqueda(cliente, cliente_api, cabeceras_admin):
    cliente_api(armar_paginas({1: [PRODUCTO]}, q_esperado="arroz"))

    respuesta = importar(cliente, cabeceras_admin, modo="busqueda", q="arroz")

    assert respuesta.status_code == 200
    assert respuesta.json()["total_recibidos"] == 1


def test_busqueda_sin_q_falla_validacion(cliente, cabeceras_admin):
    respuesta = importar(cliente, cabeceras_admin, modo="busqueda")

    assert respuesta.status_code == 422
    assert "q" in respuesta.text


# --- Categorías y limpieza de nombres ----------------------------------------

def test_categoria_desconocida_va_a_sin_categorizar(cliente, cliente_api, cabeceras_admin, db):
    cliente_api(armar_paginas({1: [{**PRODUCTO, "category": "ZZ"}]}))

    respuesta = importar(cliente, cabeceras_admin)

    assert respuesta.status_code == 200
    db.expire_all()
    producto = db.query(Producto).one()
    assert producto.categoria.nombre == "Sin categorizar"


def test_limpia_nombre_y_extrae_marca_del_modelo(cliente, cliente_api, cabeceras_admin, db):
    cliente_api(armar_paginas({1: [PRODUCTO]}))

    importar(cliente, cabeceras_admin)

    db.expire_all()
    producto = db.query(Producto).one()
    # Sin columna de marca (ADR 0006): la marca se antepone al nombre limpio.
    assert producto.nombre == "AROMA Chocolate Tradicional"
    assert "500GRS" not in producto.nombre and "CJ" not in producto.nombre


def test_limpieza_de_nombre_casos_borde():
    limpiar = importacion_api_service._limpiar_nombre
    assert limpiar('"DIANA" ARROZ.*CJ*10') == ("Arroz", "DIANA")
    assert limpiar(" PANELA REDONDA ") == ("Panela Redonda", None)
    assert limpiar('"SAL"') == ("Sal", None)  # solo marca: no hay nombre que limpiar


# --- Permisos ----------------------------------------------------------------

def test_vendedor_no_puede_importar(cliente, cabeceras_vendedor):
    respuesta = cliente.post("/productos/importar-api", json={"modo": "completo"}, headers=cabeceras_vendedor)

    assert respuesta.status_code == 403


# --- Errores del proveedor ----------------------------------------------------

def test_timeout_del_proveedor_responde_502(cliente, cliente_api, cabeceras_admin):
    def manejador(request: httpx.Request):
        raise httpx.ConnectTimeout("se acabó el tiempo", request=request)

    cliente_api(httpx.MockTransport(manejador))

    respuesta = importar(cliente, cabeceras_admin)

    assert respuesta.status_code == 502
    assert "tiempo" in respuesta.json()["detail"]


def test_proveedor_inaccesible_responde_502(cliente, cliente_api, cabeceras_admin):
    def manejador(request: httpx.Request):
        raise httpx.ConnectError("conexión rehusada", request=request)

    cliente_api(httpx.MockTransport(manejador))

    respuesta = importar(cliente, cabeceras_admin)

    assert respuesta.status_code == 502


def test_respuesta_sin_data_responde_422(cliente, cliente_api, cabeceras_admin):
    cliente_api(httpx.MockTransport(lambda request: httpx.Response(200, json={"meta": {}})))

    respuesta = importar(cliente, cabeceras_admin)

    assert respuesta.status_code == 422
    assert "data" in respuesta.json()["detail"]


def test_respuesta_no_json_responde_422(cliente, cliente_api, cabeceras_admin):
    cliente_api(httpx.MockTransport(lambda request: httpx.Response(200, text="<html>oops</html>")))

    respuesta = importar(cliente, cabeceras_admin)

    # Cuerpo HTTP inservible = respuesta malformada: 422, como un JSON sin 'data'.
    assert respuesta.status_code == 422


def test_codigo_http_del_proveedor_se_reporta_502(cliente, cliente_api, cabeceras_admin):
    cliente_api(httpx.MockTransport(lambda request: httpx.Response(500, json={"error": "boom"})))

    respuesta = importar(cliente, cabeceras_admin)

    assert respuesta.status_code == 502


def test_campos_criticos_ausentes_responde_422_y_no_guarda_nada(cliente, cliente_api, cabeceras_admin, db):
    malo = {"id": 2, "name": "SIN PRECIO"}  # sin 'price'
    cliente_api(armar_paginas({1: [{**PRODUCTO, "id": 1, "name": ""}, malo]}))

    respuesta = importar(cliente, cabeceras_admin)

    assert respuesta.status_code == 422
    detalle = respuesta.json()["detail"]
    assert "2" in detalle  # conteo de descartados en el mensaje
    db.expire_all()
    assert db.query(Producto).count() == 0  # nada silencioso: no se guardó nada


def test_precio_no_positivo_se_descarta(cliente, cliente_api, cabeceras_admin):
    cliente_api(armar_paginas({1: [{**PRODUCTO, "price": 0}]}))

    respuesta = importar(cliente, cabeceras_admin)

    assert respuesta.status_code == 422


def test_sin_productos_para_importar_responde_422(cliente, cliente_api, cabeceras_admin):
    cliente_api(armar_paginas({}))

    respuesta = importar(cliente, cabeceras_admin)

    assert respuesta.status_code == 422
    assert "no devolvió productos" in respuesta.json()["detail"]
