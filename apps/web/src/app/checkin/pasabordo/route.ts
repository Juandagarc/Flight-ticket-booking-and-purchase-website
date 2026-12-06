import { API_URL } from "@/lib/api";

/** Descarga del pasabordo desde el check-in rápido. Los datos viajan en el cuerpo, no en la URL. */
export async function POST(request: Request) {
  const form = await request.formData();
  const valor = (k: string) => String(form.get(k) ?? "").trim() || null;
  const r = await fetch(new URL("/checkin/pasabordo", API_URL), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      tiquete_id: valor("tiquete_id"),
      apellido: valor("apellido"),
      codigo: valor("codigo"),
      documento: valor("documento"),
    }),
    cache: "no-store",
  });
  if (!r.ok) return new Response("No encontramos el pasabordo.", { status: r.status });
  return new Response(await r.arrayBuffer(), {
    headers: {
      "Content-Type": "application/pdf",
      "Content-Disposition": r.headers.get("Content-Disposition") ?? 'attachment; filename="pasabordo.pdf"',
    },
  });
}
