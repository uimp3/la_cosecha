# -*- coding: utf-8 -*-
"""Tests de permisos por rol: vendedor no modifica productos; admin sí."""

from app.models.producto_model import Producto

BASE = "/productos"


# --- Vendedor NO puede crear / editar / eliminar -----------------------------

def test_vendedor_no_puede_crear_producto(cliente, db, cabeceras_vendedor, categoria):
    respuesta = cliente.post(
        BASE + "/",
        json={"nombre": "Naranja", "precio": 250, "stock": 30, "categoria_id": categoria.id},
        headers=cabeceras_vendedor,
    )
    assert respuesta.status_code == 403
    assert "permiso" in respuesta.json()["detail"].lower()
    assert db.query(Producto).count() == 0


def test_vendedor_no_puede_editar_producto(cliente, cabeceras_vendedor, producto, categoria):
    respuesta = cliente.put(
        f"{BASE}/{producto.id}",
        json={"nombre": "Manzana Roja", "precio": 600, "stock": 99, "categoria_id": categoria.id},
        headers=cabeceras_vendedor,
    )
    assert respuesta.status_code == 403


def test_vendedor_no_puede_eliminar_producto(cliente, cabeceras_vendedor, producto):
    respuesta = cliente.delete(f"{BASE}/{producto.id}", headers=cabeceras_vendedor)
    assert respuesta.status_code == 403


def test_vendedor_no_puede_importar_inventario(cliente, cabeceras_vendedor, categoria):
    from io import BytesIO

    from tests.conftest import construir_xlsx

    contenido = construir_xlsx([("Mango", 800, 25, "Frutas")])
    respuesta = cliente.post(
        f"{BASE}/importar",
        files={"archivo": ("inv.xlsx", BytesIO(contenido), None)},
        headers=cabeceras_vendedor,
    )
    assert respuesta.status_code == 403


# --- Admin SÍ puede ----------------------------------------------------------

def test_admin_puede_crear_producto(cliente, db, cabeceras_admin, categoria):
    respuesta = cliente.post(
        BASE + "/",
        json={"nombre": "Naranja", "precio": 250, "stock": 30, "categoria_id": categoria.id},
        headers=cabeceras_admin,
    )
    assert respuesta.status_code == 201
    assert respuesta.json()["nombre"] == "Naranja"


def test_admin_puede_editar_producto(cliente, db, cabeceras_admin, producto, categoria):
    respuesta = cliente.put(
        f"{BASE}/{producto.id}",
        json={"nombre": "Manzana Roja", "precio": 600, "stock": 99, "categoria_id": categoria.id},
        headers=cabeceras_admin,
    )
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert (cuerpo["nombre"], cuerpo["precio"], cuerpo["stock"]) == ("Manzana Roja", 600, 99)


def test_admin_puede_eliminar_producto(cliente, db, cabeceras_admin, producto):
    respuesta = cliente.delete(f"{BASE}/{producto.id}", headers=cabeceras_admin)
    assert respuesta.status_code == 204
    db.expunge(producto)   # la instancia quedó borrada por el request; evitar refrescarla
    db.expire_all()
    assert db.get(Producto, producto.id) is None


def test_admin_puede_importar_inventario(cliente, db, cabeceras_admin, categoria):
    from io import BytesIO

    from tests.conftest import construir_xlsx

    contenido = construir_xlsx([("Mango", 800, 25, "Frutas")])
    respuesta = cliente.post(
        f"{BASE}/importar",
        files={"archivo": ("inv.xlsx", BytesIO(contenido), None)},
        headers=cabeceras_admin,
    )
    assert respuesta.status_code == 201


# --- Sin sesión nada de escritura es posible ---------------------------------

def test_anonimo_no_puede_nada(cliente, categoria, producto):
    assert cliente.post(BASE + "/", json={"nombre": "X", "precio": 1, "stock": 1, "categoria_id": categoria.id}).status_code == 401
    assert cliente.put(f"{BASE}/{producto.id}", json={"nombre": "X", "precio": 1, "stock": 1, "categoria_id": categoria.id}).status_code == 401
    assert cliente.delete(f"{BASE}/{producto.id}").status_code == 401


# --- Lectura con sesión (cualquier rol) --------------------------------------

def test_vendedor_puede_leer_productos(cliente, cabeceras_vendedor, producto):
    respuesta = cliente.get(BASE + "/", headers=cabeceras_vendedor)
    assert respuesta.status_code == 200
    assert respuesta.json()["total"] == 1
    assert [p["nombre"] for p in respuesta.json()["items"]] == ["Manzana"]


def test_login_real_entrega_token_valido(cliente, vendedor):
    respuesta = cliente.post(
        "/auth/login",
        data={"username": vendedor.correo, "password": "clave-1234"},
    )
    assert respuesta.status_code == 200
    token = respuesta.json()["access_token"]
    yo = cliente.get("/auth/yo", headers={"Authorization": f"Bearer {token}"})
    assert yo.status_code == 200
    assert yo.json()["rol"] == "vendedor"
