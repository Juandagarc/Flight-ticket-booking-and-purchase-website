"""HU-030 Mensajes a la administración (CU-18) y HU-031 Respuesta de mensajes (CU-19).

Mensajería por conversación, con respuesta diferida e historial (RF-36). El cliente ve sus
conversaciones; cualquier administrador ve la bandeja de todas y puede responder.
"""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import requiere_cliente, requiere_rol
from app.errores import ErrorNegocio
from app.models import Conversacion, Mensaje, Perfil, Rol, Usuario
from app.schemas import (
    ConversacionDetalle,
    ConversacionNueva,
    ConversacionResumen,
    MensajeNuevo,
    MensajeSalida,
)

router = APIRouter(prefix="/conversaciones", tags=["Mensajería"])
cliente_o_admin = requiere_rol(Rol.CLIENTE, Rol.ADMINISTRADOR)


def _nombres(db: Session, ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    nombres = {u.id: u.nombre_usuario for u in db.scalars(select(Usuario).where(Usuario.id.in_(ids)))}
    for p in db.scalars(select(Perfil).where(Perfil.usuario_id.in_(ids))):
        nombres[p.usuario_id] = f"{p.nombres} {p.apellidos}"
    return nombres


def _resumen(c: Conversacion, nombres: dict, lector: Usuario) -> ConversacionResumen:
    ultimo = c.mensajes[-1]
    return ConversacionResumen(
        id=c.id,
        asunto=c.asunto,
        cliente=nombres.get(c.cliente_id, ""),
        fecha_inicio=c.fecha_inicio,
        ultimo_mensaje=ultimo.texto[:140],
        fecha_ultimo=ultimo.fecha,
        sin_responder=ultimo.autor_id == c.cliente_id,
        sin_leer=sum(
            1
            for m in c.mensajes
            if not m.leido
            and m.autor_id != lector.id
            and (lector.rol == Rol.CLIENTE) != (m.autor_id == c.cliente_id)
        ),
    )


def _detalle(db: Session, c: Conversacion, lector: Usuario) -> ConversacionDetalle:
    nombres = _nombres(db, {c.cliente_id} | {m.autor_id for m in c.mensajes})
    return ConversacionDetalle(
        **_resumen(c, nombres, lector).model_dump(),
        mensajes=[
            MensajeSalida(
                id=m.id,
                texto=m.texto,
                fecha=m.fecha,
                autor="Administración" if m.autor_id != c.cliente_id else nombres.get(m.autor_id, ""),
                de_administracion=m.autor_id != c.cliente_id,
                leido=m.leido,
            )
            for m in c.mensajes
        ],
    )


def _conversacion(db: Session, usuario: Usuario, conversacion_id: uuid.UUID) -> Conversacion:
    c = db.get(Conversacion, conversacion_id)
    if c is None or (usuario.rol == Rol.CLIENTE and c.cliente_id != usuario.id):
        raise ErrorNegocio(404, "CONVERSACION_NO_ENCONTRADA", "La conversación no existe.")
    return c


def _texto(texto: str) -> str:
    if not texto.strip():
        raise ErrorNegocio(422, "MENSAJE_VACIO", "Escribe el mensaje.", "texto")
    return texto.strip()


@router.get("", response_model=list[ConversacionResumen])
def listar(
    solo_sin_responder: bool = False,
    usuario: Usuario = Depends(cliente_o_admin),
    db: Session = Depends(get_db),
):
    consulta = select(Conversacion)
    if usuario.rol == Rol.CLIENTE:
        consulta = consulta.where(Conversacion.cliente_id == usuario.id)
    conversaciones = [c for c in db.scalars(consulta) if c.mensajes]
    nombres = _nombres(db, {c.cliente_id for c in conversaciones})
    resumenes = [_resumen(c, nombres, usuario) for c in conversaciones]
    if solo_sin_responder:
        resumenes = [r for r in resumenes if r.sin_responder]
    # La administración ve primero lo que falta por responder.
    return sorted(
        resumenes,
        key=lambda r: (
            not r.sin_responder if usuario.rol != Rol.CLIENTE else False,
            -r.fecha_ultimo.timestamp(),
        ),
    )


@router.post("", response_model=ConversacionDetalle, status_code=status.HTTP_201_CREATED)
def escribir(
    datos: ConversacionNueva, cliente: Usuario = Depends(requiere_cliente), db: Session = Depends(get_db)
):
    ahora = datetime.now(UTC)
    c = Conversacion(cliente_id=cliente.id, asunto=datos.asunto, fecha_inicio=ahora)
    c.mensajes.append(Mensaje(autor_id=cliente.id, texto=_texto(datos.texto), fecha=ahora))
    db.add(c)
    db.commit()
    db.refresh(c)
    return _detalle(db, c, cliente)


@router.get("/{conversacion_id}", response_model=ConversacionDetalle)
def ver(
    conversacion_id: uuid.UUID, usuario: Usuario = Depends(cliente_o_admin), db: Session = Depends(get_db)
):
    """Abrir la conversación marca como leídos los mensajes de la otra parte."""
    c = _conversacion(db, usuario, conversacion_id)
    detalle = _detalle(db, c, usuario)
    de_la_otra_parte = (
        Mensaje.autor_id != c.cliente_id if usuario.rol == Rol.CLIENTE else Mensaje.autor_id == c.cliente_id
    )
    db.execute(
        update(Mensaje)
        .where(Mensaje.conversacion_id == c.id, de_la_otra_parte, Mensaje.leido.is_(False))
        .values(leido=True)
        .execution_options(synchronize_session=False)
    )
    db.commit()
    return detalle


@router.post(
    "/{conversacion_id}/mensajes", response_model=ConversacionDetalle, status_code=status.HTTP_201_CREATED
)
def responder(
    conversacion_id: uuid.UUID,
    datos: MensajeNuevo,
    usuario: Usuario = Depends(cliente_o_admin),
    db: Session = Depends(get_db),
):
    c = _conversacion(db, usuario, conversacion_id)
    if usuario.rol == Rol.ADMINISTRADOR and c.administrador_id is None:
        c.administrador_id = usuario.id
    c.mensajes.append(Mensaje(autor_id=usuario.id, texto=_texto(datos.texto), fecha=datetime.now(UTC)))
    db.commit()
    db.refresh(c)
    return _detalle(db, c, usuario)
