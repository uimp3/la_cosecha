from typing import Literal

from pydantic import BaseModel, Field, model_validator


class ImportarApiPeticion(BaseModel):
    """Cuerpo de POST /productos/importar-api.

    - `modo="completo"`: recorre todas las páginas del catálogo de DistriOfertas.
    - `modo="busqueda"`: importa solo los productos que calzan con `q`.
    """

    modo: Literal["completo", "busqueda"] = "completo"
    q: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def q_requerido_en_busqueda(self):
        if self.modo == "busqueda" and not (self.q and self.q.strip()):
            raise ValueError("El modo 'busqueda' requiere el término de búsqueda 'q'")
        return self


class ResultadoImportacionApi(BaseModel):
    """Resumen de una importación desde la API de DistriOfertas."""

    creados: int
    actualizados: int
    descartados: int
    total_recibidos: int
