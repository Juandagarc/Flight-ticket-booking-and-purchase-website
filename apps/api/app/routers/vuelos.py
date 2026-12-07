"""HU-006 Programación (CU-06), HU-007 Edición (CU-08) y HU-008 Búsqueda de vuelos (CU-20, CU-21)."""

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session, aliased

from app.db import get_db
from app.deps import requiere_administrador, reservas_al_dia, usuario_opcional
from app.errores import ErrorNegocio
from app.models import (
    ActividadUsuario,
    AfectacionVuelo,
    CancelacionVuelo,
    Ciudad,
    Promocion,
    Rol,
    Tarifa,
    Usuario,
    Vuelo,
)
from app.schemas import (
    CancelacionFuerzaMayor,
    CancelacionOrdinaria,
    CancelacionSalida,
    CiudadCorta,
    CiudadSalida,
    DisponibilidadSalida,
    PromocionNueva,
    PromocionSalida,
    ResultadoBusqueda,
    TarifasSalida,
    VueloEdicion,
    VueloNuevo,
    VueloSalida,
)
from app.services import notificaciones, operacion, promociones
from app.services import vuelos as reglas

router = APIRouter(tags=["Vuelos"])


def a_salida(vuelo: Vuelo, ocupados: dict[str, int], promos: dict | None = None) -> VueloSalida:
    promos = promos or {}
    primera, economica = vuelo.tarifa("PRIMERA"), vuelo.tarifa("ECONOMICA")
    return VueloSalida(
        codigo=vuelo.codigo,
        tipo=vuelo.tipo,
        origen=CiudadCorta.model_validate(vuelo.ciudad_origen),
        destino=CiudadCorta.model_validate(vuelo.ciudad_destino),
        salida_local=reglas.salida_local(vuelo),
        salida_utc=vuelo.fecha_hora_salida.astimezone(UTC),
        duracion_min=vuelo.duracion_min,
        llegada_local=vuelo.llegada_local,
        estado=vuelo.estado,
        imagen_url=vuelo.imagen_url,
        tarifas=TarifasSalida(primera=primera, economica=economica),
        precios=TarifasSalida(
            primera=promociones.precio_con_descuento(primera, promos.get((vuelo.codigo, "PRIMERA"))),
            economica=promociones.precio_con_descuento(economica, promos.get((vuelo.codigo, "ECONOMICA"))),
        ),
        disponibles=DisponibilidadSalida(**reglas.disponibles(vuelo, ocupados)),
        editable=reglas.es_editable(vuelo, ocupados),
    )


def _salidas(db: Session, vuelos: list[Vuelo]) -> list[VueloSalida]:
    codigos = [v.codigo for v in vuelos]
    ocupacion = reglas.tiquetes_vigentes(db, codigos)
    promos = promociones.vigentes(db, codigos)
    salidas = [a_salida(v, ocupacion.get(v.codigo, {}), promos) for v in vuelos]
    cancelados = [v.codigo for v in vuelos if v.estado == "CANCELADO"]
    if cancelados:
        resumen = {
            c.vuelo_codigo: c
            for c in db.scalars(select(CancelacionVuelo).where(CancelacionVuelo.vuelo_codigo.in_(cancelados)))
        }
        conteo: dict[str, tuple[int, int]] = {}
        for codigo, total, pendientes in db.execute(
            select(
                CancelacionVuelo.vuelo_codigo,
                func.count(AfectacionVuelo.id),
                func.count(AfectacionVuelo.id).filter(AfectacionVuelo.decision == "PENDIENTE"),
            )
            .join(AfectacionVuelo, AfectacionVuelo.cancelacion_id == CancelacionVuelo.id)
            .where(CancelacionVuelo.vuelo_codigo.in_(cancelados))
            .group_by(CancelacionVuelo.vuelo_codigo)
        ):
            conteo[codigo] = (total, pendientes)
        for sal in salidas:
            c = resumen.get(sal.codigo)
            if c:
                total, pendientes = conteo.get(sal.codigo, (0, 0))
                sal.cancelacion = CancelacionSalida(
                    tipo=c.tipo,
                    causal=c.causal.nombre if c.causal else None,
                    fecha=c.fecha,
                    observacion=c.observacion,
                    afectadas=total,
                    pendientes=pendientes,
                )
    return salidas


