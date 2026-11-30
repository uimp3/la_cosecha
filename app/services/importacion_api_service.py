"""Importación de productos de mayoreo desde la API pública de DistriOfertas.

Replica la arquitectura de `importacion_service.py` (Excel): el service concentra
la lógica, valida todo antes de guardar y responde con un resumen. Diferencias:

- La fuente es HTTP paginado (`?limit=100&page=N`), no un archivo.
- La estrategia es **upsert sin borrado**: inserta nuevos (dedupe por nombre
  normalizado) y actualiza precio y categoría de los existentes. Nunca elimina:
  el historial de ventas referencia productos.
- Errores: caída/timeout del proveedor → `ErrorProveedor` (502); respuesta con
  formato inesperado → `DatosInvalidos` (422). Nada silencioso: o se importa
  todo lo válido, o no se guarda nada (igual que la importación por Excel).

Véase docs/adr/0006-importacion-desde-distriofertas.md para las decisiones.
"""

import logging
import re
import unicodedata

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config.settings import settings
from app.errores import DatosInvalidos, ErrorProveedor
from app.models.categoria_model import Categoria
from app.models.producto_model import Producto
from app.schemas.importacion_api_schema import ImportarApiPeticion, ResultadoImportacionApi

logger = logging.getLogger("la_cosecha")

LIMITE_POR_PAGINA = 100
SIN_CATEGORIZAR = "Sin categorizar"

# Mapeo de códigos de categoría de DistriOfertas (2 letras) a nuestras categorías.
# Los códigos que no estén aquí caen en SIN_CATEGORIZAR. Es un dict en código (y no
# una tabla en BD) porque es pequeño, estable y versionado con el código; el ADR
# 0006 justifica la decisión.
MAPA_CATEGORIAS: dict[str, str] = {
    "AG": "Abarrotes",
    "AS": "Aseo",
    "CH": "Dulces",
    "GR": "Granos",
}

# La marca llega como primera palabra entre comillas: "AROMA" CHOCOLATE ...
MARCA_AL_INICIO = re.compile(r'^"([^"]+)"\s*')
# Lo accesorio llega al final después de un asterisco: ... TRADICIONAL.*500GRS CJ*50
ADORNOS_AL_FINAL = re.compile(r"\*.*$", re.DOTALL)


def _normalizar(texto) -> str:
    sin_tildes = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return sin_tildes.strip().lower()


def _limpiar_nombre(sucio: str) -> tuple[str, str | None]:
    """Separa la marca del nombre y quita fichas de empaque.

    `"AROMA" CHOCOLATE TRADICIONAL.*500GRS CJ*50` → ("Chocolate Tradicional", "AROMA").
    """
    marca = None
    nombre = sucio.strip()
    if coincidencia := MARCA_AL_INICIO.match(nombre):
        marca = coincidencia.group(1).strip()
        nombre = nombre[coincidencia.end():]
    nombre = ADORNOS_AL_FINAL.sub("", nombre).strip().strip(".").strip()
    if not nombre and marca:
        nombre = marca
        marca = None
    # Título sin romper tokens con números: "ARROZ 500G" → "Arroz 500G".
    nombre = " ".join(
        token if any(c.isdigit() for c in token) else token.capitalize() for token in nombre.split()
    )
    return nombre[:80], marca


def _nombre_publico(nombre: str, marca: str | None) -> str:
    """El modelo Producto no tiene columna de marca (ADR 0006): se antepone al nombre."""
    if marca:
        return f"{marca} {nombre}"[:80]
    return nombre


def _crear_cliente() -> httpx.Client:
    """Punto de inyección para los tests: sustituido por un cliente con MockTransport."""
    return httpx.Client(base_url=settings.distriofertas_url, timeout=settings.distriofertas_timeout_segundos)


def _pedir_pagina(cliente: httpx.Client, page: int, q: str | None) -> dict:
    try:
        respuesta = cliente.get("/productos", params={"limit": LIMITE_POR_PAGINA, "page": page, **({"q": q} if q else {})})
    except httpx.TimeoutException as error:
        raise ErrorProveedor(
            "DistriOfertas no respondió a tiempo. Reintenta en unos minutos"
        ) from error
    except httpx.TransportError as error:
        raise ErrorProveedor("No se pudo conectar con DistriOfertas") from error
    if respuesta.status_code != 200:
        raise ErrorProveedor(f"DistriOfertas respondió con código {respuesta.status_code}")
    try:
        cuerpo = respuesta.json()
    except ValueError as error:
        raise DatosInvalidos("DistriOfertas no devolvió un JSON válido. No se importó nada") from error
    if not isinstance(cuerpo, dict) or not isinstance(cuerpo.get("data"), list):
        raise DatosInvalidos("La respuesta de DistriOfertas no trae la lista 'data' esperada. No se importó nada")
    return cuerpo


