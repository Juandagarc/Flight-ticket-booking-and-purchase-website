"""HU-033 Chatbot del portal (CU-44; RF-48, RF-79, RF-80, RF-81).

Asistente por reglas, sin modelo de lenguaje. Cada usuario tiene su propia conversación: el
visitante se reconoce por su sesión del navegador y el cliente por su cuenta. Con un visitante
solo asiste búsquedas y lo invita a registrarse; con un cliente, además, lo lleva a reservar o
comprar y consulta al recomendador.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from app.models import ActividadUsuario, Ciudad, ConversacionChatbot, MensajeChatbot, Rol, Usuario, Vuelo
from app.services import promociones, recomendador
from app.services.vuelos import salida_local

COLOMBIA = ZoneInfo("America/Bogota")
MESES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
    "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
}  # fmt: skip
ALIAS = {
    "nueva york": "NYC",
    "new york": "NYC",
    "bogota": "BOG",
    "medellin": "MDE",
    "cartagena de indias": "CTG",
}


@dataclass
class Accion:
    etiqueta: str
    url: str


@dataclass
class VueloSugerido:
    codigo: str
    origen: str
    destino: str
    salida_local: datetime
    precio_desde: float
    motivo: str | None = None


@dataclass
class Respuesta:
    texto: str
    intencion: str
    acciones: list[Accion] = field(default_factory=list)
    vuelos: list[VueloSugerido] = field(default_factory=list)


def normal(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s/]", " ", sin_tildes.lower())).strip()


def _tiene(t: str, *palabras: str) -> bool:
    return any(re.search(rf"\b{p}\b", t) for p in palabras)


# --- Conversación ------------------------------------------------------------------------


def conversacion(db: Session, usuario: Usuario | None, sesion_id: str) -> ConversacionChatbot:
    """Una conversación por cliente; para el visitante, una por sesión del navegador."""
    cliente = usuario if usuario is not None and usuario.rol == Rol.CLIENTE else None
    consulta = select(ConversacionChatbot).order_by(ConversacionChatbot.fecha_inicio.desc()).limit(1)
    if cliente:
        consulta = consulta.where(ConversacionChatbot.cliente_id == cliente.id)
    else:
        consulta = consulta.where(
            ConversacionChatbot.sesion_id == sesion_id, ConversacionChatbot.cliente_id.is_(None)
        )
    conv = db.scalar(consulta)
    if conv is None:
        conv = ConversacionChatbot(
            cliente_id=cliente.id if cliente else None,
            sesion_id=sesion_id,
            contexto="CLIENTE" if cliente else "VISITANTE",
            fecha_inicio=datetime.now(UTC),
        )
        db.add(conv)
        db.flush()
    return conv


def historial(db: Session, conv: ConversacionChatbot) -> list[MensajeChatbot]:
    return list(
        db.scalars(
            select(MensajeChatbot)
            .where(MensajeChatbot.conversacion_id == conv.id)
            .order_by(MensajeChatbot.fecha, MensajeChatbot.id)
        )
    )


# --- Interpretación ----------------------------------------------------------------------


def _ciudades(db: Session, t: str) -> list[tuple[int, Ciudad]]:
    """Ciudades mencionadas, con su posición en el texto."""
    encontradas: list[tuple[int, Ciudad]] = []
    for c in db.scalars(select(Ciudad)):
        nombres = {normal(c.nombre)} | {alias for alias, codigo in ALIAS.items() if codigo == c.codigo}
        for n in nombres:
            m = re.search(rf"\b{re.escape(n)}\b", t)
            if m:
                encontradas.append((m.start(), c))
                break
    return sorted(encontradas, key=lambda x: x[0])


def _origen_destino(db: Session, t: str) -> tuple[Ciudad | None, Ciudad | None]:
    ciudades = _ciudades(db, t)
    origen = destino = None
    for pos, c in ciudades:
        antes = t[max(0, pos - 6) : pos]
        if re.search(r"\b(de|desde)\s$", antes):
            origen = c
        elif re.search(r"\b(a|hacia|para)\s$", antes):
            destino = c
    restantes = [c for _, c in ciudades if c not in (origen, destino)]
    if destino is None and restantes:
        destino = restantes.pop(0) if origen or len(restantes) == 1 else restantes.pop(1)
    if origen is None and restantes:
        origen = restantes.pop(0)
    return origen, destino


def _fechas(t: str, hoy: date) -> tuple[date | None, date | None]:
    if _tiene(t, "pasado manana"):
        d = hoy + timedelta(days=2)
        return d, d
    if _tiene(t, "manana"):
        d = hoy + timedelta(days=1)
        return d, d
    if _tiene(t, "hoy"):
        return hoy, hoy
    if "fin de semana" in t:
        viernes = hoy + timedelta(days=(4 - hoy.weekday()) % 7)
        return viernes, viernes + timedelta(days=2)
    if "proxima semana" in t or "semana que viene" in t:
        lunes = hoy + timedelta(days=7 - hoy.weekday())
        return lunes, lunes + timedelta(days=6)
    m = re.search(r"\b(\d{1,2})\s+de\s+(" + "|".join(MESES) + r")\b", t)
    if m:
        dia, mes = int(m.group(1)), MESES[m.group(2)]
        try:
            d = date(hoy.year, mes, dia)
        except ValueError:
            return None, None
        if d < hoy:
            d = d.replace(year=hoy.year + 1)
        return d, d
    m = re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", t)
    if m:
        dia, mes = int(m.group(1)), int(m.group(2))
        anio = int(m.group(3)) if m.group(3) else hoy.year
        anio += 2000 if anio < 100 else 0
        try:
            d = date(anio, mes, dia)
        except ValueError:
            return None, None
        if not m.group(3) and d < hoy:
            d = d.replace(year=hoy.year + 1)
        return d, d
    return None, None


def _sugerido(v: Vuelo, motivo: str | None = None) -> VueloSugerido:
    from sqlalchemy.orm import object_session

    db = object_session(v)
    precios = (
        [promociones.precio_vigente(db, v, c) for c in ("PRIMERA", "ECONOMICA")]
        if db
        else [
            v.tarifa("PRIMERA"),
            v.tarifa("ECONOMICA"),
        ]
    )
    return VueloSugerido(
        codigo=v.codigo,
        origen=v.ciudad_origen.nombre,
        destino=v.ciudad_destino.nombre,
        salida_local=salida_local(v),
        precio_desde=float(min(precios)),
        motivo=motivo,
    )


def _buscar(
    db: Session, origen: Ciudad | None, destino: Ciudad | None, desde: date | None, hasta: date | None
) -> list[Vuelo]:
    c_origen = aliased(Ciudad)
    fecha_local = func.date(func.timezone(c_origen.zona_horaria, Vuelo.fecha_hora_salida))
    consulta = (
        select(Vuelo)
        .join(c_origen, c_origen.codigo == Vuelo.origen)
        .where(Vuelo.estado == "PROGRAMADO", Vuelo.fecha_hora_salida > datetime.now(UTC))
        .order_by(Vuelo.fecha_hora_salida)
        .limit(3)
    )
    if origen:
        consulta = consulta.where(Vuelo.origen == origen.codigo)
    if destino:
        consulta = consulta.where(Vuelo.destino == destino.codigo)
    if desde:
        consulta = consulta.where(fecha_local >= desde)
    if hasta:
        consulta = consulta.where(fecha_local <= hasta)
    return list(db.scalars(consulta).unique())


INVITAR = [Accion("Crear una cuenta", "/registro"), Accion("Iniciar sesión", "/login")]


def responder(db: Session, usuario: Usuario | None, texto: str) -> Respuesta:
    t = normal(texto)
    cliente = usuario if usuario is not None and usuario.rol == Rol.CLIENTE else None
    hoy = datetime.now(COLOMBIA).date()
    codigo = re.search(r"\b([a-z]{2}\d{3,})\b", t)

    if not t:
        return Respuesta("Escríbeme qué necesitas.", "VACIO")

    if _tiene(t, "reservar", "reserva", "comprar", "compra", "tiquete", "tiquetes") and not _tiene(
        t, "mis", "cancelar"
    ):
        if cliente is None:
            return Respuesta(
                "Para reservar o comprar necesitas una cuenta de cliente. Mientras tanto puedo ayudarte a buscar vuelos.",
                "RESERVAR_VISITANTE",
                INVITAR,
            )
        if codigo:
            v = db.get(Vuelo, codigo.group(1).upper())
            if v and v.estado == "PROGRAMADO" and v.fecha_hora_salida > datetime.now(UTC):
                return Respuesta(
                    f"Listo. El vuelo {v.codigo} de {v.ciudad_origen.nombre} a {v.ciudad_destino.nombre} sale el "
                    f"{salida_local(v):%d/%m a las %H:%M}. Te llevo a la reserva: allí escoges clase y viajeros.",
                    "RESERVAR",
                    [Accion(f"Reservar {v.codigo}", f"/reservar/{v.codigo}")],
                    [_sugerido(v)],
                )
            return Respuesta(
                "No encuentro ese vuelo disponible. Dime a dónde quieres viajar y lo busco.", "RESERVAR"
            )
        if not _ciudades(db, t):
            return Respuesta(
                "Claro. Dime la ruta, por ejemplo «de Pereira a Cartagena el 20 de diciembre», o el código del vuelo.",
                "RESERVAR",
            )

    if _tiene(t, "recomienda", "recomiendas", "recomendacion", "recomendaciones", "sugerencia", "sugieres"):
        if cliente is None:
            sugerencias = recomendador.mas_comprados(db, None, 3)
            return Respuesta(
                "Estos son de los vuelos más comprados. Con una cuenta te recomiendo según tus viajes.",
                "RECOMENDAR",
                INVITAR[:1],
                [_sugerido(s.vuelo, s.motivo) for s in sugerencias],
            )
        sugerencias = recomendador.recomendar(db, cliente, 3)
        if not sugerencias:
            return Respuesta("Ahora no tengo vuelos para recomendarte.", "RECOMENDAR")
        return Respuesta(
            "Te recomiendo estos vuelos:",
            "RECOMENDAR",
            [Accion("Ver todas mis recomendaciones", "/cliente")],
            [_sugerido(s.vuelo, s.motivo) for s in sugerencias],
        )

    origen, destino = _origen_destino(db, t)
    desde, hasta = _fechas(t, hoy)
    if origen or destino or _tiene(t, "vuelo", "vuelos", "buscar", "busca", "viajar", "viaje"):
        if not (origen or destino):
            return Respuesta(
                "¿A dónde quieres viajar? Dime, por ejemplo, «vuelos de Bogotá a Santa Marta este fin de semana».",
                "BUSCAR",
                [Accion("Abrir el buscador", "/vuelos")],
            )
        vuelos = _buscar(db, origen, destino, desde, hasta)
        if cliente:
            db.add(
                ActividadUsuario(
                    cliente_id=cliente.id,
                    tipo="BUSQUEDA",
                    fecha=datetime.now(UTC),
                    origen=origen.codigo if origen else None,
                    destino=destino.codigo if destino else None,
                    fecha_desde=desde,
                    fecha_hasta=hasta,
                )
            )
        ruta = " ".join(
            p
            for p in (f"de {origen.nombre}" if origen else "", f"a {destino.nombre}" if destino else "")
            if p
        )
        params = "&".join(
            f"{k}={v}"
            for k, v in (
                ("origen", origen.codigo if origen else ""),
                ("destino", destino.codigo if destino else ""),
                ("fecha_desde", desde.isoformat() if desde else ""),
                ("fecha_hasta", hasta.isoformat() if hasta else ""),
            )
            if v
        )
        acciones = [Accion("Ver todos los resultados", f"/vuelos?{params}")]
        if not vuelos:
            return Respuesta(f"No encontré vuelos {ruta} para esas fechas.", "BUSCAR", acciones)
        if cliente:
            acciones += [Accion(f"Reservar {v.codigo}", f"/reservar/{v.codigo}") for v in vuelos[:2]]
            cola = "Toca uno para reservarlo."
        else:
            acciones += INVITAR[:1]
            cola = "Para reservar necesitas una cuenta."
        return Respuesta(
            f"Encontré estos vuelos {ruta}. {cola}", "BUSCAR", acciones, [_sugerido(v) for v in vuelos]
        )

    if _tiene(t, "hola", "buenas", "buenos", "hey", "saludos"):
        nombre = cliente.perfil.nombres.split()[0] if cliente and cliente.perfil else None
        return Respuesta(
            (f"Hola, {nombre}. " if nombre else "Hola. ")
            + "Puedo buscar vuelos, recomendarte destinos"
            + (", llevarte a reservar o comprar." if cliente else " y contarte cómo reservar."),
            "SALUDO",
        )
    if _tiene(t, "checkin", "check") or "check in" in t or "pasabordo" in t:
        return Respuesta(
            "El check-in se hace con el código de reserva o el documento del viajero y su apellido. Al confirmarlo te "
            "enviamos el pasabordo en PDF al correo.",
            "CHECKIN",
            [Accion("Hacer check-in", "/checkin")],
        )
    if _tiene(t, "cancelar", "cancelacion", "mis", "historial", "reembolso"):
        if cliente is None:
            return Respuesta("Para ver o cancelar tus compras inicia sesión.", "MIS_RESERVAS", INVITAR[1:])
        return Respuesta(
            "En Mis reservas ves todas tus reservas y compras. Una compra se cancela hasta 1 hora antes en vuelos "
            "nacionales y 3 horas antes en internacionales, con reembolso del 100 % al monedero.",
            "MIS_RESERVAS",
            [Accion("Ir a mis reservas", "/cliente/reservas")],
        )
    if _tiene(t, "promocion", "promociones", "oferta", "ofertas", "descuento", "noticias"):
        return Respuesta(
            "Las promociones vigentes están en Noticias.",
            "PROMOCIONES",
            [Accion("Ver noticias", "/noticias")],
        )
    if _tiene(t, "gracias", "chao", "adios"):
        return Respuesta("Con gusto. Aquí estoy si necesitas algo más.", "DESPEDIDA")
    if _tiene(t, "ayuda", "puedes", "opciones", "menu"):
        return Respuesta(
            "Puedo buscar vuelos («vuelos de Cali a Bogotá mañana»), recomendarte destinos, explicarte el check-in "
            + ("y llevarte a reservar o comprar." if cliente else "y contarte cómo reservar."),
            "AYUDA",
        )
    return Respuesta(
        "No te entendí. Prueba con «vuelos de Pereira a Cartagena», «recomiéndame un vuelo» o «¿cómo hago el check-in?».",
        "NO_ENTENDIDO",
    )


def conversar(
    db: Session, usuario: Usuario | None, sesion_id: str, texto: str
) -> tuple[ConversacionChatbot, Respuesta]:
    conv = conversacion(db, usuario, sesion_id)
    ahora = datetime.now(UTC)
    db.add(MensajeChatbot(conversacion_id=conv.id, emisor="USUARIO", texto=texto[:1000], fecha=ahora))
    respuesta = responder(db, usuario, texto)
    db.add(
        MensajeChatbot(
            conversacion_id=conv.id,
            emisor="ASISTENTE",
            texto=respuesta.texto,
            intencion=respuesta.intencion,
            fecha=ahora + timedelta(microseconds=1),
        )
    )
    db.flush()
    return conv, respuesta