def _vuelo_o_404(db: Session, codigo: str) -> Vuelo:
    vuelo = db.get(Vuelo, codigo.upper())
    if vuelo is None:
        raise ErrorNegocio(404, "VUELO_NO_ENCONTRADO", "El vuelo no existe.")
    return vuelo


# --- Catálogo -------------------------------------------------------------------


@router.get("/ciudades", response_model=list[CiudadSalida], tags=["Catálogo"])
def listar_ciudades(db: Session = Depends(get_db)):
    """Catálogo de ciudades (CU-07): 32 capitales y las ciudades internacionales permitidas."""
    return db.scalars(select(Ciudad).order_by(Ciudad.nombre)).all()


# --- Administración --------------------------------------------------------------


@router.post("/vuelos", response_model=VueloSalida, status_code=status.HTTP_201_CREATED)
def programar_vuelo(
    datos: VueloNuevo,
    admin: Usuario = Depends(requiere_administrador),
    db: Session = Depends(get_db),
):
    """Programa un vuelo directo. El código, el tiempo y la llegada los calcula el sistema.

    Al guardarse, el vuelo se publica en Noticias (CU-16) y se avisa a los suscriptores (CU-17).
    """
    ruta = reglas.calcular_ruta(db, datos.origen, datos.destino, datos.fecha_salida, datos.hora_salida)
    vuelo = Vuelo(
        codigo=reglas.siguiente_codigo(db),
        tipo=ruta.tipo,
        origen=ruta.origen.codigo,
        destino=ruta.destino.codigo,
        fecha_hora_salida=ruta.salida,
        duracion_min=ruta.duracion,
        llegada_local=ruta.llegada,
        estado="PROGRAMADO",
        imagen_url=datos.imagen_url or reglas.imagen_por_defecto(ruta.destino),
        administrador_id=admin.id,
        tarifas=[
            Tarifa(clase="PRIMERA", valor=datos.tarifa_primera),
            Tarifa(clase="ECONOMICA", valor=datos.tarifa_economica),
        ],
    )
    db.add(vuelo)
    db.flush()
    db.refresh(vuelo)
    noticia = notificaciones.publicar_vuelo(db, vuelo)
    notificaciones.avisar_suscriptores(db, vuelo, noticia)
    db.commit()
    return a_salida(vuelo, {})


@router.get("/vuelos/gestion", response_model=list[VueloSalida], dependencies=[Depends(reservas_al_dia)])
def listar_para_gestion(
    estado: str | None = None,
    _: Usuario = Depends(requiere_administrador),
    db: Session = Depends(get_db),
):
    """Hub de gestión de vuelos (pantalla 26): todos los vuelos con su estado y si se editan."""
    consulta = select(Vuelo).order_by(Vuelo.fecha_hora_salida)
    if estado:
        if estado.upper() not in ("PROGRAMADO", "REALIZADO", "CANCELADO"):
            raise ErrorNegocio(422, "FILTRO_INVALIDO", "Estado no válido.", "estado")
        consulta = consulta.where(Vuelo.estado == estado.upper())
    return _salidas(db, list(db.scalars(consulta).unique()))


@router.get("/vuelos/realizados", response_model=list[VueloSalida], dependencies=[Depends(reservas_al_dia)])
def vuelos_realizados(
    desde: date | None = None,
    hasta: date | None = None,
    origen: str | None = None,
    destino: str | None = None,
    _: Usuario = Depends(requiere_administrador),
    db: Session = Depends(get_db),
):
    """HU-026 · CU-13: vuelos realizados, filtrados por fechas (salida local) y ruta."""
    if desde and hasta and desde > hasta:
        raise ErrorNegocio(
            422, "RANGO_FECHAS_INVALIDO", "La fecha inicial no puede ser posterior a la final.", "hasta"
        )
    c_origen = aliased(Ciudad)
    fecha_local = func.date(func.timezone(c_origen.zona_horaria, Vuelo.fecha_hora_salida))
    consulta = (
        select(Vuelo)
        .join(c_origen, c_origen.codigo == Vuelo.origen)
        .where(Vuelo.estado == "REALIZADO")
        .order_by(Vuelo.fecha_hora_salida.desc())
    )
    if desde:
        consulta = consulta.where(fecha_local >= desde)
    if hasta:
        consulta = consulta.where(fecha_local <= hasta)
    if origen:
        consulta = consulta.where(Vuelo.origen == origen.upper())
    if destino:
        consulta = consulta.where(Vuelo.destino == destino.upper())
    return _salidas(db, list(db.scalars(consulta).unique()))


