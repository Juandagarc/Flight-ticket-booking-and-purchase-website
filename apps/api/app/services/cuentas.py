"""Unicidad de cuentas: el usuario no distingue mayúsculas y un correo pertenece a una sola cuenta."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.errores import ErrorNegocio
from app.models import Perfil, Usuario


def usuario_existente(db: Session, nombre_usuario: str) -> Usuario | None:
    return db.scalars(
        select(Usuario).where(func.lower(Usuario.nombre_usuario) == nombre_usuario.lower()).limit(1)
    ).first()


def correo_libre(db: Session, correo: str, excepto: uuid.UUID | None = None) -> None:
    consulta = select(Perfil.usuario_id).where(func.lower(Perfil.correo) == correo.lower())
    if excepto is not None:
        consulta = consulta.where(Perfil.usuario_id != excepto)
    if db.scalars(consulta.limit(1)).first() is not None:
        raise ErrorNegocio(409, "CORREO_EN_USO", "Ese correo ya está registrado en otra cuenta.", "correo")
