"""Esquemas de entrada y salida de la API."""

import re
import uuid
from datetime import date, datetime, time
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

from app.catalogos import lugares

TipoDocumento = Literal["CEDULA", "PASAPORTE"]
Genero = Literal["FEMENINO", "MASCULINO", "OTRO"]

Documento = Annotated[str, Field(pattern=r"^[A-Za-z0-9]{4,20}$")]
NombreUsuario = Annotated[str, Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9._-]+$")]
# RF-62: el cambio de contraseña no tiene restricciones adicionales; solo se exige que no esté vacía.
Contrasena = Annotated[str, Field(min_length=1, max_length=128)]


def _texto(maximo: int):
    return Annotated[str, Field(min_length=1, max_length=maximo)]


EDAD_MAXIMA = 120
EDAD_MINIMA_CUENTA = 18


def _edad(nacimiento: date, hoy: date) -> int:
    return hoy.year - nacimiento.year - ((hoy.month, hoy.day) < (nacimiento.month, nacimiento.day))


def _nacimiento_posible(v: date) -> date:
    hoy = date.today()
    if v >= hoy:
        raise ValueError("La fecha de nacimiento debe ser anterior a hoy.")
    if _edad(v, hoy) > EDAD_MAXIMA:
        raise ValueError(f"La fecha de nacimiento no es válida (más de {EDAD_MAXIMA} años).")
    return v


def _nacimiento_adulto(v: date) -> date:
    v = _nacimiento_posible(v)
    if _edad(v, date.today()) < EDAD_MINIMA_CUENTA:
        raise ValueError("Debes ser mayor de edad para tener una cuenta.")
    return v


def _texto_con_letras(minimo: int):
    def _validar(v: str) -> str:
        v = " ".join(v.split())
        if sum(c.isalpha() for c in v) < minimo:
            raise ValueError(f"Escribe un texto con sentido (al menos {minimo} letras).")
        return v

    return AfterValidator(_validar)


_LETRAS_NOMBRE = re.compile(r"^[A-Za-zÁÉÍÓÚÜÑáéíóúüñÀ-ÖØ-öø-ÿ][A-Za-zÁÉÍÓÚÜÑáéíóúüñÀ-ÖØ-öø-ÿ' .-]*$")


def _nombre_persona(v: str) -> str:
    v = " ".join(v.split())
    letras = sum(c.isalpha() for c in v)
    if not _LETRAS_NOMBRE.match(v) or letras < 2:
        raise ValueError("Escribe solo letras (sin números ni símbolos).")
    return v


def _lugar(v: str) -> str:
    lugar = lugares.normalizar(v)
    if lugar is None:
        raise ValueError("Elige un municipio de Colombia o un país de la lista.")
    return lugar


def _direccion(v: str) -> str:
    v = " ".join(v.split())
    if len(v) < 5 or not any(c.isalpha() for c in v):
        raise ValueError("Escribe una dirección válida (por ejemplo: Calle 19 # 8-34).")
    return v


def _url_imagen(v: str | None) -> str | None:
    if not v:
        return None
    if not re.match(r"^https?://[^\s/]+\.[^\s]+$", v):
        raise ValueError("La imagen debe ser un enlace que empiece por http:// o https://.")
    return v


Nacimiento = Annotated[date, AfterValidator(_nacimiento_posible)]
NacimientoAdulto = Annotated[date, AfterValidator(_nacimiento_adulto)]
NombrePersona = Annotated[str, Field(min_length=2, max_length=80), AfterValidator(_nombre_persona)]
ImagenUrl = Annotated[str | None, Field(default=None, max_length=300), AfterValidator(_url_imagen)]


class _Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


# --- Usuarios ---------------------------------------------------------------------


class DatosPerfilEditables(_Entrada):
    nombres: NombrePersona
    apellidos: NombrePersona
    fecha_nacimiento: NacimientoAdulto
    lugar_nacimiento: Annotated[str, Field(min_length=1, max_length=100), AfterValidator(_lugar)]
    direccion_facturacion: Annotated[str, Field(min_length=1, max_length=200), AfterValidator(_direccion)]
    genero: Genero
    correo: EmailStr
    imagen_url: ImagenUrl = None


