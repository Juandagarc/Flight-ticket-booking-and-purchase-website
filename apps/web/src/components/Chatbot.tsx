"use client";

import Link from "next/link";
import { useEffect, useRef, useState, useTransition } from "react";

import { cargarChatbot, enviarAlChatbot } from "@/acciones/viaje";
import * as f from "@/lib/formato";
import type { MensajeChatbot } from "@/lib/tipos";

import { cx } from "./ui";

const SUGERENCIAS = ["Vuelos de Pereira a Cartagena", "¿Qué me recomiendas?", "¿Cómo hago el check-in?"];

/** HU-033 · Pantalla 07: asistente del portal, una conversación por usuario. */
export function Chatbot() {
  const [abierto, setAbierto] = useState(false);
  const [mensajes, setMensajes] = useState<MensajeChatbot[]>([]);
  const [cargado, setCargado] = useState(false);
  const [texto, setTexto] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pendiente, iniciar] = useTransition();
  const fin = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!abierto || cargado) return;
    iniciar(async () => {
      const r = await cargarChatbot();
      if (r.ok) setMensajes(r.datos.mensajes);
      setCargado(true);
    });
  }, [abierto, cargado]);

  useEffect(() => {
    fin.current?.scrollIntoView({ block: "end" });
  }, [mensajes, abierto]);

  function enviar(valor: string) {
    const limpio = valor.trim();
    if (!limpio) return;
    setTexto("");
    setError(null);
    setMensajes((m) => [...m, { emisor: "USUARIO", texto: limpio, fecha: new Date().toISOString(), acciones: [], vuelos: [] }]);
    iniciar(async () => {
      const r = await enviarAlChatbot(limpio);
      if (r.ok) setMensajes(r.datos.mensajes);
      else setError(r.mensaje);
    });
  }

  return (
    <div className="fixed bottom-4 right-4 z-40 flex flex-col items-end gap-3 sm:bottom-6 sm:right-6">
      {abierto ? (
        <section
          aria-label="Asistente"
          className="flex h-[32rem] max-h-[75vh] w-[min(24rem,calc(100vw-2rem))] flex-col overflow-hidden rounded-2xl border border-linea bg-superficie shadow-xl"
        >
          <header className="flex items-center justify-between bg-cielo px-4 py-3 text-white">
            <div>
              <p className="font-semibold">Asistente Flight</p>
              <p className="text-xs opacity-80">Te ayudo a buscar, reservar y comprar</p>
            </div>
            <button type="button" onClick={() => setAbierto(false)} aria-label="Cerrar asistente" className="rounded p-1 hover:bg-white/15">
              ✕
            </button>
          </header>
          <div className="flex-1 space-y-3 overflow-y-auto bg-fondo p-3" data-testid="chat-mensajes">
            {cargado && mensajes.length === 0 ? (
              <p className="rounded-xl bg-superficie p-3 text-sm">
                Hola. Puedo buscar vuelos, recomendarte destinos y contarte cómo reservar o hacer el check-in.
              </p>
            ) : null}
            {mensajes.map((m, i) => (
              <div key={`${m.fecha}-${i}`} className={cx("flex flex-col gap-2", m.emisor === "USUARIO" ? "items-end" : "items-start")}>
                <p
                  className={cx(
                    "max-w-[85%] whitespace-pre-wrap rounded-2xl px-3 py-2 text-sm",
                    m.emisor === "USUARIO" ? "bg-cielo text-white" : "bg-superficie",
                  )}
                  data-testid={m.emisor === "ASISTENTE" ? "chat-respuesta" : undefined}
                >
                  {m.texto}
                </p>
                {m.vuelos.map((v) => (
                  <Link
                    key={v.codigo}
                    href={`/reservar/${v.codigo}`}
                    className="w-[85%] rounded-xl border border-linea bg-superficie px-3 py-2 text-xs hover:border-cielo"
                  >
                    <span className="block font-semibold">
                      {v.origen} → {v.destino}
                    </span>
                    {v.codigo} · {f.fechaHora(v.salida_local)} · desde {f.precio(v.precio_desde)}
                    {v.motivo ? <span className="block text-cielo-oscuro">{v.motivo}</span> : null}
                  </Link>
                ))}
                {m.acciones.length ? (
                  <div className="flex flex-wrap gap-1.5">
                    {m.acciones.map((a) => (
                      <Link key={a.url} href={a.url} className="rounded-full border border-cielo px-2.5 py-1 text-xs font-semibold text-cielo hover:bg-cielo-claro">
                        {a.etiqueta}
                      </Link>
                    ))}
                  </div>
                ) : null}
              </div>
            ))}
            {pendiente && cargado ? <p className="text-xs text-tinta-suave">Escribiendo…</p> : null}
            {error ? <p className="text-xs text-error">{error}</p> : null}
            <div ref={fin} />
          </div>
          {cargado && mensajes.length === 0 ? (
            <div className="flex flex-wrap gap-1.5 border-t border-linea px-3 pt-2">
              {SUGERENCIAS.map((s) => (
                <button key={s} type="button" onClick={() => enviar(s)} className="rounded-full bg-fondo px-2.5 py-1 text-xs hover:bg-cielo-claro">
                  {s}
                </button>
              ))}
            </div>
          ) : null}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              enviar(texto);
            }}
            className="flex gap-2 p-3"
          >
            <label htmlFor="chat-texto" className="sr-only">
              Mensaje para el asistente
            </label>
            <input
              id="chat-texto"
              value={texto}
              onChange={(e) => setTexto(e.target.value)}
              maxLength={500}
              placeholder="Escribe tu mensaje"
              className="min-w-0 flex-1 rounded-lg border border-linea px-3 py-2 text-sm outline-none focus:border-cielo"
            />
            <button type="submit" disabled={pendiente || !texto.trim()} className="rounded-lg bg-cielo px-3 py-2 text-sm font-semibold text-white disabled:opacity-60">
              Enviar
            </button>
          </form>
        </section>
      ) : null}
      <button
        type="button"
        onClick={() => setAbierto((a) => !a)}
        aria-label={abierto ? "Ocultar asistente" : "Abrir asistente"}
        aria-expanded={abierto}
        className="flex h-14 w-14 items-center justify-center rounded-full bg-cielo text-white shadow-lg transition hover:bg-cielo-oscuro"
      >
        <svg aria-hidden viewBox="0 0 24 24" className="h-6 w-6" fill="none" stroke="currentColor" strokeWidth="2">
          <path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z" />
        </svg>
      </button>
    </div>
  );
}
