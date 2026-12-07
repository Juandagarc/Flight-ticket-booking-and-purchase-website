import type { Metadata } from "next";
import Link from "next/link";

import { Aviso, cx, Encabezado } from "@/components/ui";
import { api } from "@/lib/api";
import * as f from "@/lib/formato";
import { exigirSesion } from "@/lib/sesion";
import type { ConversacionResumen } from "@/lib/tipos";

export const metadata: Metadata = { title: "Mensajes de clientes" };

/** HU-031 · Pantalla 34: bandeja de mensajes; primero los que faltan por responder. */
export default async function BandejaAdmin() {
  const sesion = await exigirSesion("ADMINISTRADOR");
  const conversaciones = await api<ConversacionResumen[]>("/conversaciones", { token: sesion.token });
  const pendientes = conversaciones.filter((c) => c.sin_responder).length;
  return (
    <div className="mx-auto max-w-3xl">
      <Encabezado titulo="Mensajes de clientes" bajada={`${pendientes} sin responder · ${conversaciones.length} en total`} />
      {conversaciones.length === 0 ? (
        <Aviso>No hay mensajes.</Aviso>
      ) : (
        <ul className="flex flex-col divide-y divide-linea rounded-2xl border border-linea bg-superficie">
          {conversaciones.map((c) => (
            <li key={c.id}>
              <Link href={`/admin/mensajes/${c.id}`} className="flex items-start justify-between gap-4 px-5 py-4 hover:bg-fondo" data-testid="conversacion">
                <div className="min-w-0">
                  <p className={cx("truncate", c.sin_responder && "font-semibold")}>{c.asunto}</p>
                  <p className="truncate text-sm text-tinta-suave">
                    {c.cliente}: {c.ultimo_mensaje}
                  </p>
                </div>
                <div className="flex shrink-0 flex-col items-end gap-1">
                  <span className="text-xs text-tinta-suave">{f.momento(c.fecha_ultimo)}</span>
                  {c.sin_responder ? (
                    <span className="rounded-full bg-atardecer/15 px-2 py-0.5 text-xs font-semibold text-atardecer">Sin responder</span>
                  ) : (
                    <span className="text-xs text-exito">Respondido</span>
                  )}
                </div>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
