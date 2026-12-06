import type { Metadata } from "next";

import { CheckinRapido } from "@/components/CheckinRapido";
import { Encabezado } from "@/components/ui";

export const metadata: Metadata = { title: "Check-in" };

/** HU-019 · Pantalla 08: check-in rápido, sin iniciar sesión. */
export default function PaginaCheckin() {
  return (
    <div className="mx-auto max-w-3xl">
      <Encabezado
        titulo="Check-in"
        bajada="Con el código de reserva que llegó a tu correo, o con tu documento, y tu apellido. Al confirmar te enviamos el pasabordo en PDF."
      />
      <CheckinRapido />
    </div>
  );
}
