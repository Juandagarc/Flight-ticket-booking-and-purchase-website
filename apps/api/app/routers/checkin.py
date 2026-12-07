"""HU-019 Check-in rápido (CU-38) y cambio de silla sin sesión (CU-41).

El viajero entra sin iniciar sesión, con el código de reserva o su documento, y su apellido.
"""

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import reservas_al_dia
from app.routers.reservas import mapa_salida, tiquete_salida
from app.schemas import AccesoCheckin, AccesoTiquete, CambioSillaRapido, MapaSalida, TiqueteSalida
from app.services import checkin as servicio

router = APIRouter(prefix="/checkin", tags=["Check-in"], dependencies=[Depends(reservas_al_dia)])


def _acceso(datos: AccesoCheckin) -> servicio.AccesoRapido:
    return servicio.AccesoRapido(apellido=datos.apellido, codigo=datos.codigo, documento=datos.documento)


@router.post("/buscar", response_model=list[TiqueteSalida])
def buscar(datos: AccesoCheckin, db: Session = Depends(get_db)):
    """Muestra el vuelo y la silla de cada tiquete del viajero."""
    return [tiquete_salida(db, t) for t in servicio.tiquetes_por_acceso(db, _acceso(datos))]


@router.post("/confirmar", response_model=TiqueteSalida)
def confirmar(datos: AccesoTiquete, db: Session = Depends(get_db)):
    """Confirma el check-in y envía el pasabordo en PDF al correo del viajero (RF-42)."""
    tiquete = servicio.checkin_rapido(db, _acceso(datos), datos.tiquete_id)
    db.commit()
    db.refresh(tiquete)
    return tiquete_salida(db, tiquete)


@router.post("/sillas", response_model=MapaSalida)
def ver_mapa(datos: AccesoTiquete, db: Session = Depends(get_db)):
    return mapa_salida(db, servicio.tiquete_por_acceso(db, _acceso(datos), datos.tiquete_id))


@router.post("/silla", response_model=TiqueteSalida)
def cambiar_silla(datos: CambioSillaRapido, db: Session = Depends(get_db)):
    tiquete = servicio.tiquete_por_acceso(db, _acceso(datos), datos.tiquete_id)
    servicio.cambiar_silla(db, tiquete, datos.silla)
    db.commit()
    db.refresh(tiquete)
    return tiquete_salida(db, tiquete)


@router.post("/pasabordo")
def descargar_pasabordo(datos: AccesoTiquete, db: Session = Depends(get_db)):
    tiquete = servicio.tiquete_por_acceso(db, _acceso(datos), datos.tiquete_id)
    pdf = servicio.pasabordo_de(db, tiquete)
    nombre = f"pasabordo-{tiquete.vuelo_codigo}-{tiquete.pasajero_documento}.pdf"
    return Response(
        pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{nombre}"'}
    )
