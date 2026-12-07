"""Operación de vuelos de la iteración 3.

HU-023 Cancelación ordinaria (CU-10), HU-024 Cancelación por fuerza mayor (CU-11),
HU-026 Vuelos realizados (CU-13), HU-027 Resolución ante un vuelo cancelado (CU-34) y
HU-028 Reprogramación de compra (CU-35).
"""

import logging
from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.errores import ErrorNegocio
from app.models import (
    AfectacionVuelo,
    CancelacionVuelo,
    CausalFuerzaMayor,
    EstadoReserva,
    Noticia,
    Perfil,
    Reembolso,
    Reserva,
    Tiquete,
    Usuario,
    Vuelo,
)
from app.services import reservas as servicio_reservas
from app.services.correo import Correo, obtener_enviador
from app.services.monedero import TipoMovimiento, monedero_de, mover_saldo
from app.services.vuelos import salida_local

log = logging.getLogger("operacion")


def _ahora() -> datetime:
    return datetime.now(UTC)


def _avisar(db: Session, cliente_id, asunto: str, cuerpo: str) -> None:
    perfil = db.scalar(select(Perfil).where(Perfil.usuario_id == cliente_id))
    if perfil is None:
        return
    try:
        obtener_enviador().enviar(
            Correo(para=perfil.correo, asunto=asunto, cuerpo=f"Hola {perfil.nombres},\n\n{cuerpo}")
        )
    except Exception:  # noqa: BLE001 — un fallo de correo no deshace la operación
        log.exception("No se pudo enviar el aviso a %s", perfil.correo)


def _reservas_con_tiquetes_en(db: Session, vuelo: Vuelo, estados: tuple[str, ...]) -> list[Reserva]:
    return list(
        db.scalars(
            select(Reserva)
            .where(
                Reserva.estado.in_(estados),
                Reserva.codigo.in_(
                    select(Tiquete.reserva_codigo).where(
                        Tiquete.vuelo_codigo == vuelo.codigo, Tiquete.estado != "CANCELADO"
                    )
                ),
            )
            .with_for_update(of=Reserva)
        )
    )


def _ruta(vuelo: Vuelo) -> str:
    return f"{vuelo.codigo} {vuelo.ciudad_origen.nombre} – {vuelo.ciudad_destino.nombre} del {salida_local(vuelo):%d/%m/%Y %H:%M}"


def _vuelo_cancelable(vuelo: Vuelo) -> None:
    if vuelo.estado != "PROGRAMADO" or vuelo.fecha_hora_salida <= _ahora():
        raise ErrorNegocio(
            409, "VUELO_NO_CANCELABLE", "Solo se cancela un vuelo programado que no ha salido."
        )


def _cerrar_vuelo(db: Session, vuelo: Vuelo, cancelacion: CancelacionVuelo) -> None:
    db.add(cancelacion)
    vuelo.estado = "CANCELADO"
    db.execute(update(Noticia).where(Noticia.vuelo_codigo == vuelo.codigo).values(vigente=False))
    # Las reservas sin pagar de ese vuelo se cancelan y sus sillas se liberan.
    for r in _reservas_con_tiquetes_en(db, vuelo, (EstadoReserva.RESERVADA,)):
        r.estado = EstadoReserva.CANCELADA
        r.carrito_id = None
        for t in r.tiquetes:
            t.estado = "CANCELADO"
        _avisar(
            db,
            r.cliente_id,
            f"Tu reserva {r.codigo} fue cancelada",
            f"El vuelo {_ruta(vuelo)} fue cancelado por la aerolínea, así que tu reserva sin pagar {r.codigo} "
            "quedó cancelada. No se hizo ningún cobro.\n",
        )


def tiquetes_pagados(db: Session, vuelo: Vuelo) -> int:
    return db.scalar(
        select(func.count())
        .select_from(Tiquete)
        .join(Reserva, Reserva.codigo == Tiquete.reserva_codigo)
        .where(
            Tiquete.vuelo_codigo == vuelo.codigo,
            Tiquete.estado != "CANCELADO",
            Reserva.estado == EstadoReserva.PAGADA,
        )
    )


