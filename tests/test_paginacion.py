"""Tests de paginación: skip/limit y el sobre `Pagina` con total."""

from app.models.producto_model import Producto

BASE = "/productos"


def crear_productos(db, categoria, cuantos: int):
    for i in range(cuantos):
        producto = Producto(nombre=f"Producto {i}", precio=100 + i, stock=1, categoria_id=categoria.id)
        db.add(producto)
    db.commit()


def test_listado_paginado_trae_total_y_items(cliente, db, cabeceras_admin, categoria):
    crear_productos(db, categoria, 5)
    respuesta = cliente.get(f"{BASE}/", headers=cabeceras_admin)
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["total"] == 5
    assert cuerpo["skip"] == 0
    assert cuerpo["limit"] == 50  # límite por defecto
    assert len(cuerpo["items"]) == 5


def test_paginacion_respeta_skip_y_limit(cliente, db, cabeceras_admin, categoria):
    crear_productos(db, categoria, 10)
    respuesta = cliente.get(f"{BASE}/?skip=2&limit=3", headers=cabeceras_admin)
    cuerpo = respuesta.json()
    assert cuerpo["total"] == 10  # el total no cambia al paginar
    assert len(cuerpo["items"]) == 3
    assert [item["nombre"] for item in cuerpo["items"]] == ["Producto 2", "Producto 3", "Producto 4"]


def test_paginacion_mas_alla_del_final_devuelve_items_vacios(cliente, db, cabeceras_admin, categoria):
    crear_productos(db, categoria, 3)
    respuesta = cliente.get(f"{BASE}/?skip=10", headers=cabeceras_admin)
    cuerpo = respuesta.json()
    assert respuesta.status_code == 200
    assert cuerpo["total"] == 3
    assert cuerpo["items"] == []


def test_limit_por_encima_del_maximo_se_rechaza(cliente, cabeceras_admin):
    respuesta = cliente.get(f"{BASE}/?limit=101", headers=cabeceras_admin)
    assert respuesta.status_code == 422


def test_limit_por_debajo_de_uno_se_rechaza(cliente, cabeceras_admin):
    respuesta = cliente.get(f"{BASE}/?limit=0", headers=cabeceras_admin)
    assert respuesta.status_code == 422


def test_skip_negativo_se_rechaza(cliente, cabeceras_admin):
    respuesta = cliente.get(f"{BASE}/?skip=-1", headers=cabeceras_admin)
    assert respuesta.status_code == 422


def test_ventas_y_usuarios_tambien_paginan(cliente, db, cabeceras_admin, categoria):
    respuesta_usuarios = cliente.get("/usuarios/?skip=0&limit=1", headers=cabeceras_admin)
    cuerpo_usuarios = respuesta_usuarios.json()
    assert respuesta_usuarios.status_code == 200
    assert cuerpo_usuarios["total"] >= 1
    assert len(cuerpo_usuarios["items"]) <= 1

    respuesta_ventas = cliente.get("/ventas/", headers=cabeceras_admin)
    assert respuesta_ventas.status_code == 200
    cuerpo_ventas = respuesta_ventas.json()
    assert set(cuerpo_ventas) == {"total", "skip", "limit", "items"}
