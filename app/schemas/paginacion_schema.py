"""Esquema genérico de paginación, reutilizado por todos los listados."""

from typing import Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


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
