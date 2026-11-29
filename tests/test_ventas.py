# -*- coding: utf-8 -*-
"""Tests de POST /ventas/: transacción única, límite de stock y vendedor del token."""

from app.models.producto_model import Producto
from app.models.venta_model import Venta

from tests.conftest import construir_xlsx  # noqa: F401  (evita Warning de colección vacía)


def contar_ventas(db) -> int:
    return db.query(Venta).count()


# --- La venta y el descuento ocurren en una sola transacción ----------------

def test_venta_exitosa_descuenta_stock_y_persiste(cliente, db, cabeceras_vendedor, producto):
    respuesta = cliente.post(
        "/ventas/",
        json={"detalles": [{"producto_id": producto.id, "cantidad": 3}]},
        headers=cabeceras_vendedor,
    )
    assert respuesta.status_code == 201
    cuerpo = respuesta.json()
    assert cuerpo["total"] == 3 * 500
    assert [d["subtotal"] for d in cuerpo["detalles"]] == [1500]

    db.expire_all()
    producto_bd = db.get(Producto, producto.id)
    assert producto_bd.stock == 7  # 10 - 3
    assert contar_ventas(db) == 1


def test_fallo_en_segunda_linea_revierte_todo(cliente, db, cabeceras_vendedor, producto, producto2):
    """Si una línea falla, no se guarda nada ni se descuenta stock de ninguna."""
    respuesta = cliente.post(
        "/ventas/",
        json={
            "detalles": [
                {"producto_id": producto.id, "cantidad": 2},      # posible (10 en stock)
                {"producto_id": producto2.id, "cantidad": 999},   # imposible (5 en stock)
            ]
        },
        headers=cabeceras_vendedor,
    )
    assert respuesta.status_code == 409
    detalle = respuesta.json()["detail"]
    assert "No hay suficiente Pera" in detalle
    assert "quedan 5" in detalle
    assert "se pidieron 999" in detalle

    db.expire_all()
    assert contar_ventas(db) == 0, "la venta no debió guardarse"
    assert db.get(Producto, producto.id).stock == 10, "el stock de la línea válida no debió descontarse"
    assert db.get(Producto, producto2.id).stock == 5


def test_producto_inexistente_revierte_todo(cliente, db, cabeceras_vendedor, producto):
    respuesta = cliente.post(
        "/ventas/",
        json={
            "detalles": [
                {"producto_id": producto.id, "cantidad": 1},
                {"producto_id": 99999, "cantidad": 1},
            ]
        },
        headers=cabeceras_vendedor,
    )
    assert respuesta.status_code == 404

    db.expire_all()
    assert contar_ventas(db) == 0
    assert db.get(Producto, producto.id).stock == 10


# --- No se puede vender más stock del disponible ----------------------------

def test_no_permite_vender_mas_stock_del_disponible(cliente, db, cabeceras_vendedor, producto):
    respuesta = cliente.post(
        "/ventas/",
        json={"detalles": [{"producto_id": producto.id, "cantidad": 11}]},  # hay 10
        headers=cabeceras_vendedor,
    )
    assert respuesta.status_code == 409
    assert "quedan 10" in respuesta.json()["detail"]

    db.expire_all()
    assert db.get(Producto, producto.id).stock == 10
    assert contar_ventas(db) == 0


def test_no_permite_vender_stock_agotado(cliente, db, cabeceras_vendedor, producto):
    producto.stock = 0
    db.commit()

    respuesta = cliente.post(
        "/ventas/",
        json={"detalles": [{"producto_id": producto.id, "cantidad": 1}]},
        headers=cabeceras_vendedor,
    )
    assert respuesta.status_code == 409
    db.expire_all()
    assert contar_ventas(db) == 0


def test_venta_vacia_rechazada_por_esquema(cliente, cabeceras_vendedor):
    respuesta = cliente.post("/ventas/", json={"detalles": []}, headers=cabeceras_vendedor)
    assert respuesta.status_code == 422


# --- El vendedor sale del token, nunca del cuerpo ---------------------------

def test_vendedor_se_guarda_del_token(cliente, db, cabeceras_vendedor, vendedor, producto):
    respuesta = cliente.post(
        "/ventas/",
        json={"detalles": [{"producto_id": producto.id, "cantidad": 1}]},
        headers=cabeceras_vendedor,
    )
    assert respuesta.status_code == 201
    cuerpo = respuesta.json()
    assert cuerpo["vendedor_id"] == vendedor.id
    assert cuerpo["vendedor_nombre"] == "Vende Dos"


def test_sin_token_no_hay_venta(cliente, producto):
    respuesta = cliente.post(
        "/ventas/",
        json={"detalles": [{"producto_id": producto.id, "cantidad": 1}]},
    )
    assert respuesta.status_code == 401


# --- Tokens inválidos ---------------------------------------------------------

def test_token_expirado_rechazado(cliente, producto):
    """Un token con `exp` en el pasado no sirve, aunque la firma sea válida."""
    from datetime import datetime, timedelta, timezone

    import jwt

    from app.config.settings import settings

    expirado = jwt.encode(
        {"sub": "1", "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
        settings.secret_key,
        algorithm=settings.algorithm,
    )
    respuesta = cliente.post(
        "/ventas/",
        json={"detalles": [{"producto_id": producto.id, "cantidad": 1}]},
        headers={"Authorization": f"Bearer {expirado}"},
    )
    assert respuesta.status_code == 401
    assert "vencida" in respuesta.json()["detail"]  # "Sesión inválida o vencida..."


def test_token_firmado_con_otra_clave_rechazado(cliente, producto):
    """Un token forjado con otra SECRET_KEY no pasa la verificación."""
    import jwt

    falsificado = jwt.encode({"sub": "1"}, "clave-malvada-de-otro-servidor", algorithm="HS256")
    respuesta = cliente.post(
        "/ventas/",
        json={"detalles": [{"producto_id": producto.id, "cantidad": 1}]},
        headers={"Authorization": f"Bearer {falsificado}"},
    )
    assert respuesta.status_code == 401


# --- Validaciones del esquema de venta ---------------------------------------

def test_cantidad_cero_rechazada(cliente, cabeceras_vendedor, producto):
    respuesta = cliente.post(
        "/ventas/",
        json={"detalles": [{"producto_id": producto.id, "cantidad": 0}]},
        headers=cabeceras_vendedor,
    )
    assert respuesta.status_code == 422


def test_cantidad_negativa_rechazada(cliente, cabeceras_vendedor, producto):
    respuesta = cliente.post(
        "/ventas/",
        json={"detalles": [{"producto_id": producto.id, "cantidad": -1}]},
        headers=cabeceras_vendedor,
    )
    assert respuesta.status_code == 422


def test_producto_repetido_en_la_misma_venta_rechazado(cliente, cabeceras_vendedor, producto):
    """Cada producto va una sola vez: no se aceptan dos líneas del mismo id."""
    respuesta = cliente.post(
        "/ventas/",
        json={
            "detalles": [
                {"producto_id": producto.id, "cantidad": 1},
                {"producto_id": producto.id, "cantidad": 2},
            ]
        },
        headers=cabeceras_vendedor,
    )
    assert respuesta.status_code == 422
    assert "una sola vez" in str(respuesta.json()).lower() or "repetidos" in str(respuesta.json()).lower()