def _validar_items(filas: list[dict]) -> list[dict]:
    """Valida los campos críticos de cada producto. Si algo falta o sobra, falla 422.

    Nunca se descarta en silencio: el mensaje dice cuántos y por qué.
    """
    validos: list[dict] = []
    problemas: list[str] = []
    for numero, fila in enumerate(filas, start=1):
        if not isinstance(fila, dict):
            problemas.append(f"producto {numero}: no es un objeto")
            continue
        nombre_sucio = fila.get("name")
        precio = fila.get("price")
        if not isinstance(nombre_sucio, str) or not nombre_sucio.strip():
            problemas.append(f"producto {numero}: sin 'name'")
            continue
        if not isinstance(precio, int) or precio <= 0:
            problemas.append(f"producto {numero} ('{nombre_sucio}'): 'price' inválido ({precio!r})")
            continue
        stock = fila.get("stock")
        codigo_categoria = fila.get("category")
        validos.append(
            {
                "nombre_sucio": nombre_sucio,
                "precio": precio,
                "stock": max(int(stock), 0) if isinstance(stock, int) and stock > 0 else 0,
                "categoria": MAPA_CATEGORIAS.get(
                    codigo_categoria if isinstance(codigo_categoria, str) else "", SIN_CATEGORIZAR
                ),
            }
        )
    if problemas:
        raise DatosInvalidos(
            f"La respuesta de DistriOfertas trajo {len(problemas)} producto(s) inválido(s). "
            "No se importó nada",
            problemas,
        )
    return validos


def _obtener_categorias(db: Session) -> dict[str, Categoria]:
    categorias = {_normalizar(c.nombre): c for c in db.scalars(select(Categoria))}
    if SIN_CATEGORIZAR.lower() not in categorias:
        categorias[_normalizar(SIN_CATEGORIZAR)] = _crear_categoria(db, SIN_CATEGORIZAR, categorias)
    return categorias


def _crear_categoria(db: Session, nombre: str, categorias: dict[str, Categoria]) -> Categoria:
    categoria = Categoria(nombre=nombre)
    db.add(categoria)
    categorias[_normalizar(nombre)] = categoria
    return categoria


def _upsert(db: Session, items: list[dict]) -> ResultadoImportacionApi:
    categorias = _obtener_categorias(db)
    por_clave: dict[str, Producto] = {_normalizar(p.nombre): p for p in db.scalars(select(Producto))}
    creados = 0
    actualizados = 0
    for item in items:
        nombre, marca = _limpiar_nombre(item["nombre_sucio"])
        nombre_publico = _nombre_publico(nombre, marca)
        clave = _normalizar(nombre_publico)
        categoria = categorias.get(_normalizar(item["categoria"]))
        if categoria is None:
            categoria = _crear_categoria(db, item["categoria"], categorias)
        producto = por_clave.get(clave)
        if producto is None:
            producto = Producto(nombre=nombre_publico, precio=item["precio"], stock=item["stock"], categoria=categoria)
            db.add(producto)
            creados += 1
        else:
            # Actualizar solo completar precio y categoría: el stock local (y el historial
            # de ventas) manda sobre el del proveedor. El precio nuevo afecta solo a ventas
            # nuevas: las ventas congelan el precio en el momento de la transacción.
            producto.precio = item["precio"]
            producto.categoria = categoria
            actualizados += 1
        por_clave[clave] = producto
    db.commit()
    return ResultadoImportacionApi(
        creados=creados,
        actualizados=actualizados,
        descartados=0,
        total_recibidos=len(items),
    )


def importar_de_api(db: Session, datos: ImportarApiPeticion) -> ResultadoImportacionApi:
    """Recorre la API de DistriOfertas (todo el catálogo o por término de búsqueda)
    y hace upsert contra el catálogo local."""
    cliente = _crear_cliente()
    try:
        recibidos: list[dict] = []
        page = 1
        while True:
            cuerpo = _pedir_pagina(cliente, page, datos.q if datos.modo == "busqueda" else None)
            recibidos.extend(cuerpo["data"])
            meta = cuerpo.get("meta")
            if not isinstance(meta, dict) or not isinstance(meta.get("pages"), int) or meta["pages"] < page:
                break
            page += 1
    finally:
        cliente.close()
    validos = _validar_items(recibidos)
    if not validos:
        raise DatosInvalidos("DistriOfertas no devolvió productos para importar")
    logger.info("Importación DistriOfertas: %s producto(s) recibidos", len(validos))
    return _upsert(db, validos)
