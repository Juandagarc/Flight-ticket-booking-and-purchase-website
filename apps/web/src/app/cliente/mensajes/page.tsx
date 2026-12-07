import type { Metadata } from "next";
import Link from "next/link";

import { FormularioMensajeNuevo } from "@/components/FormulariosOperacion";
import { cx, Encabezado, Tarjeta } from "@/components/ui";
import { api } from "@/lib/api";
import * as f from "@/lib/formato";
import { exigirSesion } from "@/lib/sesion";
import type { ConversacionResumen } from "@/lib/tipos";

export const metadata: Metadata = { title: "Mensajes" };

/** HU-030 · Pantalla 24: mensajes a la administración. */
export default async function MensajesCliente() {
  const sesion = await exigirSesion("CLIENTE");
  const conversaciones = await api<ConversacionResumen[]>("/conversaciones", { token: sesion.token });
  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_380px] lg:items-start">
      <div>
        <Encabezado titulo="Mensajes" bajada="Escríbele a la administración. La respuesta llega a este mismo hilo." />
        {conversaciones.length === 0 ? (
          <Tarjeta>
            <p className="text-sm text-tinta-suave">Todavía no has escrito ningún mensaje.</p>
          </Tarjeta>
        ) : (
          <ul className="flex flex-col divide-y divide-linea rounded-2xl border border-linea bg-superficie">
            {conversaciones.map((c) => (
              <li key={c.id}>
                <Link href={`/cliente/mensajes/${c.id}`} className="flex items-start justify-between gap-4 px-5 py-4 hover:bg-fondo" data-testid="conversacion">
                  <div className="min-w-0">
                    <p className={cx("truncate", c.sin_leer > 0 && "font-semibold")}>{c.asunto}</p>
                    <p className="truncate text-sm text-tinta-suave">{c.ultimo_mensaje}</p>
                  </div>
                  <div className="flex shrink-0 flex-col items-end gap-1">
                    <span className="text-xs text-tinta-suave">{f.momento(c.fecha_ultimo)}</span>
                    {c.sin_leer > 0 ? (
                      <span className="rounded-full bg-cielo px-2 py-0.5 text-xs font-semibold text-white">Respuesta nueva</span>
                    ) : c.sin_responder ? (
                      <span className="text-xs text-tinta-suave">Esperando respuesta</span>
                    ) : null}
                  </div>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
      <Tarjeta className="lg:sticky lg:top-6">
        <h2 className="mb-3 font-semibold">Mensaje nuevo</h2>
        <FormularioMensajeNuevo />
      </Tarjeta>
    </div>
  );
}
