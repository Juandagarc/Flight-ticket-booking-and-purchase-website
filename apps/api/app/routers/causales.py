"""HU-025 Gestión de causales de fuerza mayor (CU-12). Las causales son parametrizables (RF-50)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import requiere_administrador
from app.errores import ErrorNegocio
from app.models import CancelacionVuelo, CausalFuerzaMayor, Usuario
from app.schemas import CausalEdicion, CausalNueva, CausalSalida

router = APIRouter(prefix="/causales", tags=["Causales de fuerza mayor"])


def _usos(db: Session) -> dict[int, int]:
    return dict(
        db.execute(
            select(CancelacionVuelo.causal_id, func.count())
            .where(CancelacionVuelo.causal_id.is_not(None))
            .group_by(CancelacionVuelo.causal_id)
        ).all()
    )


def _salida(causal: CausalFuerzaMayor, usos: dict[int, int]) -> CausalSalida:
    s = CausalSalida.model_validate(causal)
    s.usos = usos.get(causal.id, 0)
    return s


def _nombre_libre(db: Session, nombre: str, excepto: int | None = None) -> None:
    consulta = select(CausalFuerzaMayor).where(func.lower(CausalFuerzaMayor.nombre) == nombre.lower())
    if excepto is not None:
        consulta = consulta.where(CausalFuerzaMayor.id != excepto)
    if db.scalar(consulta):
        raise ErrorNegocio(409, "CAUSAL_REPETIDA", "Ya existe una causal con ese nombre.", "nombre")


@router.get("", response_model=list[CausalSalida])
def listar(
    activas: bool = False, _: Usuario = Depends(requiere_administrador), db: Session = Depends(get_db)
):
    consulta = select(CausalFuerzaMayor).order_by(CausalFuerzaMayor.nombre)
    if activas:
        consulta = consulta.where(CausalFuerzaMayor.activa.is_(True))
    usos = _usos(db)
    return [_salida(c, usos) for c in db.scalars(consulta)]


@router.post("", response_model=CausalSalida, status_code=status.HTTP_201_CREATED)
def crear(datos: CausalNueva, _: Usuario = Depends(requiere_administrador), db: Session = Depends(get_db)):
    _nombre_libre(db, datos.nombre)
    causal = CausalFuerzaMayor(nombre=datos.nombre, descripcion=datos.descripcion or None)
    db.add(causal)
    db.commit()
    db.refresh(causal)
    return _salida(causal, {})


@router.put("/{causal_id}", response_model=CausalSalida)
def editar(
    causal_id: Annotated[int, Path(ge=1, le=32767)],
    datos: CausalEdicion,
    _: Usuario = Depends(requiere_administrador),
    db: Session = Depends(get_db),
):
    """Edita, activa o desactiva. Una causal desactivada deja de ofrecerse, pero las
    cancelaciones ya registradas la conservan."""
    causal = db.get(CausalFuerzaMayor, causal_id)
    if causal is None:
        raise ErrorNegocio(404, "CAUSAL_NO_ENCONTRADA", "La causal no existe.")
    cambios = datos.model_dump(exclude_unset=True)
    if cambios.get("nombre"):
        _nombre_libre(db, cambios["nombre"], excepto=causal.id)
        causal.nombre = cambios["nombre"]
    if "descripcion" in cambios:
        causal.descripcion = cambios["descripcion"] or None
    if cambios.get("activa") is not None:
        causal.activa = cambios["activa"]
    db.commit()
    return _salida(causal, _usos(db))
