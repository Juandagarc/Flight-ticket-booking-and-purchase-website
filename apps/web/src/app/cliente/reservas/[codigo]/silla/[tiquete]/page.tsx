import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { cambiarSillaCliente } from "@/acciones/viaje";
import { MapaSillas } from "@/components/MapaSillas";
import { botonClases, Encabezado, Tarjeta } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import * as f from "@/lib/formato";
import { exigirSesion } from "@/lib/sesion";
import type { MapaSillas as Mapa } from "@/lib/tipos";

export const metadata: Metadata = { title: "Cambiar silla" };

/** HU-021 · Pantalla 21: cambio de silla en el mapa del avión. */
export default async function CambiarSilla({ params }: { params: Promise<{ codigo: string; tiquete: string }> }) {
  const { codigo, tiquete } = await params;
  const sesion = await exigirSesion("CLIENTE");
  let mapa: Mapa;
  try {
    mapa = await api<Mapa>(`/reservas/${encodeURIComponent(codigo)}/tiquetes/${encodeURIComponent(tiquete)}/sillas`, {
      token: sesion.token,
    });
  } catch (e) {
    if (e instanceof ApiError && e.estado === 404) notFound();
    throw e;
  }
  const t = mapa.tiquete;
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <Encabezado
        titulo="Cambiar silla"
        bajada={`${t.pasajero_nombre} · Vuelo ${t.vuelo_codigo} ${t.origen.nombre} → ${t.destino.nombre} · ${f.fechaHora(t.salida_local)}`}
      />
      <Tarjeta>
        <p className="mb-4 text-sm">
          Silla actual: <strong className="cifra">{t.silla}</strong> ({f.CLASE[t.clase]}, {f.POSICION[t.posicion].toLowerCase()})
        </p>
        <MapaSillas mapa={mapa} cambiar={cambiarSillaCliente.bind(null, codigo, tiquete)} />
      </Tarjeta>
      <Link href={`/cliente/reservas/${codigo}`} className={botonClases("fantasma", "self-start")}>
        ← Volver a la reserva
      </Link>
    </div>
  );
}
