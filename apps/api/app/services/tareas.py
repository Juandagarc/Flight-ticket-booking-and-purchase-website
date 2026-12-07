"""Actor «Tiempo» del guion de casos de uso: lo que cambia solo con el paso del tiempo.

- HU-018: las reservas sin pago vencen a las 24 horas y liberan sus sillas.
- HU-026: un vuelo cuya hora de salida pasó queda como realizado.
- HU-027: una compra afectada sin decisión antes de la fecha del vuelo se reembolsa al 100 %.
- HU-022: las noticias de promociones terminadas dejan de mostrarse.
"""

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.services.operacion import marcar_realizados, reembolsar_sin_decision
from app.services.promociones import retirar_vencidas
from app.services.reservas import liberar_vencidas


def poner_al_dia(db: Session, momento: datetime | None = None) -> bool:
    """Aplica los cambios pendientes. Devuelve True si algo cambió."""
    momento = momento or datetime.now(UTC)
    cambios = len(liberar_vencidas(db, momento))
    cambios += len(reembolsar_sin_decision(db, momento))
    cambios += len(marcar_realizados(db, momento))
    cambios += retirar_vencidas(db, momento)
    return cambios > 0
