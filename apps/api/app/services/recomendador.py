"""HU-032 Recomendaciones de vuelos (CU-42, CU-43; RF-47, RF-77, RF-78).

El recomendador lee el histórico de búsquedas, reservas y compras del cliente y reconoce tres
patrones que dio el cliente como ejemplo: la duración de los vuelos que prefiere, la región a la
que viaja y los días en que suele viajar. También pesa los destinos que más ha buscado. Sin
histórico, recomienda los vuelos más comprados. Cada recomendación lleva su motivo.
"""

from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import (
    ActividadUsuario,
    Ciudad,
    EstadoReserva,
    Recomendacion,
    Reserva,
    Tiquete,
    Usuario,
    Vuelo,
)
from app.services.vuelos import disponibles, salida_local, tiquetes_vigentes

REGIONES = {
    "Caribe": {"BAQ", "CTG", "SMR", "RCH", "VUP", "MTR", "CZU", "ADZ"},
    "Andina": {"BOG", "MDE", "PEI", "MZL", "AXM", "IBE", "TUN", "BGA", "CUC", "NVA", "PPN", "PSO", "CLO"},
    "Pacífica": {"UIB"},
    "Orinoquía": {"VVC", "EYP", "AUC", "PDA"},
    "Amazonía": {"LET", "FLA", "VGZ", "SJE", "MVP"},
    "Europa": {"MAD", "LON"},
    "Norteamérica": {"NYC", "MIA"},
    "Sudamérica": {"BUE"},
}
REGION_DE = {codigo: region for region, codigos in REGIONES.items() for codigo in codigos}
REGION_EN = {
    "Caribe": "al Caribe",
    "Europa": "a Europa",
    "Norteamérica": "a Norteamérica",
    "Sudamérica": "a Sudamérica",
}
VUELO_CORTO_MIN = 180  # «quien siempre busca vuelos de menos de tres horas»
UMBRAL = 0.7  # proporción del histórico que define una preferencia
MAXIMO = 6


def es_fin_de_semana(d: date) -> bool:
    return d.weekday() >= 4  # viernes, sábado o domingo


@dataclass
class Preferencias:
    destinos: Counter
    region: str | None
    duracion: str | None  # "CORTO" | "LARGO"
    fin_de_semana: bool | None


@dataclass
class Sugerencia:
    vuelo: Vuelo
    puntaje: float
    motivo: str


def _proporcion(valores: list[bool]) -> float:
    return sum(valores) / len(valores) if valores else 0.0


def preferencias(db: Session, cliente: Usuario) -> Preferencias | None:
    actividad = db.scalars(
        select(ActividadUsuario)
        .where(ActividadUsuario.cliente_id == cliente.id)
        .order_by(ActividadUsuario.fecha.desc())
        .limit(200)
    ).all()
    if not actividad:
        return None
    vuelos = {
        v.codigo: v
        for v in db.scalars(
            select(Vuelo).where(Vuelo.codigo.in_([a.vuelo_codigo for a in actividad if a.vuelo_codigo]))
        ).unique()
    }
    destinos: Counter = Counter()
    duraciones: list[int] = []
    dias: list[date] = []
    for a in actividad:
        v = vuelos.get(a.vuelo_codigo) if a.vuelo_codigo else None
        peso = 2 if a.tipo in ("RESERVA", "COMPRA") else 1
        destino = v.destino if v else a.destino
        if destino:
            destinos[destino] += peso
        if v:
            duraciones.append(v.duracion_min)
            dias.append(salida_local(v).date())
        elif a.fecha_desde:
            dias.append(a.fecha_desde)
            if a.origen and a.destino:
                from app.services.vuelos import duracion_minutos

                o, d = db.get(Ciudad, a.origen), db.get(Ciudad, a.destino)
                if o and d:
                    duraciones.append(duracion_minutos(o, d))
    regiones = Counter()
    for codigo, n in destinos.items():
        if codigo in REGION_DE:
            regiones[REGION_DE[codigo]] += n
    region = None
    if regiones:
        nombre, n = regiones.most_common(1)[0]
        if n / sum(regiones.values()) >= UMBRAL - 0.2 and n >= 2:
            region = nombre
    duracion = None
    if len(duraciones) >= 2:
        cortos = _proporcion([m < VUELO_CORTO_MIN for m in duraciones])
        duracion = "CORTO" if cortos >= UMBRAL else "LARGO" if cortos <= 1 - UMBRAL else None
    fin_de_semana = None
    if len(dias) >= 2:
        p = _proporcion([es_fin_de_semana(d) for d in dias])
        fin_de_semana = True if p >= UMBRAL else False if p <= 1 - UMBRAL else None
    return Preferencias(destinos=destinos, region=region, duracion=duracion, fin_de_semana=fin_de_semana)


