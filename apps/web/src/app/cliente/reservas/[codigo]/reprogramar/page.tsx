import type { Metadata } from "next";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";

import { BotonReprogramar } from "@/components/FormulariosOperacion";
import { Ruta } from "@/components/TarjetaVuelo";
import { Aviso, botonClases, Encabezado, Tarjeta } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import * as f from "@/lib/formato";
import { exigirSesion } from "@/lib/sesion";
import type { ReservaDetalle, Vuelo } from "@/lib/tipos";

export const metadata: Metadata = { title: "Reprogramar compra" };

/** HU-028 · Reprogramación: vuelos posteriores de la misma ruta con sillas para todos. */
export default async function Reprogramar({ params }: { params: Promise<{ codigo: string }> }) {
  const { codigo } = await params;
  const sesion = await exigirSesion("CLIENTE");
  let reserva: ReservaDetalle;
  try {
    reserva = await api<ReservaDetalle>(`/reservas/${encodeURIComponent(codigo)}`, { token: sesion.token });
  } catch (e) {
    if (e instanceof ApiError && e.estado === 404) notFound();
    throw e;
  }
  if (!reserva.decision_pendiente) redirect(`/cliente/reservas/${codigo}`);
  const opciones = await api<Vuelo[]>(`/reservas/${encodeURIComponent(codigo)}/reprogramacion`, { token: sesion.token });
  const afectados = reserva.tiquetes.filter((t) => t.vuelo_codigo === reserva.afectacion?.vuelo_codigo);

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <Encabezado
        titulo="Reprogramar compra"
        bajada={`Reserva ${reserva.codigo} · ${afectados.length} ${afectados.length === 1 ? "viajero" : "viajeros"} en ${f.CLASE[afectados[0]?.clase ?? "ECONOMICA"].toLowerCase()}. Conservas lo que pagaste: no se cobra ni se devuelve diferencia.`}
      />
      {opciones.length === 0 ? (
        <Aviso>No hay vuelos posteriores de esta ruta con sillas para todos los viajeros. Puedes escoger el reembolso.</Aviso>
      ) : (
        opciones.map((v) => (
          <Tarjeta key={v.codigo} className="flex flex-col gap-4" data-testid="opcion-reprogramacion">
            <div className="flex items-center justify-between text-sm text-tinta-suave">
              <span>
                Vuelo {v.codigo} · {f.fechaCorta(v.salida_local)}
              </span>
            </div>
            <Ruta vuelo={v} />
            <BotonReprogramar codigo={reserva.codigo} vuelo={v.codigo} />
          </Tarjeta>
        ))
      )}
      <Link href={`/cliente/reservas/${codigo}`} className={botonClases("fantasma", "self-start")}>
        ← Volver a la compra
      </Link>
    </div>
  );
}
