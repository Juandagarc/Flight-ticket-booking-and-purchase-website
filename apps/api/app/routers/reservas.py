"""HU-010 Reserva, HU-011 Compra, HU-013 Pago, HU-015 y HU-016 Cancelaciones, HU-017 Histórico.

Solo un cliente reserva o compra (RF-33, RF-34): el visitante debe registrarse o iniciar sesión,
y un root o administrador nunca puede hacerlo.
"""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import requiere_cliente, reservas_al_dia
from app.models import AfectacionVuelo, EstadoReserva, Reembolso, Reserva, Silla, Tiquete, Usuario
from app.schemas import (
    AfectacionSalida,
    CheckinCompra,
    CiudadCorta,
    MapaSalida,
    PagoNuevo,
    PagoSalida,
    ReprogramacionNueva,
    ReservaDetalle,
    ReservaNueva,
    ReservaResumen,
    SillaMapaSalida,
    SillaNueva,
    TiqueteSalida,
    TramoSalida,
    VueloSalida,
)
from app.services import checkin, operacion
from app.services import reservas as servicio
from app.services.monedero import monedero_de
from app.services.vuelos import salida_local

router = APIRouter(tags=["Reserva y compra"], dependencies=[Depends(reservas_al_dia)])


def resumen(reserva: Reserva) -> ReservaResumen:
    """Datos de una reserva para listas y carrito: tramos, viajeros, total y acciones posibles."""
    ahora = datetime.now(UTC)
    tramos: dict[str, TramoSalida] = {}
    viajeros: set[str] = set()
    for t in reserva.tiquetes:
        viajeros.add(t.pasajero_documento)
        tramo = tramos.get(t.vuelo_codigo)
        if tramo is None:
            v = t.vuelo
            tramo = tramos[t.vuelo_codigo] = TramoSalida(
                vuelo_codigo=v.codigo,
                tipo_vuelo=v.tipo,
                origen=CiudadCorta.model_validate(v.ciudad_origen),
                destino=CiudadCorta.model_validate(v.ciudad_destino),
                salida_local=salida_local(v),
                llegada_local=v.llegada_local,
                duracion_min=v.duracion_min,
                clase=t.clase,
                viajeros=0,
                precio_unitario=t.precio,
                subtotal=0,
            )
        tramo.viajeros += 1
        tramo.subtotal += t.precio
    ordenados = sorted(tramos.values(), key=lambda x: x.salida_local)
    vigente = reserva.estado == EstadoReserva.RESERVADA and (
        reserva.fecha_expiracion is None or reserva.fecha_expiracion > ahora
    )
    limite = servicio.limite_cancelacion(reserva) if reserva.estado == EstadoReserva.PAGADA else None
    return ReservaResumen(
        codigo=reserva.codigo,
        estado=reserva.estado,
        tipo_trayecto=reserva.tipo_trayecto,
        clase=reserva.tiquetes[0].clase if reserva.tiquetes else "",
        tramos=ordenados,
        viajeros=len(viajeros),
        total=reserva.total,
        fecha_creacion=reserva.fecha_creacion,
        fecha_expiracion=reserva.fecha_expiracion if reserva.estado == EstadoReserva.RESERVADA else None,
        en_carrito=reserva.carrito_id is not None and vigente,
        puede_pagar=vigente,
        puede_cancelar=vigente or (limite is not None and ahora <= limite),
        limite_cancelacion=limite,
    )


def tiquete_salida(db: Session, t: Tiquete, silla: Silla | None = None) -> TiqueteSalida:
    s = silla or db.get(Silla, (t.tipo_vuelo, t.silla_numero))
    no_disponible = checkin.motivo_no_disponible(db, t)
    return TiqueteSalida(
        id=t.id,
        vuelo_codigo=t.vuelo_codigo,
        origen=CiudadCorta.model_validate(t.vuelo.ciudad_origen),
        destino=CiudadCorta.model_validate(t.vuelo.ciudad_destino),
        tipo_vuelo=t.tipo_vuelo,
        salida_local=salida_local(t.vuelo),
        llegada_local=t.vuelo.llegada_local,
        pasajero_documento=t.pasajero_documento,
        pasajero_nombre=f"{t.pasajero.nombres} {t.pasajero.apellidos}",
        silla=t.silla_numero,
        fila=s.fila,
        columna=s.columna,
        posicion=s.posicion,
        clase=t.clase,
        precio=t.precio,
        estado=t.estado,
        checkin="REALIZADO" if t.estado == "CON_CHECKIN" else "PENDIENTE",
        pasajero_registrado=t.pasajero.cliente_id is not None,
        cambio_silla_usado=t.cambio_silla_usado,
        puede_cambiar_silla=checkin.puede_cambiar_silla(db, t) is None,
        puede_checkin=no_disponible is None and t.estado == "ACTIVO",
    )


