from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.categoria_model import Categoria
from app.schemas.categoria_schema import CategoriaCrear


def listar_categorias(db: Session, skip: int = 0, limit: int = 50) -> tuple[int, list[Categoria]]:
    total = db.scalar(select(func.count()).select_from(Categoria))
    items = db.scalars(select(Categoria).order_by(Categoria.id).offset(skip).limit(limit)).all()
    return total, list(items)


def buscar_categoria(db: Session, categoria_id: int):
    return db.get(Categoria, categoria_id)


def buscar_por_nombre(db: Session, nombre: str):
    return db.scalar(select(Categoria).where(Categoria.nombre == nombre))


def crear_categoria(db: Session, datos: CategoriaCrear):
    nueva = Categoria(nombre=datos.nombre)
    db.add(nueva)
    db.commit()
    db.refresh(nueva)
    return nueva


def actualizar_categoria(db: Session, categoria: Categoria, datos: CategoriaCrear):
    categoria.nombre = datos.nombre
    db.commit()
    db.refresh(categoria)
    return categoria


def eliminar_categoria(db: Session, categoria: Categoria):
    db.delete(categoria)
    db.commit()