@router.put("/vuelos/{codigo}", response_model=VueloSalida, dependencies=[Depends(reservas_al_dia)])
def editar_vuelo(
    codigo: str,
    datos: VueloEdicion,
    _: Usuario = Depends(requiere_administrador),
    db: Session = Depends(get_db),
):
    """Edita fecha, hora, ruta o tarifas de un vuelo que no ha sucedido y sin tiquetes (RF-08)."""
    vuelo = _vuelo_o_404(db, codigo)
    ocupados = reglas.tiquetes_vigentes(db, [vuelo.codigo]).get(vuelo.codigo, {})
    if not reglas.es_editable(vuelo, ocupados):
        raise ErrorNegocio(
            409,
            "VUELO_NO_EDITABLE",
            "Este vuelo ya no se puede editar: ya ocurrió, no está programado o tiene tiquetes vendidos.",
        )

    cambios = datos.model_dump(exclude_unset=True)
    actual_local = reglas.salida_local(vuelo)
    origen = cambios.get("origen") or vuelo.origen
    destino = cambios.get("destino") or vuelo.destino
    fecha = cambios.get("fecha_salida") or actual_local.date()
    hora = cambios.get("hora_salida") or actual_local.time()

    if {"origen", "destino", "fecha_salida", "hora_salida"} & cambios.keys():
        ruta = reglas.calcular_ruta(db, origen, destino, fecha, hora)
        imagen_era_por_defecto = vuelo.imagen_url == reglas.imagen_por_defecto(vuelo.ciudad_destino)
        vuelo.tipo = ruta.tipo
        vuelo.origen = ruta.origen.codigo
        vuelo.destino = ruta.destino.codigo
        vuelo.fecha_hora_salida = ruta.salida
        vuelo.duracion_min = ruta.duracion
        vuelo.llegada_local = ruta.llegada
        if imagen_era_por_defecto and "imagen_url" not in cambios:
            vuelo.imagen_url = reglas.imagen_por_defecto(ruta.destino)
    if cambios.get("imagen_url"):
        vuelo.imagen_url = cambios["imagen_url"]
    primera = cambios.get("tarifa_primera") or vuelo.tarifa("PRIMERA")
    economica = cambios.get("tarifa_economica") or vuelo.tarifa("ECONOMICA")
    if primera <= economica:
        raise ErrorNegocio(
            422,
            "TARIFAS_INVALIDAS",
            "La tarifa de primera clase debe ser mayor que la económica.",
            "tarifa_primera",
        )
    for clase, campo in (("PRIMERA", "tarifa_primera"), ("ECONOMICA", "tarifa_economica")):
        if campo in cambios and cambios[campo] is not None:
            next(t for t in vuelo.tarifas if t.clase == clase).valor = cambios[campo]

    db.flush()
    db.expire(vuelo, ["ciudad_origen", "ciudad_destino", "configuracion"])
    notificaciones.actualizar_noticias_del_vuelo(db, vuelo)
    db.commit()
    db.refresh(vuelo)
    return a_salida(vuelo, {})


# --- Búsqueda pública ------------------------------------------------------------