def cancelar_ordinaria(db: Session, vuelo: Vuelo, motivo: str, sin_ventas: bool) -> CancelacionVuelo:
    """HU-023: solo un vuelo sin tiquetes vendidos. Con ventas procede la fuerza mayor."""
    _vuelo_cancelable(vuelo)
    if tiquetes_pagados(db, vuelo):
        raise ErrorNegocio(
            409,
            "VUELO_CON_VENTAS",
            "Este vuelo tiene tiquetes vendidos: solo se puede cancelar por fuerza mayor.",
        )
    cancelacion = CancelacionVuelo(
        vuelo_codigo=vuelo.codigo,
        tipo="SIN_VENTAS" if sin_ventas else "ORDINARIA",
        observacion=motivo,
        fecha=_ahora(),
    )
    _cerrar_vuelo(db, vuelo, cancelacion)
    db.flush()
    return cancelacion


def cancelar_fuerza_mayor(
    db: Session, vuelo: Vuelo, causal_id: int, observacion: str | None
) -> CancelacionVuelo:
    """HU-024: cada compra del vuelo queda pendiente de la decisión de su comprador (RF-50, RF-51)."""
    _vuelo_cancelable(vuelo)
    causal = db.get(CausalFuerzaMayor, causal_id)
    if causal is None or not causal.activa:
        raise ErrorNegocio(422, "CAUSAL_INVALIDA", "Escoge una causal activa.", "causal_id")
    cancelacion = CancelacionVuelo(
        vuelo_codigo=vuelo.codigo,
        tipo="FUERZA_MAYOR",
        causal_id=causal.id,
        observacion=observacion,
        fecha=_ahora(),
    )
    _cerrar_vuelo(db, vuelo, cancelacion)
    db.flush()
    for r in _reservas_con_tiquetes_en(db, vuelo, (EstadoReserva.PAGADA,)):
        db.add(
            AfectacionVuelo(
                cancelacion_id=cancelacion.id, reserva_codigo=r.codigo, fecha_notificacion=_ahora()
            )
        )
        _avisar(
            db,
            r.cliente_id,
            f"Tu vuelo {vuelo.codigo} fue cancelado",
            f"El vuelo {_ruta(vuelo)} fue cancelado por fuerza mayor ({causal.nombre}).\n\n"
            f"Entra a tu compra {r.codigo} y escoge entre el reembolso del 100 % a tu monedero o la "
            "reprogramación en un vuelo posterior. Si no escoges antes de la fecha del vuelo, te "
            "reembolsamos el 100 %.\n",
        )
    db.flush()
    return cancelacion


# --- HU-026 Vuelos realizados ----------------------------------------------------------


def marcar_realizados(db: Session, momento: datetime | None = None) -> list[str]:
    """Actor «Tiempo»: al pasar la hora de salida, el vuelo pasa a realizado (RF-09)."""
    momento = momento or _ahora()
    codigos = list(
        db.scalars(
            update(Vuelo)
            .where(Vuelo.estado == "PROGRAMADO", Vuelo.fecha_hora_salida <= momento)
            .values(estado="REALIZADO")
            .returning(Vuelo.codigo)
            .execution_options(synchronize_session=False)
        )
    )
    if codigos:
        db.execute(
            update(Noticia)
            .where(Noticia.vuelo_codigo.in_(codigos))
            .values(vigente=False)
            .execution_options(synchronize_session=False)
        )
    return codigos


# --- HU-027 y HU-028 Afectaciones ------------------------------------------------------


def afectacion_de(db: Session, reserva: Reserva) -> AfectacionVuelo | None:
    return db.scalar(select(AfectacionVuelo).where(AfectacionVuelo.reserva_codigo == reserva.codigo))