class PerfilNuevo(DatosPerfilEditables):
    documento: Documento
    tipo_documento: TipoDocumento

    @model_validator(mode="after")
    def _documento_segun_tipo(self):
        if self.tipo_documento == "CEDULA" and not re.fullmatch(r"[0-9]{6,10}", self.documento):
            raise ValueError("documento:La cédula debe tener entre 6 y 10 dígitos, sin letras.")
        if self.tipo_documento == "PASAPORTE" and len(self.documento) < 5:
            raise ValueError("documento:El pasaporte debe tener al menos 5 caracteres.")
        return self


class RegistroCliente(PerfilNuevo):
    nombre_usuario: NombreUsuario
    contrasena: Contrasena


class PerfilSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    documento: str
    tipo_documento: str
    nombres: str
    apellidos: str
    fecha_nacimiento: date
    lugar_nacimiento: str
    direccion_facturacion: str
    genero: str
    correo: str
    imagen_url: str | None


class UsuarioSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    nombre_usuario: str
    rol: str


class UsuarioDetalle(UsuarioSalida):
    perfil: PerfilSalida | None = None
    perfil_completo: bool = False


class Credenciales(_Entrada):
    nombre_usuario: Annotated[str, Field(min_length=1, max_length=50)]
    contrasena: Annotated[str, Field(min_length=1, max_length=128)]


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    usuario: UsuarioSalida


class CambioContrasena(_Entrada):
    actual: Contrasena
    nueva: Contrasena
    confirmacion: Contrasena


class AdministradorNuevo(_Entrada):
    nombre_usuario: NombreUsuario
    contrasena: Contrasena


class AdministradorSalida(UsuarioSalida):
    fecha_creacion: datetime
    activo: bool


# --- Vuelos -----------------------------------------------------------------------


class CiudadSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    codigo: str
    nombre: str
    pais: str
    zona_horaria: str
    es_capital_nacional: bool
    origen_internacional: bool
    destino_internacional: bool


class CiudadCorta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    codigo: str
    nombre: str
    pais: str


# Tope razonable para una tarifa en pesos: evita valores absurdos como 999.999.999.999.
TARIFA_MAXIMA = Decimal("50000000")
Dinero = Annotated[Decimal, Field(gt=0, le=TARIFA_MAXIMA, max_digits=14, decimal_places=2)]


class VueloNuevo(_Entrada):
    origen: Annotated[str, Field(min_length=3, max_length=5)]
    destino: Annotated[str, Field(min_length=3, max_length=5)]
    fecha_salida: date
    hora_salida: time
    tarifa_primera: Dinero
    tarifa_economica: Dinero
    imagen_url: ImagenUrl = None

    @model_validator(mode="after")
    def _primera_mas_cara(self):
        if self.tarifa_primera <= self.tarifa_economica:
            raise ValueError("tarifa_primera:La tarifa de primera clase debe ser mayor que la económica.")
        return self


class VueloEdicion(_Entrada):
    """Edición parcial (RF-08): fecha, hora, ruta o tarifas. El código no se edita."""

    origen: Annotated[str, Field(min_length=3, max_length=5)] | None = None
    destino: Annotated[str, Field(min_length=3, max_length=5)] | None = None
    fecha_salida: date | None = None
    hora_salida: time | None = None
    tarifa_primera: Dinero | None = None
    tarifa_economica: Dinero | None = None
    imagen_url: ImagenUrl = None


class TarifasSalida(BaseModel):
    primera: Decimal
    economica: Decimal


class DisponibilidadSalida(BaseModel):
    primera: int
    economica: int


class VueloSalida(BaseModel):
    codigo: str
    tipo: str
    origen: CiudadCorta
    destino: CiudadCorta
    salida_local: datetime = Field(description="Fecha y hora de salida en la hora local del origen")
    salida_utc: datetime
    duracion_min: int
    llegada_local: datetime = Field(description="Fecha y hora de llegada en la hora local del destino")
    estado: str
    imagen_url: str
    tarifas: TarifasSalida
    precios: TarifasSalida | None = Field(
        default=None, description="Tarifas con la promoción vigente aplicada"
    )
    disponibles: DisponibilidadSalida
    editable: bool
    cancelacion: "CancelacionSalida | None" = None


class ResultadoBusqueda(BaseModel):
    total: int
    vuelos: list[VueloSalida]


# --- Noticias ---------------------------------------------------------------------


class NoticiaSalida(BaseModel):
    id: uuid.UUID
    tipo: str
    titulo: str
    imagen_url: str
    precio_unitario: Decimal
    fecha_publicacion: datetime
    vuelo_codigo: str
    origen: CiudadCorta
    destino: CiudadCorta
    salida_local: datetime
    llegada_local: datetime


class ActividadSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    tipo: str
    fecha: datetime
    origen: str | None
    destino: str | None
    fecha_desde: date | None
    fecha_hasta: date | None
    precio_min: Decimal | None
    precio_max: Decimal | None
    pasajeros: int | None


# --- Iteración 2: reserva, compra y monedero ---------------------------------------

Clase = Literal["PRIMERA", "ECONOMICA"]


def _telefono(v: str) -> str:
    digitos = v.replace(" ", "").replace("-", "")
    if digitos.startswith("+"):
        valido = digitos[1:].isdigit() and 8 <= len(digitos) - 1 <= 15 and not digitos.startswith("+0")
    else:
        # Colombia: celulares de 10 dígitos que empiezan por 3 y fijos de 10 que empiezan por 60.
        valido = digitos.isdigit() and len(digitos) == 10 and (digitos[0] == "3" or digitos[:2] == "60")
    if not valido or len(set(digitos.lstrip("+"))) == 1:
        raise ValueError(
            "Escribe un celular de 10 dígitos (3xx…), un fijo (60x…) o un número internacional con +."
        )
    return v


Telefono = Annotated[str, Field(min_length=7, max_length=20), AfterValidator(_telefono)]


class PasajeroEntrada(_Entrada):
    """RF-16: datos de cada viajero."""

    documento: Documento
    nombres: NombrePersona
    apellidos: NombrePersona
    fecha_nacimiento: Nacimiento
    genero: Genero
    telefono: Telefono
    correo: EmailStr
    nombre_contacto: Annotated[str, Field(min_length=2, max_length=120), AfterValidator(_nombre_persona)]
    telefono_contacto: Telefono


class ReservaNueva(_Entrada):
    vuelo_codigo: Annotated[str, Field(min_length=3, max_length=10)]
    vuelo_regreso_codigo: Annotated[str, Field(min_length=3, max_length=10)] | None = None
    clase: Clase
    pasajeros: Annotated[list[PasajeroEntrada], Field(min_length=1, max_length=5)]


class PagoNuevo(_Entrada):
    reservas: Annotated[
        list[Annotated[str, Field(min_length=6, max_length=6)]], Field(min_length=1, max_length=20)
    ]


class TiqueteSalida(BaseModel):
    id: uuid.UUID
    vuelo_codigo: str
    origen: CiudadCorta
    destino: CiudadCorta
    tipo_vuelo: str
    salida_local: datetime
    llegada_local: datetime
    pasajero_documento: str
    pasajero_nombre: str
    silla: int
    fila: int
    columna: str
    posicion: str
    clase: str
    precio: Decimal
    estado: str
    checkin: str
    pasajero_registrado: bool = False
    cambio_silla_usado: bool = False
    puede_cambiar_silla: bool = False
    puede_checkin: bool = False


class TramoSalida(BaseModel):
    vuelo_codigo: str
    tipo_vuelo: str
    origen: CiudadCorta
    destino: CiudadCorta
    salida_local: datetime
    llegada_local: datetime
    duracion_min: int
    clase: str
    viajeros: int
    precio_unitario: Decimal
    subtotal: Decimal


class ReservaResumen(BaseModel):
    codigo: str
    estado: str
    tipo_trayecto: str
    clase: str
    tramos: list[TramoSalida]
    viajeros: int
    total: Decimal
    fecha_creacion: datetime
    fecha_expiracion: datetime | None
    en_carrito: bool
    puede_pagar: bool
    puede_cancelar: bool
    limite_cancelacion: datetime | None
    decision_pendiente: bool = False


class AfectacionSalida(BaseModel):
    vuelo_codigo: str
    tipo: str
    causal: str | None
    fecha_cancelacion: datetime
    decision: str
    limite_decision: datetime
    reserva_nueva: str | None = None


class ReservaDetalle(ReservaResumen):
    tiquetes: list[TiqueteSalida]
    pago_fecha: datetime | None = None
    reembolso: Decimal | None = None
    reembolso_fecha: datetime | None = None
    reembolso_motivo: str | None = None
    afectacion: AfectacionSalida | None = None
    reprogramada_desde: str | None = None


class CarritoSalida(BaseModel):
    reservas: list[ReservaResumen]
    total: Decimal
    saldo: Decimal


