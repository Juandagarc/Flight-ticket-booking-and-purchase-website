import type { Metadata } from "next";

import { cambiarEstadoCausal } from "@/acciones/operacion";
import { FormularioCausal, FormularioEditarCausal } from "@/components/FormulariosOperacion";
import { botonClases, cx, Encabezado, Tarjeta } from "@/components/ui";
import { api } from "@/lib/api";
import { exigirSesion } from "@/lib/sesion";
import type { Causal } from "@/lib/tipos";

export const metadata: Metadata = { title: "Causales de fuerza mayor" };

/** HU-025 · Pantalla 32: causales de cancelación por fuerza mayor (RF-50). */
export default async function Causales() {
  const sesion = await exigirSesion("ADMINISTRADOR");
  const causales = await api<Causal[]>("/causales", { token: sesion.token });
  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_340px] lg:items-start">
      <div className="flex flex-col gap-4">
        <Encabezado
          titulo="Causales de fuerza mayor"
          bajada="Solo las activas se ofrecen al cancelar un vuelo. Una causal desactivada se conserva en las cancelaciones ya registradas."
        />
        {causales.map((c) => (
          <Tarjeta key={c.id} className="flex flex-col gap-3 p-5" data-testid="causal">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span
                  className={cx(
                    "rounded-full px-2 py-0.5 text-xs font-semibold",
                    c.activa ? "bg-exito-claro text-exito" : "bg-fondo text-tinta-suave",
                  )}
                >
                  {c.activa ? "Activa" : "Inactiva"}
                </span>
                <span className="text-xs text-tinta-suave">
                  {c.usos} {c.usos === 1 ? "cancelación" : "cancelaciones"}
                </span>
              </div>
              <form action={cambiarEstadoCausal}>
                <input type="hidden" name="id" value={c.id} />
                <input type="hidden" name="activa" value={c.activa ? "0" : "1"} />
                <button className={botonClases("secundario", "px-3 py-1.5 text-sm")}>{c.activa ? "Desactivar" : "Activar"}</button>
              </form>
            </div>
            <FormularioEditarCausal causal={c} />
          </Tarjeta>
        ))}
      </div>
      <Tarjeta className="lg:sticky lg:top-6">
        <h2 className="mb-3 font-semibold">Nueva causal</h2>
        <FormularioCausal />
      </Tarjeta>
    </div>
  );
}