def _afectacion_pendiente(db: Session, cliente: Usuario, codigo: str) -> tuple[Reserva, AfectacionVuelo]:
    reserva = servicio_reservas._reservas_del_cliente(db, cliente, [codigo])[0]
    afectacion = afectacion_de(db, reserva)
    if afectacion is None or afectacion.decision != "PENDIENTE" or reserva.estado != EstadoReserva.PAGADA:
        raise ErrorNegocio(409, "SIN_DECISION_PENDIENTE", "Esta compra no tiene una decisión pendiente.")
    return reserva, afectacion


def _reembolsar(db: Session, reserva: Reserva, afectacion: AfectacionVuelo) -> None:
    monedero = monedero_de(db, reserva.cliente_id, bloquear=True)
    movimiento = mover_saldo(
        db,
        monedero,
        TipoMovimiento.ABONO_REEMBOLSO,
        reserva.total,
        f"Reembolso del 100 % por vuelo cancelado · reserva {reserva.codigo}",
    )
    reembolso = Reembolso(
        reserva_codigo=reserva.codigo,
        movimiento_id=movimiento.id,
        monto=reserva.total,
        motivo="CANCELACION_VUELO",
        fecha=_ahora(),
    )
    db.add(reembolso)
    db.flush()
    reserva.estado = EstadoReserva.CANCELADA
    for t in reserva.tiquetes:
        t.estado = "CANCELADO"
    afectacion.decision = "REEMBOLSO"
    afectacion.reembolso_id = reembolso.id
    afectacion.fecha_decision = _ahora()


def escoger_reembolso(db: Session, cliente: Usuario, codigo: str) -> Reserva:
    reserva, afectacion = _afectacion_pendiente(db, cliente, codigo)
    _reembolsar(db, reserva, afectacion)
    db.flush()
    return reserva


def reembolsar_sin_decision(db: Session, momento: datetime | None = None) -> list[str]:
    """Si el comprador no decide antes de la fecha del vuelo cancelado, se le reembolsa el 100 %."""
    momento = momento or _ahora()
    filas = db.execute(
        select(AfectacionVuelo, Reserva)
        .join(CancelacionVuelo, CancelacionVuelo.id == AfectacionVuelo.cancelacion_id)
        .join(Vuelo, Vuelo.codigo == CancelacionVuelo.vuelo_codigo)
        .join(Reserva, Reserva.codigo == AfectacionVuelo.reserva_codigo)
        .where(AfectacionVuelo.decision == "PENDIENTE", Vuelo.fecha_hora_salida <= momento)
        .with_for_update(of=AfectacionVuelo)
    ).all()
    for afectacion, reserva in filas:
        _reembolsar(db, reserva, afectacion)
        _avisar(
            db,
            reserva.cliente_id,
            f"Reembolsamos tu compra {reserva.codigo}",
            "Como no escogiste antes de la fecha del vuelo cancelado, abonamos el 100 % de lo pagado "
            f"(${reserva.total:,.0f}) a tu monedero.\n".replace(",", "."),
        )
    return [r.codigo for _, r in filas]


def _tramos(reserva: Reserva, vuelo_cancelado: str) -> tuple[list[Tiquete], list[Tiquete]]:
    activos = [t for t in reserva.tiquetes if t.estado != "CANCELADO"]
    return [t for t in activos if t.vuelo_codigo == vuelo_cancelado], [
        t for t in activos if t.vuelo_codigo != vuelo_cancelado
    ]