@router.get("/vuelos/buscar", response_model=ResultadoBusqueda, dependencies=[Depends(reservas_al_dia)])
def buscar_vuelos(
    origen: str | None = None,
    destino: str | None = None,
    fecha_desde: date | None = None,
    fecha_hasta: date | None = None,
    precio_min: Annotated[Decimal | None, Query(ge=0)] = None,
    precio_max: Annotated[Decimal | None, Query(ge=0)] = None,
    pasajeros: Annotated[int | None, Query(ge=1, le=5)] = None,
    usuario: Usuario | None = Depends(usuario_opcional),
    db: Session = Depends(get_db),
):
    """Búsqueda por origen, destino, rango de fechas, rango de precios y pasajeros (RF-68).

    Cada filtro funciona solo o combinado. Las fechas se comparan con la fecha local de salida
    en la ciudad de origen. Un vuelo cumple el rango de precios si alguna de sus tarifas cae en él.
    Solo se listan vuelos programados que aún no salen, ordenados por fecha de salida (RF-69).
    """
    if fecha_desde and fecha_hasta and fecha_desde > fecha_hasta:
        raise ErrorNegocio(
            422, "RANGO_FECHAS_INVALIDO", "La fecha inicial no puede ser posterior a la final.", "fecha_hasta"
        )
    if precio_min is not None and precio_max is not None and precio_min > precio_max:
        raise ErrorNegocio(
            422, "RANGO_PRECIOS_INVALIDO", "El precio mínimo no puede superar al máximo.", "precio_max"
        )

    c_origen = aliased(Ciudad)
    consulta = (
        select(Vuelo)
        .join(c_origen, c_origen.codigo == Vuelo.origen)
        .where(Vuelo.estado == "PROGRAMADO", Vuelo.fecha_hora_salida > datetime.now(UTC))
        .order_by(Vuelo.fecha_hora_salida)
    )
    if origen:
        consulta = consulta.where(Vuelo.origen == origen.upper())
    if destino:
        consulta = consulta.where(Vuelo.destino == destino.upper())
    fecha_local = func.date(func.timezone(c_origen.zona_horaria, Vuelo.fecha_hora_salida))
    if fecha_desde:
        consulta = consulta.where(fecha_local >= fecha_desde)
    if fecha_hasta:
        consulta = consulta.where(fecha_local <= fecha_hasta)
    if precio_min is not None or precio_max is not None:
        cond = [Tarifa.vuelo_codigo == Vuelo.codigo]
        if precio_min is not None:
            cond.append(Tarifa.valor >= precio_min)
        if precio_max is not None:
            cond.append(Tarifa.valor <= precio_max)
        consulta = consulta.where(exists().where(*cond))

    vuelos = list(db.scalars(consulta).unique())
    resultados = _salidas(db, vuelos)
    if pasajeros:
        resultados = [r for r in resultados if r.disponibles.primera + r.disponibles.economica >= pasajeros]

    if usuario is not None and usuario.rol == Rol.CLIENTE:
        # CU-21: las búsquedas del cliente quedan registradas para el recomendador (RF-60).
        db.add(
            ActividadUsuario(
                cliente_id=usuario.id,
                tipo="BUSQUEDA",
                fecha=datetime.now(UTC),
                origen=origen.upper() if origen else None,
                destino=destino.upper() if destino else None,
                fecha_desde=fecha_desde,
                fecha_hasta=fecha_hasta,
                precio_min=precio_min,
                precio_max=precio_max,
                pasajeros=pasajeros,
            )
        )
        db.commit()

    return ResultadoBusqueda(total=len(resultados), vuelos=resultados)


@router.get("/vuelos/{codigo}", response_model=VueloSalida, dependencies=[Depends(reservas_al_dia)])
def ver_vuelo(codigo: str, db: Session = Depends(get_db)):
    vuelo = _vuelo_o_404(db, codigo)
    return _salidas(db, [vuelo])[0]


@router.get(
    "/vuelos/{codigo}/regresos", response_model=list[VueloSalida], dependencies=[Depends(reservas_al_dia)]
)
def vuelos_de_regreso(codigo: str, db: Session = Depends(get_db)):
    """RF-26: vuelos para el trayecto completo; van del destino al origen y salen después de la llegada."""
    ida = _vuelo_o_404(db, codigo)
    llegada = ida.fecha_hora_salida + timedelta(minutes=ida.duracion_min)
    vuelos = db.scalars(
        select(Vuelo)
        .where(
            Vuelo.origen == ida.destino,
            Vuelo.destino == ida.origen,
            Vuelo.estado == "PROGRAMADO",
            Vuelo.fecha_hora_salida > max(llegada, datetime.now(UTC)),
        )
        .order_by(Vuelo.fecha_hora_salida)
        .limit(30)
    ).unique()
    return _salidas(db, list(vuelos))


