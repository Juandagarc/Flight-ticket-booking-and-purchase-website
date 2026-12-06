import type { Metadata } from "next";
import Link from "next/link";

import { Aviso, botonClases, Campo, Encabezado, Seleccion, Tarjeta } from "@/components/ui";
import { api } from "@/lib/api";
import { obtenerCiudades } from "@/lib/datos";
import * as f from "@/lib/formato";
import { exigirSesion } from "@/lib/sesion";
import type { Vuelo } from "@/lib/tipos";

export const metadata: Metadata = { title: "Vuelos realizados" };

type Filtros = { desde?: string; hasta?: string; origen?: string; destino?: string };

/** HU-026 · Pantalla 33: vuelos realizados, filtrados por fechas y ruta. */
export default async function VuelosRealizados({ searchParams }: { searchParams: Promise<Filtros> }) {
  const sesion = await exigirSesion("ADMINISTRADOR");
  const filtros = await searchParams;
  const [vuelos, ciudades] = await Promise.all([
    api<Vuelo[]>("/vuelos/realizados", { token: sesion.token, consulta: { ...filtros } }),
    obtenerCiudades(),
  ]);

  return (
    <div className="flex flex-col gap-6">
      <Encabezado titulo="Vuelos realizados" bajada="Un vuelo pasa aquí solo cuando llega su hora de salida. Ya no se edita, no se cancela ni se vende.">
        <Link href="/admin/vuelos" className={botonClases("secundario")}>
          Gestión de vuelos
        </Link>
      </Encabezado>
      <Tarjeta>
        <form className="grid gap-4 sm:grid-cols-5 sm:items-end">
          <Campo etiqueta="Desde" nombre="desde" type="date" defaultValue={filtros.desde} />
          <Campo etiqueta="Hasta" nombre="hasta" type="date" defaultValue={filtros.hasta} />
          <Seleccion etiqueta="Origen" nombre="origen" defaultValue={filtros.origen ?? ""}>
            <option value="">Todos</option>
            {ciudades.map((c) => (
              <option key={c.codigo} value={c.codigo}>
                {c.nombre}
              </option>
            ))}
          </Seleccion>
          <Seleccion etiqueta="Destino" nombre="destino" defaultValue={filtros.destino ?? ""}>
            <option value="">Todos</option>
            {ciudades.map((c) => (
              <option key={c.codigo} value={c.codigo}>
                {c.nombre}
              </option>
            ))}
          </Seleccion>
          <button className={botonClases("primario", "sm:mb-6")}>Filtrar</button>
        </form>
      </Tarjeta>
      {vuelos.length === 0 ? (
        <Aviso>No hay vuelos realizados con esos filtros.</Aviso>
      ) : (
        <div className="overflow-x-auto rounded-2xl border border-linea bg-superficie">
          <table className="w-full min-w-[720px] text-left text-sm">
            <thead className="border-b border-linea bg-fondo text-xs uppercase tracking-wide text-tinta-suave">
              <tr>
                <th className="px-4 py-3">Código</th>
                <th className="px-4 py-3">Ruta</th>
                <th className="px-4 py-3">Salida (local)</th>
                <th className="px-4 py-3">Llegada (local)</th>
                <th className="px-4 py-3 text-right">Sillas ocupadas</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-linea">
              {vuelos.map((v) => {
                const capacidad = v.tipo === "NACIONAL" ? 150 : 250;
                const ocupadas = capacidad - v.disponibles.primera - v.disponibles.economica;
                return (
                  <tr key={v.codigo} data-testid="vuelo-realizado">
                    <td className="px-4 py-3 font-semibold">{v.codigo}</td>
                    <td className="px-4 py-3">
                      {v.origen.nombre} → {v.destino.nombre}
                    </td>
                    <td className="cifra whitespace-nowrap px-4 py-3">{f.fechaHora(v.salida_local)}</td>
                    <td className="cifra whitespace-nowrap px-4 py-3">{f.fechaHora(v.llegada_local)}</td>
                    <td className="cifra px-4 py-3 text-right">
                      {ocupadas} / {capacidad}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
