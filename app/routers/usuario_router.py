from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.config.database import SesionDB
from app.schemas.paginacion_schema import Pagina
from app.schemas.usuario_schema import UsuarioCrear, UsuarioRespuesta
from app.seguridad.dependencias import exigir_admin
from app.services import usuario_service

router = APIRouter(prefix="/usuarios", tags=["Usuarios"], dependencies=[Depends(exigir_admin)])


@router.get("/", response_model=Pagina[UsuarioRespuesta])
def listar(
    db: SesionDB,
    skip: Annotated[int, Query(ge=0, description="Registros a omitir desde el inicio")] = 0,
    limit: Annotated[int, Query(ge=1, le=100, description="Máximo de registros por página")] = 50,
):
    total, usuarios = usuario_service.listar_usuarios(db, skip=skip, limit=limit)
    return Pagina(total=total, skip=skip, limit=limit, items=usuarios)


@router.post("/", response_model=UsuarioRespuesta, status_code=status.HTTP_201_CREATED)
def crear(datos: UsuarioCrear, db: SesionDB):
    if usuario_service.buscar_por_correo(db, datos.correo) is not None:
        raise HTTPException(status_code=409, detail="Ya existe un usuario con ese correo")
    return usuario_service.crear_usuario(db, datos)