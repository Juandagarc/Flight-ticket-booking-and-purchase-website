"use client";

import { useState, useTransition } from "react";

import {
  type Acceso,
  buscarCheckin,
  cambiarSillaRapido,
  confirmarCheckin,
  mapaRapido,
} from "@/acciones/viaje";
import * as f from "@/lib/formato";
import type { MapaSillas as Mapa, Tiquete } from "@/lib/tipos";

import { MapaSillas } from "./MapaSillas";
import { Aviso, Boton, botonClases, Campo, Tarjeta } from "./ui";

/** HU-019 · Pantalla 08: check-in sin iniciar sesión, con código de reserva o documento. */
export function CheckinRapido() {
  const [modo, setModo] = useState<"codigo" | "documento">("codigo");
  const [acceso, setAcceso] = useState<Acceso | null>(null);
  const [tiquetes, setTiquetes] = useState<Tiquete[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  const [mapa, setMapa] = useState<Mapa | null>(null);
  const [pendiente, iniciar] = useTransition();

  function buscar(form: FormData) {
    const datos: Acceso = {
      apellido: String(form.get("apellido") ?? ""),
      [modo]: String(form.get(modo) ?? ""),
    };
    setError(null);
    setAviso(null);
    setMapa(null);
    iniciar(async () => {
      const r = await buscarCheckin(datos);
      if (r.ok) {
        setAcceso(datos);
        setTiquetes(r.datos);
      } else {
        setTiquetes([]);
        setError(r.mensaje);
      }
    });
  }

  function reemplazar(t: Tiquete) {
    setTiquetes((lista) => lista.map((x) => (x.id === t.id ? t : x)));
  }

  function confirmar(t: Tiquete) {
    if (!acceso) return;
    setError(null);
    iniciar(async () => {
      const r = await confirmarCheckin(acceso, t.id);
      if (r.ok) {
        reemplazar(r.datos);
        setMapa(null);
        setAviso(`Check-in confirmado. Enviamos el pasabordo de ${r.datos.pasajero_nombre} a su correo.`);
      } else setError(r.mensaje);
    });
  }

  function abrirMapa(t: Tiquete) {
    if (!acceso) return;
    iniciar(async () => {
      const r = await mapaRapido(acceso, t.id);
      if (r.ok) setMapa(r.datos);
      else setError(r.mensaje);
    });
  }

  return (
    <div className="flex flex-col gap-6">
      <Tarjeta>
        <div className="mb-4 flex gap-2" role="tablist" aria-label="Buscar por">
          {(["codigo", "documento"] as const).map((m) => (
            <button
              key={m}
              type="button"
              role="tab"
              aria-selected={modo === m}
              onClick={() => setModo(m)}
              className={botonClases(modo === m ? "primario" : "secundario", "px-3 py-1.5 text-sm")}
            >
              {m === "codigo" ? "Código de reserva" : "Documento"}
            </button>
          ))}
        </div>
        <form action={buscar} className="grid gap-4 sm:grid-cols-[1fr_1fr_auto] sm:items-end" key={modo}>
          {modo === "codigo" ? (
            <Campo etiqueta="Código de reserva" nombre="codigo" maxLength={6} placeholder="ABC234" required autoCapitalize="characters" />
          ) : (
            <Campo etiqueta="Documento del viajero" nombre="documento" required />
          )}
          <Campo etiqueta="Apellido" nombre="apellido" required ayuda="Tal como aparece en el tiquete." />
          <Boton type="submit" disabled={pendiente} className="sm:mb-6">
            {pendiente && !acceso ? "Buscando…" : "Buscar"}
          </Boton>
        </form>
      </Tarjeta>

      {error ? <Aviso tipo="error">{error}</Aviso> : null}
      {aviso ? <Aviso tipo="exito">{aviso}</Aviso> : null}

      {tiquetes.map((t) => (
        <Tarjeta key={t.id} className="flex flex-col gap-4" data-testid="tiquete-checkin">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="text-sm text-tinta-suave">
                Vuelo {t.vuelo_codigo} · {f.fechaHora(t.salida_local)}
              </p>
              <h2 className="text-xl font-bold">
                {t.origen.nombre} → {t.destino.nombre}
              </h2>
              <p className="text-sm">{t.pasajero_nombre}</p>
            </div>
            <div className="text-right">
              <p className="text-xs text-tinta-suave">Silla</p>
              <p className="cifra text-3xl font-bold" data-testid="silla-actual">{t.silla}</p>
              <p className="text-xs text-tinta-suave">
                {f.CLASE[t.clase]} · {f.POSICION[t.posicion]}
              </p>
            </div>
          </div>
          <div className="flex flex-wrap gap-2 border-t border-linea pt-4">
            {t.checkin === "REALIZADO" ? (
              <>
                <span className="self-center rounded-md bg-exito-claro px-2 py-1 text-xs font-semibold text-exito">Check-in realizado</span>
                <form action="/checkin/pasabordo" method="post">
                  <input type="hidden" name="tiquete_id" value={t.id} />
                  <input type="hidden" name="apellido" value={acceso?.apellido ?? ""} />
                  <input type="hidden" name="codigo" value={acceso?.codigo ?? ""} />
                  <input type="hidden" name="documento" value={acceso?.documento ?? ""} />
                  <button className={botonClases("secundario", "text-sm")}>Descargar pasabordo</button>
                </form>
              </>
            ) : t.puede_checkin ? (
              <>
                <Boton type="button" onClick={() => confirmar(t)} disabled={pendiente}>
                  Confirmar check-in
                </Boton>
                {t.puede_cambiar_silla ? (
                  <Boton type="button" variante="secundario" onClick={() => abrirMapa(t)} disabled={pendiente}>
                    Cambiar silla
                  </Boton>
                ) : (
                  <span className="self-center text-xs text-tinta-suave">La silla ya se cambió una vez.</span>
                )}
              </>
            ) : (
              <span className="text-sm text-tinta-suave">Este tiquete no admite check-in.</span>
            )}
          </div>
          {mapa && mapa.tiquete.id === t.id && acceso ? (
            <MapaSillas mapa={mapa} cambiar={(silla) => cambiarSillaRapido(acceso, t.id, silla)} alCambiar={reemplazar} />
          ) : null}
        </Tarjeta>
      ))}
    </div>
  );
}