def mapa_salida(db: Session, t: Tiquete) -> MapaSalida:
    return MapaSalida(
        tiquete=tiquete_salida(db, t),
        columnas=t.vuelo.configuracion.columnas,
        sillas=[SillaMapaSalida(**vars(s)) for s in checkin.mapa(db, t)],
        motivo_no_disponible=checkin.puede_cambiar_silla(db, t),
    )


def detalle(db: Session, reserva: Reserva) -> ReservaDetalle:
    base = resumen(reserva)
    afectacion = operacion.afectacion_de(db, reserva)
    base.decision_pendiente = bool(afectacion and afectacion.decision == "PENDIENTE")
    if base.decision_pendiente:
        base.puede_cancelar = False
    sillas = {
        (s.tipo_vuelo, s.numero): s
        for s in db.scalars(
            select(Silla).where(Silla.numero.in_([t.silla_numero for t in reserva.tiquetes] or [0]))
        )
    }
    tiquetes = [
        tiquete_salida(db, t, sillas[(t.tipo_vuelo, t.silla_numero)])
        for t in sorted(reserva.tiquetes, key=lambda x: (x.vuelo.fecha_hora_salida, x.pasajero.apellidos))
    ]
    reembolso = db.scalar(select(Reembolso).where(Reembolso.reserva_codigo == reserva.codigo))
    afectacion_salida = None
    if afectacion:
        c = afectacion.cancelacion
        afectacion_salida = AfectacionSalida(
            vuelo_codigo=c.vuelo_codigo,
            tipo=c.tipo,
            causal=c.causal.nombre if c.causal else None,
            fecha_cancelacion=c.fecha,
            decision=afectacion.decision,
            limite_decision=c.vuelo.fecha_hora_salida,
            reserva_nueva=afectacion.reserva_nueva_codigo,
        )
    origen = db.scalar(
        select(AfectacionVuelo.reserva_codigo).where(AfectacionVuelo.reserva_nueva_codigo == reserva.codigo)
    )
    return ReservaDetalle(
        **base.model_dump(),
        tiquetes=tiquetes,
        pago_fecha=reserva.pago.fecha if reserva.pago else None,
        reembolso=reembolso.monto if reembolso else None,
        reembolso_fecha=reembolso.fecha if reembolso else None,
        reembolso_motivo=reembolso.motivo if reembolso else None,
        afectacion=afectacion_salida,
        reprogramada_desde=origen,
    )


def _datos(p) -> servicio.DatosPasajero:
    return servicio.DatosPasajero(**p.model_dump(exclude={"correo"}), correo=str(p.correo))


@router.get("/reservas/acceso")
def acceso_a_reservar(usuario: Usuario = Depends(requiere_cliente)):
    return {"permitido": True, "usuario": usuario.nombre_usuario}


@router.post("/reservas", response_model=ReservaDetalle, status_code=status.HTTP_201_CREATED)
def reservar(
    datos: ReservaNueva,
    cliente: Usuario = Depends(requiere_cliente),
    db: Session = Depends(get_db),
):
    """Crea la reserva sin pago, bloquea las sillas y la deja en el carrito (RF-14, RF-55)."""
    reserva = servicio.crear_reserva(
        db,
        cliente,
        datos.vuelo_codigo,
        datos.clase,
        [_datos(p) for p in datos.pasajeros],
        regreso_codigo=datos.vuelo_regreso_codigo,
    )
    db.commit()
    db.refresh(reserva)
    return detalle(db, reserva)


@router.get("/reservas", response_model=list[ReservaResumen])
def historico(cliente: Usuario = Depends(requiere_cliente), db: Session = Depends(get_db)):
    """HU-017: reservas y compras del cliente en todos sus estados, la más reciente primero."""
    reservas = db.scalars(
        select(Reserva).where(Reserva.cliente_id == cliente.id).order_by(Reserva.fecha_creacion.desc())
    ).all()
    pendientes = set(
        db.scalars(
            select(AfectacionVuelo.reserva_codigo).where(
                AfectacionVuelo.decision == "PENDIENTE",
                AfectacionVuelo.reserva_codigo.in_([r.codigo for r in reservas] or [""]),
            )
        )
    )
    salida = []
    for r in reservas:
        res = resumen(r)
        if r.codigo in pendientes:
            res.decision_pendiente = True
            res.puede_cancelar = False
        salida.append(res)
    return salida


@router.get("/reservas/{codigo}", response_model=ReservaDetalle)
def ver_reserva(codigo: str, cliente: Usuario = Depends(requiere_cliente), db: Session = Depends(get_db)):
    return detalle(db, servicio._reservas_del_cliente(db, cliente, [codigo])[0])


