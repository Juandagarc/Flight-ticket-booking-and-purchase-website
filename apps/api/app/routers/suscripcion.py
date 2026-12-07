"""HU-029 Suscripción a noticias (CU-15, CU-17; RF-29, RF-64 a RF-67).

Noticias (el catálogo) y suscripción (el aviso) son cosas distintas. El aviso se dispara al crear
un vuelo: llega por correo y como notificación dentro de la aplicación.
"""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import requiere_cliente
from app.errores import ErrorNegocio
from app.models import Noticia, Notificacion, Perfil, Suscripcion, Usuario
from app.schemas import BandejaNotificaciones, NotificacionSalida, SuscripcionSalida

router = APIRouter(tags=["Suscripción y notificaciones"])

CAMPOS_PERFIL = (
    "documento",
    "nombres",
    "apellidos",
    "fecha_nacimiento",
    "lugar_nacimiento",
    "direccion_facturacion",
    "genero",
    "correo",
)


def _perfil_completo(db: Session, cliente: Usuario) -> bool:
    perfil = db.scalar(select(Perfil).where(Perfil.usuario_id == cliente.id))
    return perfil is not None and all(getattr(perfil, c) for c in CAMPOS_PERFIL)


def _estado(db: Session, cliente: Usuario) -> SuscripcionSalida:
    s = db.scalar(select(Suscripcion).where(Suscripcion.cliente_id == cliente.id))
    completo = _perfil_completo(db, cliente)
    return SuscripcionSalida(
        activa=bool(s and s.activa),
        fecha_alta=s.fecha_alta if s and s.activa else None,
        puede_suscribirse=completo,
        motivo=None if completo else "Completa tu perfil para suscribirte.",
    )


@router.get("/suscripcion", response_model=SuscripcionSalida)
def ver(cliente: Usuario = Depends(requiere_cliente), db: Session = Depends(get_db)):
    return _estado(db, cliente)


@router.post("/suscripcion", response_model=SuscripcionSalida)
def suscribirse(cliente: Usuario = Depends(requiere_cliente), db: Session = Depends(get_db)):
    if not _perfil_completo(db, cliente):
        raise ErrorNegocio(409, "PERFIL_INCOMPLETO", "Completa tu perfil para suscribirte a las noticias.")
    s = db.scalar(select(Suscripcion).where(Suscripcion.cliente_id == cliente.id))
    if s is None:
        db.add(Suscripcion(cliente_id=cliente.id, fecha_alta=datetime.now(UTC)))
    elif not s.activa:
        s.activa, s.fecha_alta = True, datetime.now(UTC)
    db.commit()
    return _estado(db, cliente)


@router.delete("/suscripcion", response_model=SuscripcionSalida)
def cancelar(cliente: Usuario = Depends(requiere_cliente), db: Session = Depends(get_db)):
    s = db.scalar(select(Suscripcion).where(Suscripcion.cliente_id == cliente.id))
    if s:
        s.activa = False
        db.commit()
    return _estado(db, cliente)


def _notificaciones_del_cliente(cliente: Usuario):
    return (
        select(Notificacion, Noticia)
        .join(Suscripcion, Suscripcion.id == Notificacion.suscripcion_id)
        .join(Noticia, Noticia.id == Notificacion.noticia_id)
        .where(Suscripcion.cliente_id == cliente.id, Notificacion.canal == "APLICACION")
    )


@router.get("/notificaciones", response_model=BandejaNotificaciones)
def bandeja(cliente: Usuario = Depends(requiere_cliente), db: Session = Depends(get_db)):
    filas = db.execute(
        _notificaciones_del_cliente(cliente).order_by(Notificacion.fecha_envio.desc()).limit(50)
    ).all()
    sin_leer = db.scalar(
        select(func.count()).select_from(
            _notificaciones_del_cliente(cliente).where(Notificacion.leida.is_(False)).subquery()
        )
    )
    return BandejaNotificaciones(
        sin_leer=sin_leer,
        notificaciones=[
            NotificacionSalida(
                id=n.id,
                titulo=noticia.titulo,
                tipo=noticia.tipo,
                vuelo_codigo=noticia.vuelo_codigo,
                precio_unitario=noticia.precio_unitario,
                fecha=n.fecha_envio or noticia.fecha_publicacion,
                leida=n.leida,
            )
            for n, noticia in filas
        ],
    )


@router.post("/notificaciones/leidas", response_model=BandejaNotificaciones)
def marcar_leidas(
    ids: list[uuid.UUID] | None = None,
    cliente: Usuario = Depends(requiere_cliente),
    db: Session = Depends(get_db),
):
    """Marca como leídas las notificaciones indicadas, o todas si no se indica ninguna."""
    propias = (
        select(Notificacion.id)
        .join(Suscripcion, Suscripcion.id == Notificacion.suscripcion_id)
        .where(Suscripcion.cliente_id == cliente.id)
    )
    consulta = update(Notificacion).where(Notificacion.id.in_(propias)).values(leida=True)
    if ids:
        consulta = consulta.where(Notificacion.id.in_(ids))
    db.execute(consulta.execution_options(synchronize_session=False))
    db.commit()
    return bandeja(cliente, db)
