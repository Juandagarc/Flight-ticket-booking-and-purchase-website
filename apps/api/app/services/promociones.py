"""HU-022 Promociones (CU-09, RF-11).

Una promoción rebaja el valor del tiquete de una clase de un vuelo durante su vigencia. Solo
afecta las ventas nuevas, es decir, los cupos disponibles: quien ya compró conserva su precio.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errores import ErrorNegocio
from app.models import Noticia, Promocion, Vuelo

COLOMBIA = ZoneInfo("America/Bogota")
NOMBRE_CLASE = {"PRIMERA": "primera clase", "ECONOMICA": "clase económica"}


def precio_con_descuento(tarifa: Decimal, promo: Promocion | None) -> Decimal:
    if promo is None:
        return tarifa
    if promo.tipo_descuento == "PORCENTAJE":
        rebaja = (tarifa * promo.valor / Decimal(100)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    else:
        rebaja = promo.valor
    return max(tarifa - rebaja, Decimal("0"))


def vigentes(
    db: Session, codigos: list[str], momento: datetime | None = None
) -> dict[tuple[str, str], Promocion]:
    """Promoción activa y dentro de su vigencia por (vuelo, clase)."""
    if not codigos:
        return {}
    momento = momento or datetime.now(UTC)
    filas = db.scalars(
        select(Promocion).where(
            Promocion.vuelo_codigo.in_(codigos),
            Promocion.activa.is_(True),
            Promocion.fecha_inicio <= momento,
            Promocion.fecha_fin > momento,
        )
    )
    return {(p.vuelo_codigo, p.clase): p for p in filas}


def precio_vigente(db: Session, vuelo: Vuelo, clase: str, momento: datetime | None = None) -> Decimal:
    """Precio de venta de una silla nueva: la tarifa con la promoción vigente, si hay una."""
    promo = vigentes(db, [vuelo.codigo], momento).get((vuelo.codigo, clase))
    return precio_con_descuento(vuelo.tarifa(clase), promo)


def descripcion(promo: Promocion) -> str:
    if promo.tipo_descuento == "PORCENTAJE":
        return f"{promo.valor.normalize():f} % de descuento en {NOMBRE_CLASE[promo.clase]}"
    return f"${promo.valor:,.0f} de descuento en {NOMBRE_CLASE[promo.clase]}".replace(",", ".")


@dataclass
class DatosPromocion:
    clase: str
    tipo_descuento: str
    valor: Decimal
    fecha_inicio: date
    fecha_fin: date


def crear(db: Session, vuelo: Vuelo, datos: DatosPromocion) -> Promocion:
    ahora = datetime.now(UTC)
    if vuelo.estado != "PROGRAMADO" or vuelo.fecha_hora_salida <= ahora:
        raise ErrorNegocio(
            409, "VUELO_SIN_VENTA", "Solo se aplican promociones a vuelos programados que no han salido."
        )
    if datos.fecha_inicio < ahora.astimezone(COLOMBIA).date():
        raise ErrorNegocio(
            422, "FECHAS_INVALIDAS", "La promoción no puede empezar en una fecha pasada.", "fecha_inicio"
        )
    if datos.fecha_fin < datos.fecha_inicio:
        raise ErrorNegocio(
            422, "FECHAS_INVALIDAS", "La fecha final no puede ser anterior a la inicial.", "fecha_fin"
        )
    inicio = datetime.combine(datos.fecha_inicio, time.min, COLOMBIA)
    fin = min(
        datetime.combine(datos.fecha_fin + timedelta(days=1), time.min, COLOMBIA), vuelo.fecha_hora_salida
    )
    if fin <= ahora:
        raise ErrorNegocio(422, "FECHAS_INVALIDAS", "La promoción ya habría terminado.", "fecha_fin")
    if inicio >= vuelo.fecha_hora_salida:
        raise ErrorNegocio(
            422, "FECHAS_INVALIDAS", "La promoción debe empezar antes de la salida del vuelo.", "fecha_inicio"
        )

    tarifa = vuelo.tarifa(datos.clase)
    if datos.valor != datos.valor.to_integral_value():
        raise ErrorNegocio(422, "DESCUENTO_INVALIDO", "El descuento debe ser un número entero.", "valor")
    if datos.tipo_descuento == "PORCENTAJE" and not (1 <= datos.valor <= 99):
        raise ErrorNegocio(422, "DESCUENTO_INVALIDO", "El porcentaje debe estar entre 1 y 99.", "valor")
    if datos.tipo_descuento == "VALOR_FIJO" and datos.valor >= tarifa:
        raise ErrorNegocio(
            422, "DESCUENTO_INVALIDO", f"El descuento debe ser menor que la tarifa (${tarifa:,.0f}).", "valor"
        )

    cruce = db.scalar(
        select(Promocion).where(
            Promocion.vuelo_codigo == vuelo.codigo,
            Promocion.clase == datos.clase,
            Promocion.activa.is_(True),
            Promocion.fecha_inicio < fin,
            Promocion.fecha_fin > inicio,
        )
    )
    if cruce:
        raise ErrorNegocio(
            409,
            "PROMOCION_CRUZADA",
            f"Ya hay una promoción activa para {NOMBRE_CLASE[datos.clase]} en esas fechas.",
            "fecha_inicio",
        )

    promo = Promocion(
        vuelo_codigo=vuelo.codigo,
        clase=datos.clase,
        tipo_descuento=datos.tipo_descuento,
        valor=datos.valor,
        fecha_inicio=inicio,
        fecha_fin=fin,
    )
    db.add(promo)
    db.flush()
    db.add(
        Noticia(
            vuelo_codigo=vuelo.codigo,
            promocion_id=promo.id,
            tipo="PROMOCION",
            titulo=f"Promoción {vuelo.ciudad_origen.nombre} – {vuelo.ciudad_destino.nombre}: {descripcion(promo)}",
            imagen_url=vuelo.imagen_url,
            precio_unitario=precio_con_descuento(tarifa, promo),
            fecha_publicacion=ahora,
        )
    )
    db.flush()
    return promo


def desactivar(db: Session, promo: Promocion) -> None:
    promo.activa = False
    for noticia in db.scalars(select(Noticia).where(Noticia.promocion_id == promo.id)):
        noticia.vigente = False


def retirar_vencidas(db: Session, momento: datetime | None = None) -> int:
    """Las noticias de promociones que terminaron dejan de mostrarse."""
    momento = momento or datetime.now(UTC)
    noticias = db.scalars(
        select(Noticia)
        .join(Promocion, Promocion.id == Noticia.promocion_id)
        .where(Noticia.vigente.is_(True), Promocion.fecha_fin <= momento)
    ).all()
    for n in noticias:
        n.vigente = False
    return len(noticias)