# --- HU-022 Promociones -----------------------------------------------------------------


def _promo_salida(db: Session, promo: Promocion, vuelo: Vuelo) -> PromocionSalida:
    ahora = datetime.now(UTC)
    salida = PromocionSalida.model_validate(promo)
    salida.descripcion = promociones.descripcion(promo)
    salida.precio_promocion = promociones.precio_con_descuento(vuelo.tarifa(promo.clase), promo)
    salida.vigente = promo.activa and promo.fecha_inicio <= ahora < promo.fecha_fin
    return salida


@router.get("/vuelos/{codigo}/promociones", response_model=list[PromocionSalida])
def listar_promociones(
    codigo: str, _: Usuario = Depends(requiere_administrador), db: Session = Depends(get_db)
):
    vuelo = _vuelo_o_404(db, codigo)
    promos = db.scalars(
        select(Promocion)
        .where(Promocion.vuelo_codigo == vuelo.codigo)
        .order_by(Promocion.fecha_inicio.desc())
    )
    return [_promo_salida(db, p, vuelo) for p in promos]


@router.post(
    "/vuelos/{codigo}/promociones", response_model=PromocionSalida, status_code=status.HTTP_201_CREATED
)
def crear_promocion(
    codigo: str,
    datos: PromocionNueva,
    _: Usuario = Depends(requiere_administrador),
    db: Session = Depends(get_db),
):
    """Rebaja la tarifa de una clase para los cupos disponibles y la anuncia en Noticias (RF-11)."""
    vuelo = _vuelo_o_404(db, codigo)
    promo = promociones.crear(db, vuelo, promociones.DatosPromocion(**datos.model_dump()))
    db.commit()
    return _promo_salida(db, promo, vuelo)


@router.post("/promociones/{promocion_id}/desactivar", response_model=PromocionSalida)
def desactivar_promocion(
    promocion_id: uuid.UUID, _: Usuario = Depends(requiere_administrador), db: Session = Depends(get_db)
):
    promo = db.get(Promocion, promocion_id)
    if promo is None:
        raise ErrorNegocio(404, "PROMOCION_NO_ENCONTRADA", "La promoción no existe.")
    promociones.desactivar(db, promo)
    db.commit()
    return _promo_salida(db, promo, db.get(Vuelo, promo.vuelo_codigo))


# --- HU-023 y HU-024 Cancelación de vuelos ------------------------------------------------


@router.post("/vuelos/{codigo}/cancelar", response_model=VueloSalida)
def cancelar_vuelo(
    codigo: str,
    datos: CancelacionOrdinaria,
    _: Usuario = Depends(requiere_administrador),
    db: Session = Depends(get_db),
):
    """HU-023 · CU-10: cancelación ordinaria de un vuelo sin tiquetes vendidos."""
    vuelo = _vuelo_o_404(db, codigo)
    db.execute(select(Vuelo).where(Vuelo.codigo == vuelo.codigo).with_for_update(of=Vuelo))
    operacion.cancelar_ordinaria(db, vuelo, datos.motivo, datos.sin_ventas)
    db.commit()
    return _salidas(db, [vuelo])[0]


@router.post("/vuelos/{codigo}/cancelar-fuerza-mayor", response_model=VueloSalida)
def cancelar_por_fuerza_mayor(
    codigo: str,
    datos: CancelacionFuerzaMayor,
    _: Usuario = Depends(requiere_administrador),
    db: Session = Depends(get_db),
):
    """HU-024 · CU-11: cancela aunque haya ventas; cada comprador decide reembolso o reprogramación."""
    vuelo = _vuelo_o_404(db, codigo)
    db.execute(select(Vuelo).where(Vuelo.codigo == vuelo.codigo).with_for_update(of=Vuelo))
    operacion.cancelar_fuerza_mayor(db, vuelo, datos.causal_id, datos.observacion)
    db.commit()
    return _salidas(db, [vuelo])[0]
