import type { Metadata } from "next";
import Link from "next/link";

import { cambiarSuscripcion, marcarNotificacionesLeidas } from "@/acciones/viaje";
import { Aviso, botonClases, cx, Encabezado, Tarjeta } from "@/components/ui";
import { api } from "@/lib/api";
import * as f from "@/lib/formato";
import { exigirSesion } from "@/lib/sesion";
import type { Bandeja, Suscripcion } from "@/lib/tipos";

export const metadata: Metadata = { title: "Notificaciones" };

/** HU-029 · Pantalla 10: suscripción a noticias y avisos de vuelos nuevos. */
export default async function Notificaciones() {
  const sesion = await exigirSesion("CLIENTE");
  const [suscripcion, bandeja] = await Promise.all([
    api<Suscripcion>("/suscripcion", { token: sesion.token }),
    api<Bandeja>("/notificaciones", { token: sesion.token }),
  ]);
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <Encabezado titulo="Notificaciones" bajada="Cada vez que se programa un vuelo, los suscriptores reciben un correo y un aviso aquí." />
      <Tarjeta className="flex flex-wrap items-center justify-between gap-4" data-testid="suscripcion">
        <div>
          <h2 className="font-semibold">Suscripción a noticias</h2>
          <p className="text-sm text-tinta-suave">
            {suscripcion.activa
              ? `Suscrito desde el ${f.momento(suscripcion.fecha_alta!)}.`
              : suscripcion.puede_suscribirse
                ? "No estás suscrito."
                : suscripcion.motivo}
          </p>
        </div>
        {suscripcion.activa ? (
          <form action={cambiarSuscripcion}>
            <input type="hidden" name="activar" value="0" />
            <button className={botonClases("secundario")}>Cancelar suscripción</button>
          </form>
        ) : suscripcion.puede_suscribirse ? (
          <form action={cambiarSuscripcion}>
            <input type="hidden" name="activar" value="1" />
            <button className={botonClases()}>Suscribirme</button>
          </form>
        ) : (
          <Link href="/perfil" className={botonClases("secundario")}>
            Completar perfil
          </Link>
        )}
      </Tarjeta>
      <Tarjeta>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="font-semibold">Avisos</h2>
          {bandeja.sin_leer > 0 ? (
            <form action={marcarNotificacionesLeidas}>
              <button className={botonClases("fantasma", "px-2 py-1 text-sm")}>Marcar todo como leído</button>
            </form>
          ) : null}
        </div>
        {bandeja.notificaciones.length === 0 ? (
          <Aviso>No tienes avisos todavía.</Aviso>
        ) : (
          <ul className="flex flex-col divide-y divide-linea" data-testid="notificaciones">
            {bandeja.notificaciones.map((n) => (
              <li key={n.id} className="flex items-center justify-between gap-3 py-3">
                <div>
                  <p className={cx("text-sm", !n.leida && "font-semibold")}>{n.titulo}</p>
                  <p className="text-xs text-tinta-suave">
                    {f.momento(n.fecha)} · desde {f.precio(n.precio_unitario)}
                  </p>
                </div>
                <Link href={`/reservar/${n.vuelo_codigo}`} className="whitespace-nowrap text-sm font-semibold text-cielo hover:underline">
                  Ver vuelo
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Tarjeta>
    </div>
  );
}
