import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { FormularioRespuesta } from "@/components/FormulariosOperacion";
import { Hilo } from "@/components/Hilo";
import { botonClases, Encabezado, Tarjeta } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import * as f from "@/lib/formato";
import { exigirSesion } from "@/lib/sesion";
import type { ConversacionDetalle } from "@/lib/tipos";

export const metadata: Metadata = { title: "Conversación" };

export default async function ConversacionCliente({ params }: { params: Promise<{ id: string }> }) {
  const sesion = await exigirSesion("CLIENTE");
  const { id } = await params;
  let c: ConversacionDetalle;
  try {
    c = await api<ConversacionDetalle>(`/conversaciones/${encodeURIComponent(id)}`, { token: sesion.token });
  } catch (e) {
    if (e instanceof ApiError && (e.estado === 404 || e.estado === 422)) notFound();
    throw e;
  }
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <Encabezado titulo={c.asunto} bajada={`Iniciada el ${f.momento(c.fecha_inicio)}`} />
      <Tarjeta className="flex flex-col gap-6">
        <Hilo conversacion={c} vista="cliente" />
        <FormularioRespuesta id={c.id} />
      </Tarjeta>
      <Link href="/cliente/mensajes" className={botonClases("fantasma", "self-start")}>
        ← Mensajes
      </Link>
    </div>
  );
}
