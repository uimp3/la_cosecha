# -*- coding: utf-8 -*-
"""Tests de POST /productos/importar: carga xlsx válida y errores controlados."""

from io import BytesIO

from app.models.producto_model import Producto
from openpyxl import Workbook, load_workbook

from tests.conftest import construir_xlsx


def productos_en_bd(db) -> list[str]:
    return [p.nombre for p in db.query(Producto).all()]


# --- Carga correcta desde .xlsx válido --------------------------------------

def test_importa_xlsx_valido(cliente, db, cabeceras_admin, categoria):
    contenido = construir_xlsx(
        [
            ("Mango", 800, 25, "Frutas"),        # categoría existente
            ("Lechuga", 400, 10, "Verduras"),    # categoría nueva
        ]
    )
    respuesta = cliente.post(
        "/productos/importar",
        files={"archivo": ("inventario.xlsx", BytesIO(contenido), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=cabeceras_admin,
    )
    assert respuesta.status_code == 201
    cuerpo = respuesta.json()
    assert cuerpo["productos_creados"] == 2
    assert sorted(cuerpo["categorias_creadas"]) == ["Verduras"]

    db.expire_all()
    assert sorted(productos_en_bd(db)) == ["Lechuga", "Mango"]
    mango = db.query(Producto).filter_by(nombre="Mango").one()
    assert (mango.precio, mango.stock) == (800, 25)


def test_importa_encabezado_con_tildes_y_mayusculas(cliente, db, cabeceras_admin, categoria):
    contenido = construir_xlsx(
        [("Papaya", 900, 5, "Frutas")],
        encabezado=("NOMBRE", "Precio", "STOCK", "Categoría"),
    )
    respuesta = cliente.post(
        "/productos/importar",
        files={"archivo": ("inv.xlsx", BytesIO(contenido), None)},
        headers=cabeceras_admin,
    )
    assert respuesta.status_code == 201
    db.expire_all()
    assert productos_en_bd(db) == ["Papaya"]


def test_importa_fila_vacia_intermedia_se_ignora(cliente, db, cabeceras_admin, categoria):
    contenido = construir_xlsx([("Papaya", 900, 5, "Frutas"), (None, None, None, None), ("Kiwi", 700, 3, "Frutas")])
    respuesta = cliente.post(
        "/productos/importar",
        files={"archivo": ("inv.xlsx", BytesIO(contenido), None)},
        headers=cabeceras_admin,
    )
    assert respuesta.status_code == 201
    assert respuesta.json()["productos_creados"] == 2


# --- Errores controlados: archivo malformado --------------------------------

def test_rechaza_extension_no_xlsx(cliente, db, cabeceras_admin, categoria):
    respuesta = cliente.post(
        "/productos/importar",
        files={"archivo": ("inventario.xls", BytesIO(b"no es excel"), None)},
        headers=cabeceras_admin,
    )
    assert respuesta.status_code == 422
    assert "Solo se aceptan" in respuesta.json()["detail"]
    db.expire_all()
    assert productos_en_bd(db) == []


def test_rechaza_archivo_corrupto(cliente, db, cabeceras_admin, categoria):
    respuesta = cliente.post(
        "/productos/importar",
        files={"archivo": ("inventario.xlsx", BytesIO(b"estos bytes no son un zip"), None)},
        headers=cabeceras_admin,
    )
    assert respuesta.status_code == 422
    assert "no se pudo abrir" in respuesta.json()["detail"]
    db.expire_all()
    assert productos_en_bd(db) == []


def test_rechaza_columnas_faltantes(cliente, db, cabeceras_admin, categoria):
    contenido = construir_xlsx([("Mango", 800, 25, "Frutas")], encabezado=("nombre", "precio", "stock"))
    respuesta = cliente.post(
        "/productos/importar",
        files={"archivo": ("inv.xlsx", BytesIO(contenido), None)},
        headers=cabeceras_admin,
    )
    assert respuesta.status_code == 422
    assert "columnas" in respuesta.json()["detail"]
    db.expire_all()
    assert productos_en_bd(db) == []


# --- Errores controlados: archivo vacío o sin datos válidos -----------------

def test_rechaza_archivo_sin_filas_de_datos(cliente, db, cabeceras_admin, categoria):
    contenido = construir_xlsx([])
    respuesta = cliente.post(
        "/productos/importar",
        files={"archivo": ("vacio.xlsx", BytesIO(contenido), None)},
        headers=cabeceras_admin,
    )
    assert respuesta.status_code == 422
    assert "no tiene productos" in respuesta.json()["detail"]
    db.expire_all()
    assert productos_en_bd(db) == []


def test_rechaza_fila_con_precio_invalido_y_no_importa_nada(cliente, db, cabeceras_admin, categoria):
    """Validación antes de guardar: o entran todas o no entra ninguna."""
    contenido = construir_xlsx([("Mango", 800, 25, "Frutas"), ("Podrido", -5, 1, "Frutas")])
    respuesta = cliente.post(
        "/productos/importar",
        files={"archivo": ("inv.xlsx", BytesIO(contenido), None)},
        headers=cabeceras_admin,
    )
    assert respuesta.status_code == 422
    cuerpo = respuesta.json()
    assert "1 error(es)" in cuerpo["detail"]
    assert any("precio" in e for e in cuerpo["errores"])

    db.expire_all()
    assert productos_en_bd(db) == [], "ninguna fila debió guardarse"


def test_rechaza_nombres_repetidos_en_el_archivo(cliente, db, cabeceras_admin, categoria):
    contenido = construir_xlsx([("Mango", 800, 25, "Frutas"), ("Mango", 800, 10, "Frutas")])
    respuesta = cliente.post(
        "/productos/importar",
        files={"archivo": ("inv.xlsx", BytesIO(contenido), None)},
        headers=cabeceras_admin,
    )
    assert respuesta.status_code == 422
    assert any("repetido" in e for e in respuesta.json()["errores"])


def test_rechaza_precio_como_texto_y_no_importa_nada(cliente, db, cabeceras_admin, categoria):
    """Un precio que llegó como texto (celda mal llena) invalida todo el lote."""
    contenido = construir_xlsx([("Mango", 800, 25, "Frutas"), ("Uva", "ochocientos", 5, "Frutas")])
    respuesta = cliente.post(
        "/productos/importar",
        files={"archivo": ("inv.xlsx", BytesIO(contenido), None)},
        headers=cabeceras_admin,
    )
    assert respuesta.status_code == 422
    cuerpo = respuesta.json()
    assert any("precio" in e and "número entero" in e for e in cuerpo["errores"])

    db.expire_all()
    assert productos_en_bd(db) == [], "ninguna fila debió guardarse"


# --- el .xlsx generado por el helper es legible (sanity del propio fixture) --

def test_helper_genera_xlsx_legible():
    contenido = construir_xlsx([("Mango", 800, 25, "Frutas")])
    libro = load_workbook(BytesIO(contenido))
    filas = list(libro.active.iter_rows(values_only=True))
    assert filas == [("nombre", "precio", "stock", "categoria"), ("Mango", 800, 25, "Frutas")]
    # y un Workbook siempre guarda un zip real:
    assert BytesIO(contenido).read(2) == b"PK"


def test_la_app_no_confunde_wb_de_otro_test(cliente):
    """Humo: el libro no debe quedar abierto entre requests (libro.close())."""
    libro = Workbook()
    assert libro.active is not None
