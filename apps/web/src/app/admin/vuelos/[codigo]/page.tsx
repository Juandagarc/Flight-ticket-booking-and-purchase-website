import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { editarVuelo } from "@/acciones/admin";
import { desactivarPromocion } from "@/acciones/operacion";
import { FormularioCancelacion, FormularioFuerzaMayor, FormularioPromocion } from "@/components/FormulariosOperacion";
import { FormularioVuelo } from "@/components/FormularioVuelo";
import { Aviso, botonClases, Encabezado, Tarjeta } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { obtenerCiudades } from "@/lib/datos";
import * as f from "@/lib/formato";
import { exigirSesion } from "@/lib/sesion";
import type { Causal, Promocion, Vuelo } from "@/lib/tipos";

export const metadata: Metadata = { title: "Gestionar vuelo" };

/**
 * HU-007 · Pantalla 28: editar fecha, hora, ruta o tarifas de un vuelo programado.
 * HU-022 (pantalla 29), HU-023 (pantalla 30) y HU-024 (pantalla 31): promociones y cancelación.
 */
export default async function EditarVuelo({ params }: { params: Promise<{ codigo: string }> }) {
  const sesion = await exigirSesion("ADMINISTRADOR");
  const { codigo } = await params;
  let vuelo: Vuelo;
  try {
    vuelo = await api<Vuelo>(`/vuelos/${encodeURIComponent(codigo)}`);
  } catch (e) {
    if (e instanceof ApiError && e.estado === 404) notFound();
    throw e;
  }
  const [ciudades, promociones, causales] = await Promise.all([
    obtenerCiudades(),
    api<Promocion[]>(`/vuelos/${encodeURIComponent(vuelo.codigo)}/promociones`, { token: sesion.token }),
    api<Causal[]>("/causales", { token: sesion.token, consulta: { activas: "true" } }),
  ]);
  const programado = vuelo.estado === "PROGRAMADO" && new Date(vuelo.salida_utc) > new Date();
  const [fecha, horaCompleta] = vuelo.salida_local.split("T");

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <Encabezado
        titulo={vuelo.editable ? `Editar vuelo ${vuelo.codigo}` : `Vuelo ${vuelo.codigo}`}
        bajada={`${vuelo.origen.nombre} → ${vuelo.destino.nombre} · ${f.fechaHora(vuelo.salida_local)} · ${f.duracion(vuelo.duracion_min)}`}
      />
      {vuelo.editable ? (
        <Tarjeta>
          <FormularioVuelo
            accion={editarVuelo.bind(null, vuelo.codigo)}
            ciudades={ciudades}
            textoBoton="Guardar cambios"
            inicial={{
              origen: vuelo.origen.codigo,
              destino: vuelo.destino.codigo,
              fecha_salida: fecha,
              hora_salida: horaCompleta.slice(0, 5),
              tarifa_primera: String(Math.round(Number(vuelo.tarifas.primera))),
              tarifa_economica: String(Math.round(Number(vuelo.tarifas.economica))),
              imagen_url: vuelo.imagen_url.startsWith("/destinos/") ? "" : vuelo.imagen_url,
            }}
          />
        </Tarjeta>
      ) : (
        <Aviso tipo="error">Este vuelo no se puede editar: ya ocurrió, no está programado o tiene tiquetes vendidos.</Aviso>
      )}

      {programado ? (
        <Tarjeta className="flex flex-col gap-4">
          <div>
            <h2 className="text-lg font-semibold">Promociones</h2>
            <p className="text-sm text-tinta-suave">
              Tarifas: primera {f.precio(vuelo.tarifas.primera)} · económica {f.precio(vuelo.tarifas.economica)}
            </p>
          </div>
          {promociones.length ? (
            <ul className="flex flex-col gap-2" data-testid="promociones">
              {promociones.map((p) => (
                <li key={p.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-linea px-3 py-2 text-sm">
                  <span>
                    <span className="font-semibold">{p.descripcion}</span> → {f.precio(p.precio_promocion)}
                    <span className="block text-xs text-tinta-suave">
                      {f.momento(p.fecha_inicio)} a {f.momento(p.fecha_fin)} ·{" "}
                      {!p.activa ? "desactivada" : p.vigente ? "vigente" : "programada"}
                    </span>
                  </span>
                  {p.activa ? (
                    <form action={desactivarPromocion}>
                      <input type="hidden" name="id" value={p.id} />
                      <input type="hidden" name="vuelo" value={vuelo.codigo} />
                      <button className={botonClases("fantasma", "px-2 py-1 text-xs")}>Desactivar</button>
                    </form>
                  ) : null}
                </li>
              ))}
            </ul>
          ) : null}
          <FormularioPromocion codigo={vuelo.codigo} />
        </Tarjeta>
      ) : null}

      {programado ? (
        <Tarjeta className="flex flex-col gap-6">
          <h2 className="text-lg font-semibold">Cancelar vuelo</h2>
          <div className="flex flex-col gap-2">
            <h3 className="font-medium">Cancelación ordinaria</h3>
            <p className="text-sm text-tinta-suave">Solo para vuelos sin tiquetes vendidos. Las reservas sin pagar se cancelan.</p>
            <FormularioCancelacion codigo={vuelo.codigo} />
          </div>
          <div className="flex flex-col gap-2 border-t border-linea pt-6">
            <h3 className="font-medium">Por fuerza mayor</h3>
            <p className="text-sm text-tinta-suave">Procede aunque haya tiquetes vendidos.</p>
            <FormularioFuerzaMayor codigo={vuelo.codigo} causales={causales} />
          </div>
        </Tarjeta>
      ) : vuelo.cancelacion ? (
        <Aviso>
          Vuelo cancelado el {f.momento(vuelo.cancelacion.fecha)}
          {vuelo.cancelacion.causal ? ` por ${vuelo.cancelacion.causal}` : ""}
          {vuelo.cancelacion.observacion ? ` · ${vuelo.cancelacion.observacion}` : ""}.
        </Aviso>
      ) : null}

      <Link href="/admin/vuelos" className={botonClases("fantasma", "self-start")}>
        ← Volver a la gestión de vuelos
      </Link>
    </div>
  );
}
