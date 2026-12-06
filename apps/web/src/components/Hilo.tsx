import * as f from "@/lib/formato";
import type { ConversacionDetalle } from "@/lib/tipos";

import { cx } from "./ui";

/** Hilo de una conversación con la administración (HU-030, HU-031). */
export function Hilo({ conversacion, vista }: { conversacion: ConversacionDetalle; vista: "cliente" | "admin" }) {
  return (
    <ol className="flex flex-col gap-3" data-testid="hilo">
      {conversacion.mensajes.map((m) => {
        const propio = vista === "cliente" ? !m.de_administracion : m.de_administracion;
        return (
          <li key={m.id} className={cx("flex flex-col gap-1", propio ? "items-end" : "items-start")}>
            <div
              className={cx(
                "max-w-[85%] whitespace-pre-wrap rounded-2xl px-4 py-2.5 text-sm",
                propio ? "bg-cielo text-white" : "border border-linea bg-superficie",
              )}
            >
              {m.texto}
            </div>
            <span className="text-xs text-tinta-suave">
              {m.autor} · {f.momento(m.fecha)}
            </span>
          </li>
        );
      })}
    </ol>
  );
}
