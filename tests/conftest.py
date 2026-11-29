# -*- coding: utf-8 -*-
"""Fixtures compartidas para la suite de pruebas de La Cosecha.

Punto clave: todas las variables de entorno se fijan ANTES de importar
cualquier módulo de `app`, porque `app.config.settings` se evalúa al importar.
Así el engine de SQLAlchemy apunta a la base de pruebas y nunca a la de
producción.
"""

import os

# --- Configuración de la base de pruebas (debe ir primero) -----------------
URL_BASE_PRUEBAS = "postgresql+psycopg://postgres:postgres@localhost:5434/la_cosecha_test"

# Asignación directa (no setdefault): si algo en el entorno apuntara a otra
# base, gana SIEMPRE la de pruebas.
os.environ["DATABASE_URL"] = URL_BASE_PRUEBAS
os.environ.setdefault("SECRET_KEY", "clave-solo-para-pruebas")
os.environ.setdefault("ADMIN_NOMBRE", "Admin de Pruebas")
os.environ.setdefault("ADMIN_CORREO", "admin@test.local")
os.environ.setdefault("ADMIN_CONTRASENA", "clave-admin-test")
os.environ.setdefault("ECHO_SQL", "false")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.orm import sessionmaker

from app import models
from app.config.database import Base, get_db
from app.main import app
from app.seguridad.tokens import crear_token
from app.services import usuario_service

URL_PRUEBAS = os.environ["DATABASE_URL"]
engine_pruebas = None  # se crea lazy para fallar claro si el contenedor no está


@pytest.fixture(scope="session")
def engine():
    """Engine contra la base de pruebas (contenedor Docker en :5434)."""
    global engine_pruebas
    from sqlalchemy import create_engine

    engine_pruebas = create_engine(URL_PRUEBAS, pool_pre_ping=True)
    try:
        with engine_pruebas.connect() as conexion:
            base_conectada = conexion.exec_driver_sql("SELECT current_database()").scalar()
            if base_conectada != "la_cosecha_test":
                pytest.fail(
                    f"PELIGRO: DATABASE_URL apunta a '{base_conectada}', no a 'la_cosecha_test'. "
                    "Los tests abortan para no tocar otra base."
                )
    except pytest.fail.Exception:
        raise
    except Exception as error:  # pragma: no cover - diagnóstico
        pytest.fail(
            f"No se pudo conectar a la base de pruebas ({URL_PRUEBAS}).\n"
            "Levanta el contenedor con:\n"
            "  docker run -d --name la_cosecha_test -e POSTGRES_USER=postgres "
            "-e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=la_cosecha_test -p 5434:5432 postgres:16-alpine\n"
            f"Error original: {error}"
        )
    yield engine_pruebas
    engine_pruebas.dispose()


@pytest.fixture()
def sesion_fabrica(engine):
    """sessionmaker + esquema limpio para cada test."""
    Base.metadata.create_all(bind=engine)
    fabrica = sessionmaker(bind=engine)
    yield fabrica
    with engine.begin() as conn:
        for tabla in reversed(Base.metadata.sorted_tables):
            conn.execute(delete(tabla))


@pytest.fixture()
def db(sesion_fabrica):
    """Sesión directa para arreglos y verificaciones en la base de pruebas."""
    sesion = sesion_fabrica()
    try:
        yield sesion
    finally:
        sesion.close()


@pytest.fixture(autouse=True)
def limpiar_rate_limiter():
    """Resetea el storage del limiter entre tests: los intentos de login de un
    test no cuentan para el límite del siguiente."""
    from app.rate_limit import limiter

    limiter.reset()
    yield
    limiter.reset()


@pytest.fixture()
def cliente(sesion_fabrica):
    """TestClient con `get_db` reemplazado por la sesión de pruebas."""
    def obtener_db_pruebas():
        sesion = sesion_fabrica()
        try:
            yield sesion
        finally:
            sesion.close()

    app.dependency_overrides[get_db] = obtener_db_pruebas
    with TestClient(app) as c:  # con `with` se ejecuta el lifespan (sobre la base de pruebas)
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def crear_usuario(sesion_fabrica):
    """Fábrica de usuarios: crear_usuario(rol='admin'|'vendedor')."""
    def _crear(nombre: str, rol: str = "vendedor", contrasena: str = "clave-1234"):
        from app.schemas.usuario_schema import UsuarioCrear

        sesion = sesion_fabrica()
        try:
            return usuario_service.crear_usuario(
                sesion,
                UsuarioCrear(nombre=nombre, correo=f"{nombre.lower().replace(' ', '.')}@example.com", contrasena=contrasena, rol=rol),
            )
        finally:
            sesion.close()
    return _crear


@pytest.fixture()
def admin(crear_usuario):
    return crear_usuario("Admina Uno", rol="admin")


@pytest.fixture()
def vendedor(crear_usuario):
    return crear_usuario("Vende Dos", rol="vendedor")


@pytest.fixture()
def cabeceras_admin(admin):
    return {"Authorization": f"Bearer {crear_token(admin.id)}"}


@pytest.fixture()
def cabeceras_vendedor(vendedor):
    return {"Authorization": f"Bearer {crear_token(vendedor.id)}"}


@pytest.fixture()
def categoria(db):
    from app.models.categoria_model import Categoria

    cat = Categoria(nombre="Frutas")
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


@pytest.fixture()
def producto(db, categoria):
    from app.models.producto_model import Producto

    prod = Producto(nombre="Manzana", precio=500, stock=10, categoria_id=categoria.id)
    db.add(prod)
    db.commit()
    db.refresh(prod)
    return prod


@pytest.fixture()
def producto2(db, categoria):
    from app.models.producto_model import Producto

    prod = Producto(nombre="Pera", precio=300, stock=5, categoria_id=categoria.id)
    db.add(prod)
    db.commit()
    db.refresh(prod)
    return prod


# --- helpers para Excel ------------------------------------------------------

def construir_xlsx(filas: list[tuple], encabezado: tuple = ("nombre", "precio", "stock", "categoria")) -> bytes:
    """Construye un .xlsx en memoria con el formato que espera /productos/importar."""
    from io import BytesIO

    from openpyxl import Workbook

    libro = Workbook()
    hoja = libro.active
    hoja.append(list(encabezado))
    for fila in filas:
        hoja.append(list(fila))
    buffer = BytesIO()
    libro.save(buffer)
    return buffer.getvalue()
