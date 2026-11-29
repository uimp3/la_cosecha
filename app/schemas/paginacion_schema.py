"""Esquema y dependencia genérica de paginación, reutilizados por todos los listados."""

from typing import Annotated, Generic, TypeVar

from fastapi import Depends, Query
from pydantic import BaseModel, Field

T = TypeVar("T")

DESCRIPCION_SKIP = "Registros a omitir desde el inicio"
DESCRIPCION_LIMIT = "Máximo de registros por página"
LIMIT_MAXIMO = 100  # cota anti-scraping/DoS: ninguna pantalla de la tienda necesita más
LIMIT_DEFECTO = 50


def _pagina_params(
    skip: Annotated[int, Query(ge=0, description=DESCRIPCION_SKIP)] = 0,
    limit: Annotated[int, Query(ge=1, le=LIMIT_MAXIMO, description=DESCRIPCION_LIMIT)] = LIMIT_DEFECTO,
) -> tuple[int, int]:
    """Dependencia compartida por los 4 listados: valida `skip` y `limit` una sola vez."""
    return skip, limit


PaginaParams = Annotated[tuple[int, int], Depends(_pagina_params)]


class Pagina(BaseModel, Generic[T]):
    """Sobre un listado: hasta `limit` registros desde `skip`, con el `total` sin paginar.

    Con `Generic[T]` OpenAPI muestra la respuesta ya especializada
    (p. ej. `Pagina[ProductoRespuesta]`) en cada endpoint, sin repetir código.
    """

    total: int = Field(
        ge=0,
        description="Número total de registros que cumplen el filtro, sin aplicar la paginación",
    )
    skip: int = Field(ge=0, description="Registros omitidos desde el inicio")
    limit: int = Field(ge=1, description="Máximo de registros que trae esta página")
    items: list[T] = Field(description="Registros de esta página")


def armar_pagina(total: int, skip: int, limit: int, items: list[T]) -> Pagina[T]:
    return Pagina(total=total, skip=skip, limit=limit, items=items)