def opciones_reprogramacion(db: Session, cliente: Usuario, codigo: str) -> tuple[Reserva, list[Vuelo]]:
    """Vuelos posteriores de la misma ruta con sillas en la clase para todos los viajeros."""
    reserva, afectacion = _afectacion_pendiente(db, cliente, codigo)
    cancelado = afectacion.cancelacion.vuelo
    afectados, otros = _tramos(reserva, cancelado.codigo)
    if not afectados:
        return reserva, []
    clase = afectados[0].clase
    desde = max(cancelado.fecha_hora_salida, _ahora())
    consulta = (
        select(Vuelo)
        .where(
            Vuelo.origen == cancelado.origen,
            Vuelo.destino == cancelado.destino,
            Vuelo.estado == "PROGRAMADO",
            Vuelo.fecha_hora_salida > desde,
        )
        .order_by(Vuelo.fecha_hora_salida)
        .limit(30)
    )
    # En una ida y vuelta, la nueva ida debe llegar antes de que salga el regreso.
    regreso = next((t.vuelo for t in otros if t.vuelo.fecha_hora_salida > cancelado.fecha_hora_salida), None)
    vuelos = list(db.scalars(consulta).unique())
    if regreso:
        vuelos = [v for v in vuelos if servicio_reservas.llegada_utc(v) < regreso.fecha_hora_salida]
    from app.services.vuelos import disponibles, tiquetes_vigentes

    ocupacion = tiquetes_vigentes(db, [v.codigo for v in vuelos])
    campo = "primera" if clase == "PRIMERA" else "economica"
    return reserva, [
        v for v in vuelos if disponibles(v, ocupacion.get(v.codigo, {}))[campo] >= len(afectados)
    ]


def reprogramar(db: Session, cliente: Usuario, codigo: str, vuelo_codigo: str) -> Reserva:
    """HU-028: traslada la compra a un vuelo posterior, con nuevo código y sillas nuevas.

    Se conserva el valor pagado; no se cobra ni se devuelve diferencia.
    """
    reserva, opciones = opciones_reprogramacion(db, cliente, codigo)
    _, afectacion = _afectacion_pendiente(db, cliente, codigo)
    destino = next((v for v in opciones if v.codigo == vuelo_codigo.upper()), None)
    if destino is None:
        raise ErrorNegocio(
            422,
            "VUELO_NO_DISPONIBLE",
            "Ese vuelo no está entre las opciones de reprogramación.",
            "vuelo_codigo",
        )
    db.execute(select(Vuelo).where(Vuelo.codigo == destino.codigo).with_for_update(of=Vuelo))
    cancelado = afectacion.cancelacion.vuelo.codigo
    afectados, otros = _tramos(reserva, cancelado)

    repetidos = db.scalars(
        select(Tiquete.pasajero_documento).where(
            Tiquete.vuelo_codigo == destino.codigo,
            Tiquete.estado != "CANCELADO",
            Tiquete.pasajero_documento.in_([t.pasajero_documento for t in afectados]),
        )
    ).all()
    if repetidos:
        raise ErrorNegocio(
            409,
            "PASAJERO_REPETIDO",
            f"El viajero {repetidos[0]} ya tiene tiquete en el vuelo {destino.codigo}.",
        )

    nueva = Reserva(
        codigo=servicio_reservas._nuevo_codigo(db),
        cliente_id=reserva.cliente_id,
        pago_id=reserva.pago_id,
        estado=EstadoReserva.PAGADA,
        tipo_trayecto=reserva.tipo_trayecto,
        fecha_creacion=_ahora(),
        total=reserva.total,
    )
    db.add(nueva)
    db.flush()
    sillas = servicio_reservas._sillas_libres(db, destino, afectados[0].clase, len(afectados))
    for t, silla in zip(afectados, sillas, strict=True):
        t.estado = "CANCELADO"
        db.add(
            Tiquete(
                reserva_codigo=nueva.codigo,
                vuelo_codigo=destino.codigo,
                tipo_vuelo=destino.tipo,
                pasajero_documento=t.pasajero_documento,
                silla_numero=silla,
                clase=t.clase,
                precio=t.precio,
            )
        )
    db.flush()
    for t in otros:  # el otro tramo de una ida y vuelta pasa tal cual a la nueva reserva
        t.reserva_codigo = nueva.codigo
    reserva.estado = EstadoReserva.REPROGRAMADA
    afectacion.decision = "REPROGRAMACION"
    afectacion.reserva_nueva_codigo = nueva.codigo
    afectacion.fecha_decision = _ahora()
    db.flush()
    db.expire_all()
    nueva = db.get(Reserva, nueva.codigo)
    servicio_reservas.enviar_codigos([nueva], motivo="reprogramada")
    return nueva
