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


def test_ventas_paginadas_con_filtros_de_fecha_y_vendedor(
    cliente, db, cabeceras_admin, cabeceras_vendedor, producto2
):
    """El total refleja el filtro: admin/vendedora y hoy/mañana ven números distintos."""
    from datetime import timedelta

    from app.services import venta_service

    def registrar_venta(cantidad: int, cabeceras):
        respuesta = cliente.post(
            "/ventas/",
            json={"detalles": [{"producto_id": producto2.id, "cantidad": cantidad}]},
            headers=cabeceras,
        )
        assert respuesta.status_code == 201, respuesta.json()

    registrar_venta(1, cabeceras_vendedor)  # una venta de la vendedora
    registrar_venta(2, cabeceras_admin)     # y una del admin

    hoy = venta_service.hoy().isoformat()

    # admin ve las 2 ventas de hoy
    cuerpo_admin = cliente.get(f"/ventas/?fecha={hoy}", headers=cabeceras_admin).json()
    assert cuerpo_admin["total"] == 2
    assert len(cuerpo_admin["items"]) == 2

    # la vendedora solo ve la suya, aunque el día sea el mismo
    cuerpo_vendedor = cliente.get(f"/ventas/?fecha={hoy}", headers=cabeceras_vendedor).json()
    assert cuerpo_vendedor["total"] == 1
    assert len(cuerpo_vendedor["items"]) == 1

    # un día sin ventas: total 0 y página vacía, no error
    sin_ventas = (venta_service.hoy() + timedelta(days=1)).isoformat()
    cuerpo_otro_dia = cliente.get(f"/ventas/?fecha={sin_ventas}", headers=cabeceras_admin).json()
    assert cuerpo_otro_dia["total"] == 0
    assert cuerpo_otro_dia["items"] == []

    # la paginación aplica dentro del filtro: limit=1 conserva el total 2
    pagina = cliente.get(f"/ventas/?fecha={hoy}&limit=1", headers=cabeceras_admin).json()
    assert pagina["total"] == 2
    assert len(pagina["items"]) == 1
    assert pagina["limit"] == 1