class PagoSalida(BaseModel):
    id: uuid.UUID
    monto_total: Decimal
    fecha: datetime
    reservas: list[str]
    saldo: Decimal


def franquicia_de(numero: str) -> str | None:
    """Franquicia según el prefijo (IIN) y la longitud del número."""
    n, largo = numero, len(numero)
    if n.startswith("4") and largo in (13, 16, 19):
        return "VISA"
    if (51 <= int(n[:2]) <= 55 or 2221 <= int(n[:4]) <= 2720) and largo == 16:
        return "MASTERCARD"
    if n[:2] in ("34", "37") and largo == 15:
        return "AMERICAN EXPRESS"
    if (n[:2] in ("36", "38", "39") or 300 <= int(n[:3]) <= 305) and largo in (14, 16):
        return "DINERS"
    return None


class TarjetaNueva(_Entrada):
    tipo: Literal["CREDITO", "DEBITO"]
    franquicia: Literal["VISA", "MASTERCARD", "AMERICAN EXPRESS", "DINERS"]
    titular: Annotated[str, Field(min_length=2, max_length=120), AfterValidator(_nombre_persona)]
    numero: Annotated[str, Field(min_length=13, max_length=23)]
    vencimiento: Annotated[str, Field(pattern=r"^(0[1-9]|1[0-2])/[0-9]{2}$")]

    @field_validator("numero")
    @classmethod
    def _luhn(cls, v: str) -> str:
        digitos = v.replace(" ", "").replace("-", "")
        if not digitos.isdigit() or not 13 <= len(digitos) <= 19:
            raise ValueError("El número de la tarjeta debe tener entre 13 y 19 dígitos.")
        suma = 0
        for i, d in enumerate(reversed(digitos)):
            n = int(d)
            if i % 2 == 1:
                n = n * 2 - 9 if n > 4 else n * 2
            suma += n
        if suma % 10:
            raise ValueError("El número de la tarjeta no es válido.")
        return digitos

    @field_validator("vencimiento")
    @classmethod
    def _vigente(cls, v: str) -> str:
        mes, anio = int(v[:2]), 2000 + int(v[3:])
        hoy = date.today()
        if (anio, mes) < (hoy.year, hoy.month):
            raise ValueError("La tarjeta está vencida.")
        if anio > hoy.year + 20:
            raise ValueError("La fecha de vencimiento no es válida.")
        return v

    @model_validator(mode="after")
    def _franquicia_del_numero(self):
        if franquicia_de(self.numero) != self.franquicia:
            raise ValueError("franquicia:El número de la tarjeta no corresponde a la franquicia escogida.")
        return self


class TarjetaSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tipo: str
    franquicia: str
    titular: str
    ultimos_digitos: str
    vencimiento: str


class MovimientoSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tipo: str
    monto: Decimal
    fecha: datetime
    saldo_resultante: Decimal
    descripcion: str | None


class MonederoSalida(BaseModel):
    saldo: Decimal
    tarjetas: list[TarjetaSalida]
    movimientos: list[MovimientoSalida]


class AjusteSaldo(_Entrada):
    saldo: Annotated[Decimal, Field(ge=0, le=Decimal("100000000"), max_digits=14, decimal_places=2)]


# --- Iteración 3 -----------------------------------------------------------------------


class CancelacionSalida(BaseModel):
    tipo: str
    causal: str | None
    fecha: datetime
    observacion: str | None
    afectadas: int = 0
    pendientes: int = 0


class PromocionNueva(_Entrada):
    clase: Clase
    tipo_descuento: Literal["PORCENTAJE", "VALOR_FIJO"]
    valor: Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)]
    fecha_inicio: date
    fecha_fin: date


class PromocionSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    vuelo_codigo: str
    clase: str
    tipo_descuento: str
    valor: Decimal
    fecha_inicio: datetime
    fecha_fin: datetime
    activa: bool
    descripcion: str = ""
    precio_promocion: Decimal = Decimal(0)
    vigente: bool = False


class CancelacionOrdinaria(_Entrada):
    motivo: Annotated[str, Field(min_length=1, max_length=300), _texto_con_letras(5)]
    sin_ventas: bool = False


