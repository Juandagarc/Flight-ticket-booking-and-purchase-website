"""HU-019 Check-in rápido (CU-38), HU-020 Check-in de la compra (CU-39) y HU-021 Cambio de silla (CU-41).

Un tiquete admite check-in y cambio de silla cuando su compra está pagada, no tiene una decisión
pendiente por un vuelo cancelado y el vuelo está programado y aún no sale. La silla se cambia una
sola vez, dentro de la misma clase y antes del check-in (RF-45, RF-74).
"""

import logging
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from fpdf import FPDF
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errores import ErrorNegocio
from app.models import (
    AfectacionVuelo,
    CambioSilla,
    Checkin,
    EstadoReserva,
    Pasabordo,
    Perfil,
    Reserva,
    Silla,
    Tiquete,
    Usuario,
    Vuelo,
)
from app.services.correo import Correo, obtener_enviador
from app.services.vuelos import salida_local

log = logging.getLogger("checkin")
NOMBRE_CLASE = {"PRIMERA": "Primera", "ECONOMICA": "Económica"}


def _normal(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(sin_tildes.lower().split())


def apellido_coincide(dado: str, apellidos: str) -> bool:
    """Acepta los apellidos completos o solo el primero, sin importar tildes ni mayúsculas."""
    dado, apellidos = _normal(dado), _normal(apellidos)
    return bool(dado) and (dado == apellidos or dado == apellidos.split()[0])


def _pendiente_por_cancelacion(db: Session, reserva_codigo: str) -> bool:
    return (
        db.scalar(
            select(AfectacionVuelo.id).where(
                AfectacionVuelo.reserva_codigo == reserva_codigo, AfectacionVuelo.decision == "PENDIENTE"
            )
        )
        is not None
    )


def motivo_no_disponible(db: Session, tiquete: Tiquete, momento: datetime | None = None) -> str | None:
    """Por qué un tiquete no admite check-in ni cambio de silla; None si sí los admite."""
    momento = momento or datetime.now(UTC)
    if tiquete.estado == "CANCELADO" or tiquete.reserva.estado != EstadoReserva.PAGADA:
        return "El tiquete no corresponde a una compra pagada."
    if _pendiente_por_cancelacion(db, tiquete.reserva_codigo) or tiquete.vuelo.estado == "CANCELADO":
        return "El vuelo fue cancelado."
    if tiquete.vuelo.estado != "PROGRAMADO" or tiquete.vuelo.fecha_hora_salida <= momento:
        return "El vuelo ya salió."
    return None


# --- Acceso sin sesión (check-in rápido) -----------------------------------------------


@dataclass
class AccesoRapido:
    apellido: str
    codigo: str | None = None
    documento: str | None = None

    @property
    def modalidad(self) -> str:
        return "RAPIDA_CODIGO" if self.codigo else "RAPIDA_DOCUMENTO"


def tiquetes_por_acceso(db: Session, acceso: AccesoRapido) -> list[Tiquete]:
    """Tiquetes pagados del viajero, por código de reserva o por documento, con su apellido."""
    consulta = (
        select(Tiquete)
        .join(Reserva, Reserva.codigo == Tiquete.reserva_codigo)
        .join(Vuelo, Vuelo.codigo == Tiquete.vuelo_codigo)
        .where(Tiquete.estado != "CANCELADO", Reserva.estado == EstadoReserva.PAGADA)
        .order_by(Vuelo.fecha_hora_salida)
    )
    if acceso.codigo:
        consulta = consulta.where(Tiquete.reserva_codigo == acceso.codigo.strip().upper())
        if acceso.documento:
            consulta = consulta.where(Tiquete.pasajero_documento == acceso.documento.strip())
    elif acceso.documento:
        consulta = consulta.where(
            Tiquete.pasajero_documento == acceso.documento.strip(),
            Vuelo.fecha_hora_salida > datetime.now(UTC),
        )
    else:
        raise ErrorNegocio(422, "ACCESO_INCOMPLETO", "Escribe el código de reserva o el documento.", "codigo")
    tiquetes = [
        t for t in db.scalars(consulta).unique() if apellido_coincide(acceso.apellido, t.pasajero.apellidos)
    ]
    if not tiquetes:
        raise ErrorNegocio(
            404,
            "TIQUETE_NO_ENCONTRADO",
            "No encontramos tiquetes con esos datos. Revisa el código o el documento y el apellido.",
        )
    return tiquetes


def tiquete_por_acceso(db: Session, acceso: AccesoRapido, tiquete_id: uuid.UUID) -> Tiquete:
    for t in tiquetes_por_acceso(db, acceso):
        if t.id == tiquete_id:
            return t
    raise ErrorNegocio(404, "TIQUETE_NO_ENCONTRADO", "El tiquete no corresponde a esos datos.")


def tiquete_del_cliente(db: Session, cliente: Usuario, codigo: str, tiquete_id: uuid.UUID) -> Tiquete:
    t = db.get(Tiquete, tiquete_id)
    if t is None or t.reserva_codigo != codigo.upper() or t.reserva.cliente_id != cliente.id:
        raise ErrorNegocio(404, "TIQUETE_NO_ENCONTRADO", "El tiquete no existe.")
    return t


# --- Check-in y pasabordo --------------------------------------------------------------


def _texto_pdf(s: str) -> str:
    """Las fuentes base del PDF usan Latin-1: se reemplaza lo que no cabe."""
    return s.replace("–", "-").replace("·", "-").encode("latin-1", "replace").decode("latin-1")


def pasabordo_pdf(tiquete: Tiquete, silla: Silla, checkin: Checkin) -> bytes:
    v, p = tiquete.vuelo, tiquete.pasajero
    pdf = FPDF(orientation="L", format=(148, 210))  # A5 horizontal
    pdf.set_auto_page_break(False)
    pdf.add_page()
    pdf.set_fill_color(29, 78, 216)
    pdf.rect(0, 0, 210, 22, "F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 18)
    pdf.set_xy(10, 6)
    pdf.cell(0, 10, "Flight  -  Pasabordo")
    pdf.set_text_color(20, 20, 20)

    def campo(x: float, y: float, etiqueta: str, valor: str, tam: int = 13) -> None:
        pdf.set_xy(x, y)
        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(100, 100, 100)
        pdf.cell(0, 4, _texto_pdf(etiqueta.upper()))
        pdf.set_xy(x, y + 4.5)
        pdf.set_font("Helvetica", "B", tam)
        pdf.set_text_color(20, 20, 20)
        pdf.cell(0, 7, _texto_pdf(valor))

    campo(10, 30, "Pasajero", f"{p.nombres} {p.apellidos}", 15)
    campo(10, 46, "Documento", p.documento)
    campo(70, 46, "Código de reserva", tiquete.reserva_codigo)
    campo(130, 46, "Vuelo", v.codigo)
    campo(10, 62, "Origen", f"{v.ciudad_origen.nombre} ({v.origen})", 15)
    campo(110, 62, "Destino", f"{v.ciudad_destino.nombre} ({v.destino})", 15)
    campo(10, 80, "Salida (hora local)", f"{salida_local(v):%d/%m/%Y %H:%M}")
    campo(70, 80, "Llegada (hora local)", f"{v.llegada_local:%d/%m/%Y %H:%M}")
    campo(10, 96, "Silla", f"{tiquete.silla_numero} ({silla.fila}{silla.columna})", 22)
    campo(70, 96, "Clase", NOMBRE_CLASE[tiquete.clase])
    campo(130, 96, "Ubicación", silla.posicion.capitalize())
    pdf.set_xy(10, 128)
    pdf.set_font("Helvetica", "", 8)
    pdf.set_text_color(100, 100, 100)
    pdf.cell(
        0,
        4,
        _texto_pdf(
            f"Check-in realizado el {checkin.fecha.astimezone(ZoneInfo(v.ciudad_origen.zona_horaria)):%d/%m/%Y %H:%M}. Preséntate en la puerta de embarque con tu documento."
        ),
    )
    return bytes(pdf.output())


def _silla(db: Session, tiquete: Tiquete) -> Silla:
    return db.get(Silla, (tiquete.tipo_vuelo, tiquete.silla_numero))


def _hacer_checkin(db: Session, tiquete: Tiquete, modalidad: str, realizado_por: uuid.UUID | None) -> Checkin:
    motivo = motivo_no_disponible(db, tiquete)
    if motivo:
        raise ErrorNegocio(409, "CHECKIN_NO_DISPONIBLE", f"No se puede hacer el check-in: {motivo.lower()}")
    if tiquete.estado == "CON_CHECKIN":
        raise ErrorNegocio(409, "CHECKIN_REALIZADO", "Este viajero ya hizo el check-in.")
    checkin = Checkin(
        tiquete_id=tiquete.id, modalidad=modalidad, realizado_por=realizado_por, fecha=datetime.now(UTC)
    )
    db.add(checkin)
    tiquete.estado = "CON_CHECKIN"
    db.flush()
    pdf = pasabordo_pdf(tiquete, _silla(db, tiquete), checkin)
    db.add(
        Pasabordo(
            checkin_id=checkin.id,
            archivo_url=f"/pasabordos/{tiquete.id}.pdf",
            correo_destino=tiquete.pasajero.correo,
            fecha_emision=checkin.fecha,
        )
    )
    try:
        obtener_enviador().enviar(
            Correo(
                para=tiquete.pasajero.correo,
                asunto=f"Tu pasabordo · vuelo {tiquete.vuelo_codigo}",
                cuerpo=(
                    f"Hola {tiquete.pasajero.nombres},\n\nTu check-in del vuelo {tiquete.vuelo_codigo} quedó "
                    f"confirmado. Silla {tiquete.silla_numero}. Adjuntamos tu pasabordo.\n"
                ),
                adjuntos=[(f"pasabordo-{tiquete.vuelo_codigo}-{tiquete.pasajero_documento}.pdf", pdf)],
            )
        )
    except Exception:  # noqa: BLE001 — el check-in queda hecho aunque el correo falle
        log.exception("No se pudo enviar el pasabordo a %s", tiquete.pasajero.correo)
    return checkin


def checkin_rapido(db: Session, acceso: AccesoRapido, tiquete_id: uuid.UUID) -> Tiquete:
    tiquete = tiquete_por_acceso(db, acceso, tiquete_id)
    _hacer_checkin(db, tiquete, acceso.modalidad, None)
    return tiquete


def _actualizar_desde_perfil(db: Session, tiquete: Tiquete) -> None:
    """RF-41: si el viajero es usuario registrado, sus datos se completan con su perfil."""
    p = tiquete.pasajero
    if p.cliente_id is None:
        return
    perfil = db.scalar(select(Perfil).where(Perfil.usuario_id == p.cliente_id))
    if perfil:
        p.nombres, p.apellidos, p.correo = perfil.nombres, perfil.apellidos, perfil.correo
        p.fecha_nacimiento, p.genero = perfil.fecha_nacimiento, perfil.genero


def checkin_de_compra(db: Session, cliente: Usuario, codigo: str, vuelo_codigo: str) -> list[Tiquete]:
    """HU-020: quien compró hace el check-in de todos los viajeros del vuelo en una sola acción."""
    reserva = db.get(Reserva, codigo.upper())
    if reserva is None or reserva.cliente_id != cliente.id:
        raise ErrorNegocio(404, "RESERVA_NO_ENCONTRADA", "La reserva no existe.")
    tiquetes = [
        t for t in reserva.tiquetes if t.vuelo_codigo == vuelo_codigo.upper() and t.estado == "ACTIVO"
    ]
    if not tiquetes:
        raise ErrorNegocio(409, "CHECKIN_REALIZADO", "No hay viajeros pendientes de check-in en ese vuelo.")
    for t in tiquetes:
        _actualizar_desde_perfil(db, t)
        _hacer_checkin(db, t, "REGISTRADA", cliente.id)
    return tiquetes


def pasabordo_de(db: Session, tiquete: Tiquete) -> bytes:
    checkin = db.scalar(select(Checkin).where(Checkin.tiquete_id == tiquete.id))
    if checkin is None:
        raise ErrorNegocio(404, "SIN_CHECKIN", "Este viajero todavía no hace el check-in.")
    return pasabordo_pdf(tiquete, _silla(db, tiquete), checkin)


# --- Cambio de silla -------------------------------------------------------------------


@dataclass
class SillaMapa:
    numero: int
    fila: int
    columna: str
    posicion: str
    clase: str
    ocupada: bool
    propia: bool


def mapa(db: Session, tiquete: Tiquete) -> list[SillaMapa]:
    """Todas las sillas del avión; ocupada = reservada o comprada por otra persona (RF-75)."""
    ocupadas = set(
        db.scalars(
            select(Tiquete.silla_numero).where(
                Tiquete.vuelo_codigo == tiquete.vuelo_codigo, Tiquete.estado != "CANCELADO"
            )
        )
    )
    sillas = db.scalars(select(Silla).where(Silla.tipo_vuelo == tiquete.tipo_vuelo).order_by(Silla.numero))
    return [
        SillaMapa(
            numero=s.numero,
            fila=s.fila,
            columna=s.columna,
            posicion=s.posicion,
            clase=s.clase,
            ocupada=s.numero in ocupadas and s.numero != tiquete.silla_numero,
            propia=s.numero == tiquete.silla_numero,
        )
        for s in sillas
    ]


def puede_cambiar_silla(db: Session, tiquete: Tiquete) -> str | None:
    """Motivo por el que no se puede cambiar la silla; None si se puede."""
    motivo = motivo_no_disponible(db, tiquete)
    if motivo:
        return motivo
    if tiquete.estado == "CON_CHECKIN":
        return "Después del check-in no se cambia la silla."
    if tiquete.cambio_silla_usado:
        return "La silla ya se cambió una vez."
    return None


def cambiar_silla(db: Session, tiquete: Tiquete, numero: int) -> Tiquete:
    db.execute(select(Vuelo).where(Vuelo.codigo == tiquete.vuelo_codigo).with_for_update(of=Vuelo))
    motivo = puede_cambiar_silla(db, tiquete)
    if motivo:
        raise ErrorNegocio(409, "CAMBIO_NO_PERMITIDO", motivo)
    silla = db.get(Silla, (tiquete.tipo_vuelo, numero))
    if silla is None:
        raise ErrorNegocio(422, "SILLA_INVALIDA", "Esa silla no existe en este avión.", "silla")
    if silla.numero == tiquete.silla_numero:
        raise ErrorNegocio(422, "SILLA_INVALIDA", "Esa ya es tu silla.", "silla")
    if silla.clase != tiquete.clase:
        raise ErrorNegocio(
            422, "SILLA_OTRA_CLASE", "Solo puedes escoger una silla de tu misma clase.", "silla"
        )
    anterior = tiquete.silla_numero
    try:
        with db.begin_nested():
            tiquete.silla_numero = silla.numero
            tiquete.cambio_silla_usado = True
            db.add(
                CambioSilla(
                    tiquete_id=tiquete.id,
                    tipo_vuelo=tiquete.tipo_vuelo,
                    silla_anterior=anterior,
                    silla_nueva=silla.numero,
                    fecha=datetime.now(UTC),
                )
            )
            db.flush()
    except IntegrityError:
        db.refresh(tiquete)
        raise ErrorNegocio(409, "SILLA_OCUPADA", "Esa silla ya está ocupada. Escoge otra.", "silla") from None
    return tiquete