def _candidatos(db: Session, cliente: Usuario | None) -> list[Vuelo]:
    """Vuelos programados, futuros y con sillas, en los que el cliente aún no tiene tiquete."""
    consulta = select(Vuelo).where(Vuelo.estado == "PROGRAMADO", Vuelo.fecha_hora_salida > datetime.now(UTC))
    if cliente is not None:
        ya_tiene = (
            select(Tiquete.vuelo_codigo)
            .join(Reserva, Reserva.codigo == Tiquete.reserva_codigo)
            .where(Reserva.cliente_id == cliente.id, Tiquete.estado != "CANCELADO")
        )
        consulta = consulta.where(Vuelo.codigo.not_in(ya_tiene))
    vuelos = list(db.scalars(consulta.order_by(Vuelo.fecha_hora_salida)).unique())
    ocupacion = tiquetes_vigentes(db, [v.codigo for v in vuelos])
    return [v for v in vuelos if sum(disponibles(v, ocupacion.get(v.codigo, {})).values()) > 0]


def _vendidos(db: Session, codigos: list[str]) -> Counter:
    if not codigos:
        return Counter()
    filas = db.execute(
        select(Tiquete.vuelo_codigo, func.count())
        .join(Reserva, Reserva.codigo == Tiquete.reserva_codigo)
        .where(
            Tiquete.vuelo_codigo.in_(codigos),
            Reserva.estado == EstadoReserva.PAGADA,
            Tiquete.estado != "CANCELADO",
        )
        .group_by(Tiquete.vuelo_codigo)
    ).all()
    return Counter(dict(filas))


def mas_comprados(db: Session, cliente: Usuario | None = None, maximo: int = MAXIMO) -> list[Sugerencia]:
    candidatos = _candidatos(db, cliente)
    vendidos = _vendidos(db, [v.codigo for v in candidatos])
    orden = sorted(candidatos, key=lambda v: (-vendidos[v.codigo], v.fecha_hora_salida))
    return [
        Sugerencia(
            vuelo=v,
            puntaje=float(vendidos[v.codigo]),
            motivo="De los vuelos más comprados" if vendidos[v.codigo] else "Próximo a salir",
        )
        for v in orden[:maximo]
    ]


def recomendar(db: Session, cliente: Usuario, maximo: int = MAXIMO) -> list[Sugerencia]:
    prefs = preferencias(db, cliente)
    if prefs is None:
        sugerencias = mas_comprados(db, cliente, maximo)
    else:
        candidatos = _candidatos(db, cliente)
        vendidos = _vendidos(db, [v.codigo for v in candidatos])
        maximo_destino = max(prefs.destinos.values(), default=1)
        puntuados: list[Sugerencia] = []
        contradicen: set[str] = set()  # vuelos que van contra una preferencia clara
        for v in candidatos:
            puntaje, motivos = 0.0, []
            if prefs.destinos.get(v.destino):
                puntaje += 3 * prefs.destinos[v.destino] / maximo_destino
                motivos.append(f"Te interesa {v.ciudad_destino.nombre}")
            if prefs.region and REGION_DE.get(v.destino) == prefs.region:
                puntaje += 2
                if not prefs.destinos.get(v.destino):
                    motivos.append(
                        f"Viajas seguido {REGION_EN.get(prefs.region, 'a la región ' + prefs.region)}"
                    )
            if prefs.duracion == "CORTO" and v.duracion_min < VUELO_CORTO_MIN:
                puntaje += 1.5
                motivos.append("Prefieres vuelos de menos de 3 horas")
            elif prefs.duracion == "LARGO" and v.duracion_min >= VUELO_CORTO_MIN:
                puntaje += 1.5
                motivos.append("Sueles escoger vuelos largos")
            elif prefs.duracion == "CORTO":
                contradicen.add(v.codigo)  # va contra una preferencia clara
            fin = es_fin_de_semana(salida_local(v).date())
            if prefs.fin_de_semana is True and fin:
                puntaje += 1.5
                motivos.append("Sueles viajar en fin de semana")
            elif prefs.fin_de_semana is False and not fin:
                puntaje += 1
                motivos.append("Sueles viajar entre semana")
            elif prefs.fin_de_semana is True:
                contradicen.add(v.codigo)
            if puntaje > 0 and motivos and v.codigo not in contradicen:
                puntaje += min(vendidos[v.codigo], 10) * 0.05
                puntuados.append(Sugerencia(vuelo=v, puntaje=puntaje, motivo=" · ".join(motivos[:3])))
        puntuados.sort(key=lambda s: (-s.puntaje, s.vuelo.fecha_hora_salida))
        sugerencias = puntuados[:maximo]
        if len(sugerencias) < 3:
            ya = {s.vuelo.codigo for s in sugerencias} | contradicen
            sugerencias += [s for s in mas_comprados(db, cliente, 50) if s.vuelo.codigo not in ya][
                : maximo - len(sugerencias)
            ]

    db.execute(delete(Recomendacion).where(Recomendacion.cliente_id == cliente.id))
    ahora = datetime.now(UTC)
    for s in sugerencias:
        db.add(
            Recomendacion(
                cliente_id=cliente.id,
                vuelo_codigo=s.vuelo.codigo,
                puntaje=Decimal(str(round(min(s.puntaje, 999), 2))),
                motivo=s.motivo[:200],
                fecha_generacion=ahora,
            )
        )
    return sugerencias
