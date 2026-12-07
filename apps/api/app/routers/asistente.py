"""HU-032 Recomendaciones de vuelos (CU-42) y HU-033 Chatbot del portal (CU-44)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import requiere_cliente, reservas_al_dia, usuario_opcional
from app.models import Usuario
from app.routers.vuelos import _salidas
from app.schemas import (
    AccionChatbot,
    ChatbotEntrada,
    ChatbotSalida,
    MensajeChatbotSalida,
    RecomendacionSalida,
    VueloChatbot,
)
from app.services import chatbot, recomendador

router = APIRouter(tags=["Recomendaciones y chatbot"], dependencies=[Depends(reservas_al_dia)])


@router.get("/recomendaciones", response_model=list[RecomendacionSalida])
def recomendaciones(cliente: Usuario = Depends(requiere_cliente), db: Session = Depends(get_db)):
    sugerencias = recomendador.recomendar(db, cliente)
    db.commit()
    salidas = {s.codigo: s for s in _salidas(db, [x.vuelo for x in sugerencias])}
    return [
        RecomendacionSalida(vuelo=salidas[s.vuelo.codigo], motivo=s.motivo, puntaje=round(s.puntaje, 2))
        for s in sugerencias
    ]


def _salida(conv, mensajes, ultima: chatbot.Respuesta | None = None) -> ChatbotSalida:
    salida = [MensajeChatbotSalida(emisor=m.emisor, texto=m.texto, fecha=m.fecha) for m in mensajes]
    if ultima and salida:
        salida[-1].acciones = [AccionChatbot(**vars(a)) for a in ultima.acciones]
        salida[-1].vuelos = [VueloChatbot(**vars(v)) for v in ultima.vuelos]
    return ChatbotSalida(contexto=conv.contexto, mensajes=salida)


@router.get("/chatbot", response_model=ChatbotSalida)
def ver_conversacion(
    sesion_id: str = Query(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$"),
    usuario: Usuario | None = Depends(usuario_opcional),
    db: Session = Depends(get_db),
):
    conv = chatbot.conversacion(db, usuario, sesion_id)
    db.commit()
    return _salida(conv, chatbot.historial(db, conv))


@router.post("/chatbot", response_model=ChatbotSalida)
def conversar(
    datos: ChatbotEntrada, usuario: Usuario | None = Depends(usuario_opcional), db: Session = Depends(get_db)
):
    conv, respuesta = chatbot.conversar(db, usuario, datos.sesion_id, datos.texto)
    db.commit()
    return _salida(conv, chatbot.historial(db, conv), respuesta)