class CancelacionFuerzaMayor(_Entrada):
    causal_id: Annotated[int, Field(ge=1, le=32767)]
    observacion: Annotated[str | None, Field(default=None, max_length=300)] = None

    @field_validator("observacion")
    @classmethod
    def _vacia_es_nula(cls, v: str | None) -> str | None:
        return " ".join(v.split()) or None if v else None


class CausalSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nombre: str
    descripcion: str | None
    activa: bool
    usos: int = 0


class CausalNueva(_Entrada):
    nombre: Annotated[str, Field(min_length=3, max_length=60), _texto_con_letras(3)]
    descripcion: Annotated[str | None, Field(default=None, max_length=200)] = None


class CausalEdicion(_Entrada):
    nombre: Annotated[str | None, Field(default=None, min_length=3, max_length=60), _texto_con_letras(3)] = (
        None
    )
    descripcion: Annotated[str | None, Field(default=None, max_length=200)] = None
    activa: bool | None = None


class AccesoCheckin(_Entrada):
    """Datos del check-in rápido: código de reserva o documento, y el apellido del viajero."""

    apellido: Annotated[str, Field(min_length=2, max_length=80)]
    codigo: Annotated[str | None, Field(default=None, pattern=r"^[A-Za-z0-9]{6}$")] = None
    documento: Annotated[str | None, Field(default=None, min_length=4, max_length=20)] = None


class AccesoTiquete(AccesoCheckin):
    tiquete_id: uuid.UUID


class CambioSillaRapido(AccesoTiquete):
    silla: Annotated[int, Field(ge=1, le=999)]


class SillaNueva(_Entrada):
    silla: Annotated[int, Field(ge=1, le=999)]


class CheckinCompra(_Entrada):
    vuelo_codigo: Annotated[str, Field(min_length=3, max_length=10)]


class SillaMapaSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    numero: int
    fila: int
    columna: str
    posicion: str
    clase: str
    ocupada: bool
    propia: bool


class MapaSalida(BaseModel):
    tiquete: TiqueteSalida
    columnas: str
    sillas: list[SillaMapaSalida]
    motivo_no_disponible: str | None


class ReprogramacionNueva(_Entrada):
    vuelo_codigo: Annotated[str, Field(min_length=3, max_length=10)]


# --- Iteración 4 -----------------------------------------------------------------------


class SuscripcionSalida(BaseModel):
    activa: bool
    fecha_alta: datetime | None
    puede_suscribirse: bool
    motivo: str | None = None


class NotificacionSalida(BaseModel):
    id: uuid.UUID
    titulo: str
    tipo: str
    vuelo_codigo: str
    precio_unitario: Decimal
    fecha: datetime
    leida: bool


class BandejaNotificaciones(BaseModel):
    sin_leer: int
    notificaciones: list[NotificacionSalida]


class MensajeNuevo(_Entrada):
    texto: Annotated[str, Field(min_length=1, max_length=2000)]


class ConversacionNueva(MensajeNuevo):
    asunto: Annotated[str, Field(min_length=3, max_length=150), _texto_con_letras(3)]


class MensajeSalida(BaseModel):
    id: uuid.UUID
    texto: str
    fecha: datetime
    autor: str
    de_administracion: bool
    leido: bool


class ConversacionResumen(BaseModel):
    id: uuid.UUID
    asunto: str
    cliente: str
    fecha_inicio: datetime
    ultimo_mensaje: str
    fecha_ultimo: datetime
    sin_responder: bool
    sin_leer: int


class ConversacionDetalle(ConversacionResumen):
    mensajes: list[MensajeSalida]


class RecomendacionSalida(BaseModel):
    vuelo: VueloSalida
    motivo: str
    puntaje: float


class ChatbotEntrada(_Entrada):
    sesion_id: Annotated[str, Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]
    texto: Annotated[str, Field(min_length=1, max_length=500)]


class AccionChatbot(BaseModel):
    etiqueta: str
    url: str


class VueloChatbot(BaseModel):
    codigo: str
    origen: str
    destino: str
    salida_local: datetime
    precio_desde: float
    motivo: str | None = None


class MensajeChatbotSalida(BaseModel):
    emisor: str
    texto: str
    fecha: datetime
    acciones: list[AccionChatbot] = []
    vuelos: list[VueloChatbot] = []


class ChatbotSalida(BaseModel):
    contexto: str
    mensajes: list[MensajeChatbotSalida]


VueloSalida.model_rebuild()
ResultadoBusqueda.model_rebuild()
RecomendacionSalida.model_rebuild()
