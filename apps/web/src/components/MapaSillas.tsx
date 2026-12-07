"use client";

import { useMemo, useState, useTransition } from "react";

import type { Resultado } from "@/acciones/viaje";
import * as f from "@/lib/formato";
import type { MapaSillas as Mapa, Tiquete } from "@/lib/tipos";

import { Aviso, Boton, cx } from "./ui";

/**
 * HU-021 · Pantallas 13 y 21: mapa gráfico del avión. Distribución fija con ventana, centro y
 * pasillo (RF-46, RF-76); las sillas reservadas o compradas salen como no disponibles (RF-75).
 */
export function MapaSillas({
  mapa,
  cambiar,
  alCambiar,
}: {
  mapa: Mapa;
  cambiar: (silla: number) => Promise<Resultado<Tiquete>>;
  alCambiar?: (t: Tiquete) => void;
}) {
  const [seleccion, setSeleccion] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [hecho, setHecho] = useState<Tiquete | null>(null);
  const [pendiente, iniciar] = useTransition();
  const clase = mapa.tiquete.clase;
  const bloqueado = Boolean(mapa.motivo_no_disponible) || hecho !== null;

  const [izquierda, derecha] = mapa.columnas.split("-");
  const filas = useMemo(() => {
    const porFila = new Map<number, Map<string, (typeof mapa.sillas)[number]>>();
    for (const s of mapa.sillas) {
      if (!porFila.has(s.fila)) porFila.set(s.fila, new Map());
      porFila.get(s.fila)!.set(s.columna, s);
    }
    return [...porFila.entries()].sort((a, b) => a[0] - b[0]);
  }, [mapa]);

  const elegida = mapa.sillas.find((s) => s.numero === seleccion);

  function confirmar() {
    if (!seleccion) return;
    setError(null);
    iniciar(async () => {
      const r = await cambiar(seleccion);
      if (r.ok) {
        setHecho(r.datos);
        alCambiar?.(r.datos);
      } else setError(r.mensaje);
    });
  }

  function Asiento({ s }: { s: (typeof mapa.sillas)[number] | undefined }) {
    if (!s) return <span className="h-9 w-9" />;
    const propia = hecho ? s.numero === hecho.silla : s.propia;
    const ocupada = hecho ? (s.ocupada || s.propia) && s.numero !== hecho.silla : s.ocupada;
    const otraClase = s.clase !== clase;
    const disponible = !bloqueado && !ocupada && !propia && !otraClase;
    return (
      <button
        type="button"
        disabled={!disponible}
        onClick={() => setSeleccion(s.numero)}
        aria-label={`Silla ${s.numero}, ${f.POSICION[s.posicion].toLowerCase()}${ocupada ? ", ocupada" : propia ? ", tu silla" : ""}`}
        aria-pressed={seleccion === s.numero}
        data-silla={s.numero}
        className={cx(
          "cifra h-9 w-9 rounded-md border text-[11px] font-semibold transition",
          propia && "border-cielo bg-cielo text-white",
          !propia && seleccion === s.numero && "border-atardecer bg-atardecer text-white",
          !propia && seleccion !== s.numero && ocupada && "border-linea bg-linea text-tinta-suave/60",
          !propia && seleccion !== s.numero && !ocupada && otraClase && "border-dashed border-linea bg-fondo text-tinta-suave/50",
          disponible && seleccion !== s.numero && "border-linea bg-superficie hover:border-cielo hover:text-cielo",
        )}
      >
        {s.numero}
      </button>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      {mapa.motivo_no_disponible && !hecho ? <Aviso>{mapa.motivo_no_disponible}</Aviso> : null}
      {hecho ? <Aviso tipo="exito">Listo. Tu nueva silla es la {hecho.silla} ({f.POSICION[hecho.posicion].toLowerCase()}).</Aviso> : null}
      {error ? <Aviso tipo="error">{error}</Aviso> : null}

      <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-tinta-suave">
        <span className="flex items-center gap-1"><span className="h-3 w-3 rounded-sm bg-cielo" /> Tu silla</span>
        <span className="flex items-center gap-1"><span className="h-3 w-3 rounded-sm border border-linea bg-superficie" /> Libre</span>
        <span className="flex items-center gap-1"><span className="h-3 w-3 rounded-sm bg-linea" /> Ocupada</span>
        <span className="flex items-center gap-1"><span className="h-3 w-3 rounded-sm border border-dashed border-linea bg-fondo" /> Otra clase</span>
      </div>

      <div className="max-h-[28rem] overflow-y-auto rounded-2xl border border-linea bg-fondo p-4" data-testid="mapa-sillas">
        <div className="mx-auto flex w-fit flex-col gap-1.5">
          <div className="mb-1 flex items-center gap-1.5 text-center text-[10px] font-semibold text-tinta-suave">
            <span className="w-6" />
            {izquierda.split("").map((c) => <span key={c} className="w-9">{c}</span>)}
            <span className="w-6" />
            {derecha.split("").map((c) => <span key={c} className="w-9">{c}</span>)}
          </div>
          {filas.map(([fila, sillas]) => {
            const primera = [...sillas.values()].every((x) => x.clase === "PRIMERA");
            return (
              <div key={fila} className={cx("flex items-center gap-1.5", primera && "rounded-md bg-cielo-claro/60")}>
                <span className="cifra w-6 text-right text-[10px] text-tinta-suave">{fila}</span>
                {izquierda.split("").map((c) => <Asiento key={c} s={sillas.get(c)} />)}
                <span className="w-6" />
                {derecha.split("").map((c) => <Asiento key={c} s={sillas.get(c)} />)}
              </div>
            );
          })}
        </div>
      </div>

      {!bloqueado ? (
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-sm text-tinta-suave">
            {elegida
              ? `Silla ${elegida.numero} · ${f.POSICION[elegida.posicion]} · fila ${elegida.fila}`
              : `Escoge una silla libre de ${f.CLASE[clase].toLowerCase()}. Solo puedes cambiarla una vez.`}
          </p>
          <Boton type="button" onClick={confirmar} disabled={!seleccion || pendiente}>
            {pendiente ? "Cambiando…" : "Confirmar cambio de silla"}
          </Boton>
        </div>
      ) : null}
    </div>
  );
}
