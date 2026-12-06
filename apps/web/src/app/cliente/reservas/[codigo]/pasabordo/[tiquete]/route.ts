import { API_URL } from "@/lib/api";
import { obtenerSesion } from "@/lib/sesion";

/** HU-020: el cliente descarga el pasabordo de un viajero de su compra. */
export async function GET(_: Request, { params }: { params: Promise<{ codigo: string; tiquete: string }> }) {
  const sesion = await obtenerSesion();
  if (!sesion || sesion.rol !== "CLIENTE") return new Response("Inicia sesión.", { status: 401 });
  const { codigo, tiquete } = await params;
  const r = await fetch(
    new URL(`/reservas/${encodeURIComponent(codigo)}/tiquetes/${encodeURIComponent(tiquete)}/pasabordo`, API_URL),
    { headers: { Authorization: `Bearer ${sesion.token}` }, cache: "no-store" },
  );
  if (!r.ok) return new Response("No encontramos el pasabordo.", { status: r.status });
  return new Response(await r.arrayBuffer(), {
    headers: {
      "Content-Type": "application/pdf",
      "Content-Disposition": r.headers.get("Content-Disposition") ?? 'attachment; filename="pasabordo.pdf"',
    },
  });
}
