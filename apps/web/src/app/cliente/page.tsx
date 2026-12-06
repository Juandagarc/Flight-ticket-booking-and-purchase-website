import type { Metadata } from "next";
import Link from "next/link";

import { FormularioBusqueda } from "@/components/FormularioBusqueda";
import { TarjetaNoticia } from "@/components/TarjetaNoticia";
import { Encabezado, Tarjeta } from "@/components/ui";
import { api } from "@/lib/api";
import { obtenerCiudades, obtenerNoticias } from "@/lib/datos";
import * as f from "@/lib/formato";
import { exigirSesion } from "@/lib/sesion";
import type { Actividad, Recomendacion, UsuarioDetalle } from "@/lib/tipos";

export const metadata: Metadata = { title: "Mi cuenta" };

function describir(a: Actividad) {
  const partes = [];
  if (a.origen || a.destino) partes.push(`${a.origen ?? "Cualquier origen"} → ${a.destino ?? "cualquier destino"}`);
  if (a.fecha_desde || a.fecha_hasta) partes.push(`${a.fecha_desde ?? "…"} a ${a.fecha_hasta ?? "…"}`);
  if (a.precio_min || a.precio_max)
    partes.push(`${a.precio_min ? f.precio(a.precio_min) : "$0"} – ${a.precio_max ? f.precio(a.precio_max) : "sin tope"}`);
  if (a.pasajeros) partes.push(`${a.pasajeros} pas.`);
  return partes.join(" · ") || "Todos los vuelos";
}

function enlace(a: Actividad) {
  const q = new URLSearchParams();
  for (const k of ["origen", "destino", "fecha_desde", "fecha_hasta", "precio_min", "precio_max"] as const) {
    if (a[k]) q.set(k, String(a[k]));
  }
  if (a.pasajeros) q.set("pasajeros", String(a.pasajeros));
  return `/vuelos?${q}`;
}

/** Inicio del cliente (HU-002): búsqueda, recomendaciones (HU-032), búsquedas recientes y noticias. */
export default async function PanelCliente() {
  const sesion = await exigirSesion("CLIENTE");
  const [yo, actividad, ciudades, { noticias }, recomendaciones] = await Promise.all([
    api<UsuarioDetalle>("/auth/me", { token: sesion.token }),
    api<Actividad[]>("/usuarios/me/actividad", { token: sesion.token, consulta: { limite: 5 } }),
    obtenerCiudades(),
    obtenerNoticias(3),
    api<Recomendacion[]>("/recomendaciones", { token: sesion.token }).catch(() => [] as Recomendacion[]),
  ]);

  return (
    <div className="flex flex-col gap-8">
      <Encabezado titulo={`Hola, ${yo.perfil?.nombres.split(" ")[0] ?? yo.nombre_usuario}`} bajada="¿A dónde vamos?" />
      <Tarjeta>
        <FormularioBusqueda ciudades={ciudades} completo={false} />
      </Tarjeta>
      {recomendaciones.length ? (
        <section>
          <h2 className="mb-3 font-semibold">Recomendados para ti</h2>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3" data-testid="recomendaciones">
            {recomendaciones.map((r) => (
              <Link
                key={r.vuelo.codigo}
                href={`/reservar/${r.vuelo.codigo}`}
                className="flex flex-col gap-2 rounded-2xl border border-linea bg-superficie p-4 transition hover:border-cielo"
              >
                <span className="text-xs text-tinta-suave">
                  {r.vuelo.codigo} · {f.fechaHora(r.vuelo.salida_local)}
                </span>
                <span className="font-semibold">
                  {r.vuelo.origen.nombre} → {r.vuelo.destino.nombre}
                </span>
                <span className="text-xs text-cielo-oscuro">{r.motivo}</span>
                <span className="cifra mt-auto text-sm">
                  desde {f.precio(Math.min(Number((r.vuelo.precios ?? r.vuelo.tarifas).economica), Number((r.vuelo.precios ?? r.vuelo.tarifas).primera)))}
                </span>
              </Link>
            ))}
          </div>
        </section>
      ) : null}
      <div className="grid gap-6 lg:grid-cols-[1fr_2fr]">
        <Tarjeta>
          <h2 className="mb-3 font-semibold">Búsquedas recientes</h2>
          {actividad.length === 0 ? (
            <p className="text-sm text-tinta-suave">Tus búsquedas aparecerán aquí.</p>
          ) : (
            <ul className="flex flex-col divide-y divide-linea" data-testid="busquedas-recientes">
              {actividad.map((a) => (
                <li key={a.fecha} className="py-2.5">
                  <Link href={enlace(a)} className="text-sm font-medium hover:text-cielo">
                    {describir(a)}
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Tarjeta>
        <section>
          <div className="mb-3 flex items-center justify-between">
            <h2 className="font-semibold">Novedades</h2>
            <Link href="/noticias" className="text-sm font-semibold text-cielo hover:underline">
              Ver todas
            </Link>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            {noticias.slice(0, 2).map((n) => (
              <TarjetaNoticia key={n.id} noticia={n} />
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}