@router.post("/reservas/{codigo}/cancelar", response_model=ReservaDetalle)
def cancelar(codigo: str, cliente: Usuario = Depends(requiere_cliente), db: Session = Depends(get_db)):
    """Cancela una reserva vigente (HU-016) o una compra dentro del plazo con reembolso (HU-015)."""
    reserva = servicio.cancelar(db, cliente, codigo)
    db.commit()
    db.refresh(reserva)
    return detalle(db, reserva)


@router.post("/pagos", response_model=PagoSalida, status_code=status.HTTP_201_CREATED)
def pagar(datos: PagoNuevo, cliente: Usuario = Depends(requiere_cliente), db: Session = Depends(get_db)):
    """HU-011 y HU-013: paga con el monedero, en una sola transacción, las reservas indicadas."""
    pago = servicio.pagar(db, cliente, datos.reservas)
    db.commit()
    return PagoSalida(
        id=pago.id,
        monto_total=pago.monto_total,
        fecha=pago.fecha,
        reservas=sorted(c.upper() for c in datos.reservas),
        saldo=monedero_de(db, cliente.id).saldo,
    )


# --- HU-020 Check-in de la compra y HU-021 Cambio de silla --------------------------------


@router.post("/reservas/{codigo}/checkin", response_model=ReservaDetalle)
def checkin_de_la_compra(
    codigo: str,
    datos: CheckinCompra,
    cliente: Usuario = Depends(requiere_cliente),
    db: Session = Depends(get_db),
):
    """Quien compró hace el check-in de todos los viajeros de un vuelo; cada uno recibe su pasabordo."""
    checkin.checkin_de_compra(db, cliente, codigo, datos.vuelo_codigo)
    db.commit()
    return detalle(db, servicio._reservas_del_cliente(db, cliente, [codigo])[0])


@router.get("/reservas/{codigo}/tiquetes/{tiquete_id}/sillas", response_model=MapaSalida)
def mapa_de_sillas(
    codigo: str,
    tiquete_id: uuid.UUID,
    cliente: Usuario = Depends(requiere_cliente),
    db: Session = Depends(get_db),
):
    return mapa_salida(db, checkin.tiquete_del_cliente(db, cliente, codigo, tiquete_id))


@router.post("/reservas/{codigo}/tiquetes/{tiquete_id}/silla", response_model=TiqueteSalida)
def cambiar_silla(
    codigo: str,
    tiquete_id: uuid.UUID,
    datos: SillaNueva,
    cliente: Usuario = Depends(requiere_cliente),
    db: Session = Depends(get_db),
):
    tiquete = checkin.tiquete_del_cliente(db, cliente, codigo, tiquete_id)
    checkin.cambiar_silla(db, tiquete, datos.silla)
    db.commit()
    db.refresh(tiquete)
    return tiquete_salida(db, tiquete)


@router.get("/reservas/{codigo}/tiquetes/{tiquete_id}/pasabordo")
def descargar_pasabordo(
    codigo: str,
    tiquete_id: uuid.UUID,
    cliente: Usuario = Depends(requiere_cliente),
    db: Session = Depends(get_db),
):
    tiquete = checkin.tiquete_del_cliente(db, cliente, codigo, tiquete_id)
    pdf = checkin.pasabordo_de(db, tiquete)
    nombre = f"pasabordo-{tiquete.vuelo_codigo}-{tiquete.pasajero_documento}.pdf"
    return Response(
        pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{nombre}"'}
    )


# --- HU-027 Resolución ante un vuelo cancelado y HU-028 Reprogramación ---------------------


@router.post("/reservas/{codigo}/reembolso", response_model=ReservaDetalle)
def escoger_reembolso(
    codigo: str, cliente: Usuario = Depends(requiere_cliente), db: Session = Depends(get_db)
):
    reserva = operacion.escoger_reembolso(db, cliente, codigo)
    db.commit()
    db.refresh(reserva)
    return detalle(db, reserva)


@router.get("/reservas/{codigo}/reprogramacion", response_model=list[VueloSalida])
def opciones_de_reprogramacion(
    codigo: str, cliente: Usuario = Depends(requiere_cliente), db: Session = Depends(get_db)
):
    from app.routers.vuelos import _salidas

    _, vuelos = operacion.opciones_reprogramacion(db, cliente, codigo)
    return _salidas(db, vuelos)


@router.post(
    "/reservas/{codigo}/reprogramacion", response_model=ReservaDetalle, status_code=status.HTTP_201_CREATED
)
def reprogramar(
    codigo: str,
    datos: ReprogramacionNueva,
    cliente: Usuario = Depends(requiere_cliente),
    db: Session = Depends(get_db),
):
    """Devuelve la reserva nueva; la original queda como reprogramada."""
    nueva = operacion.reprogramar(db, cliente, codigo, datos.vuelo_codigo)
    db.commit()
    return detalle(db, db.get(Reserva, nueva.codigo))
