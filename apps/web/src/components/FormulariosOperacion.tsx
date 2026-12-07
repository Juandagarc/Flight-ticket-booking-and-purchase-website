"use client";

import { useActionState, useEffect, useRef } from "react";

import {
  cancelarPorFuerzaMayor,
  cancelarVuelo,
  crearCausal,
  crearPromocion,
  editarCausal,
} from "@/acciones/operacion";
import { escogerReembolso, escribirMensaje, reprogramar, responderMensaje } from "@/acciones/viaje";
import { fechaColombia } from "@/lib/fechas";
import type { Causal, EstadoFormulario } from "@/lib/tipos";

import { BotonEnviar } from "./BotonEnviar";
import { Aviso, Campo, Seleccion } from "./ui";

function Mensaje({ estado }: { estado: EstadoFormulario }) {
  if (!estado.mensaje) return null;
  return <Aviso tipo={estado.ok ? "exito" : "error"}>{estado.mensaje}</Aviso>;
}

const hoy = () => new Date().toLocaleDateString("en-CA", { timeZone: "America/Bogota" });

/** HU-022 · Pantalla 29: aplicar promoción. */
export function FormularioPromocion({ codigo }: { codigo: string }) {
  const [estado, accion] = useActionState<EstadoFormulario, FormData>(crearPromocion.bind(null, codigo), {});
  const v = estado.ok ? {} : (estado.valores ?? {});
  const c = estado.campos ?? {};
  return (
    <form action={accion} className="flex flex-col gap-4" noValidate key={JSON.stringify(estado)}>
      <Mensaje estado={estado} />
      <div className="grid gap-4 sm:grid-cols-3">
        <Seleccion etiqueta="Clase" nombre="clase" defaultValue={v.clase ?? "ECONOMICA"} error={c.clase}>
          <option value="ECONOMICA">Económica</option>
          <option value="PRIMERA">Primera</option>
        </Seleccion>
        <Seleccion etiqueta="Descuento" nombre="tipo_descuento" defaultValue={v.tipo_descuento ?? "PORCENTAJE"} error={c.tipo_descuento}>
          <option value="PORCENTAJE">Porcentaje</option>
          <option value="VALOR_FIJO">Valor fijo</option>
        </Seleccion>
        <Campo etiqueta="Valor" nombre="valor" inputMode="numeric" defaultValue={v.valor} error={c.valor} ayuda="Porcentaje (1 a 99) o pesos, según el descuento" required />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <Campo etiqueta="Desde" nombre="fecha_inicio" type="date" min={fechaColombia()} max={fechaColombia({ dias: 366 })} defaultValue={v.fecha_inicio ?? hoy()} error={c.fecha_inicio} required />
        <Campo etiqueta="Hasta" nombre="fecha_fin" type="date" min={fechaColombia()} max={fechaColombia({ dias: 366 })} defaultValue={v.fecha_fin} error={c.fecha_fin} required />
      </div>
      <p className="text-xs text-tinta-suave">Aplica solo a los cupos disponibles: quien ya compró conserva su precio.</p>
      <BotonEnviar className="self-end" pendiente="Aplicando…">Aplicar promoción</BotonEnviar>
    </form>
  );
}

/** HU-023 · Pantalla 30: cancelación ordinaria. */
export function FormularioCancelacion({ codigo }: { codigo: string }) {
  const [estado, accion] = useActionState<EstadoFormulario, FormData>(cancelarVuelo.bind(null, codigo), {});
  return (
    <form action={accion} className="flex flex-col gap-4" noValidate>
      <Mensaje estado={estado} />
      <Campo etiqueta="Motivo" nombre="motivo" defaultValue={estado.valores?.motivo} error={estado.campos?.motivo} required />
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" name="sin_ventas" /> El vuelo no vendió ningún tiquete
      </label>
      <BotonEnviar className="self-end bg-error hover:bg-error/90" pendiente="Cancelando…">Cancelar vuelo</BotonEnviar>
    </form>
  );
}

/** HU-024 · Pantalla 31: cancelación por fuerza mayor. */
export function FormularioFuerzaMayor({ codigo, causales }: { codigo: string; causales: Causal[] }) {
  const [estado, accion] = useActionState<EstadoFormulario, FormData>(cancelarPorFuerzaMayor.bind(null, codigo), {});
  return (
    <form action={accion} className="flex flex-col gap-4" noValidate>
      <Mensaje estado={estado} />
      <Seleccion etiqueta="Causal" nombre="causal_id" defaultValue={estado.valores?.causal_id ?? ""} error={estado.campos?.causal_id}>
        <option value="" disabled>
          Escoge la causal
        </option>
        {causales.map((c) => (
          <option key={c.id} value={c.id}>
            {c.nombre}
          </option>
        ))}
      </Seleccion>
      <Campo etiqueta="Observación (opcional)" nombre="observacion" defaultValue={estado.valores?.observacion} />
      <p className="text-xs text-tinta-suave">
        Cada comprador recibe un correo y escoge entre el reembolso del 100 % o la reprogramación.
      </p>
      <BotonEnviar className="self-end bg-error hover:bg-error/90" pendiente="Cancelando…">Cancelar por fuerza mayor</BotonEnviar>
    </form>
  );
}

/** HU-025 · Pantalla 32: nueva causal. */
export function FormularioCausal() {
  const [estado, accion] = useActionState<EstadoFormulario, FormData>(crearCausal, {});
  const v = estado.ok ? {} : (estado.valores ?? {});
  return (
    <form action={accion} className="flex flex-col gap-4" noValidate key={JSON.stringify(estado)}>
      <Mensaje estado={estado} />
      <Campo etiqueta="Nombre" nombre="nombre" defaultValue={v.nombre} error={estado.campos?.nombre} required />
      <Campo etiqueta="Descripción" nombre="descripcion" defaultValue={v.descripcion} error={estado.campos?.descripcion} />
      <BotonEnviar className="self-end">Crear causal</BotonEnviar>
    </form>
  );
}

export function FormularioEditarCausal({ causal }: { causal: Causal }) {
  const [estado, accion] = useActionState<EstadoFormulario, FormData>(editarCausal.bind(null, causal.id), {});
  const v = estado.valores ?? { nombre: causal.nombre, descripcion: causal.descripcion ?? "" };
  return (
    <form action={accion} className="flex flex-col gap-3" noValidate key={JSON.stringify(estado)}>
      <Mensaje estado={estado} />
      <div className="grid gap-3 sm:grid-cols-[1fr_2fr]">
        <Campo etiqueta="Nombre" nombre={`nombre-${causal.id}`} defaultValue={v.nombre} error={estado.campos?.nombre} />
        <Campo etiqueta="Descripción" nombre={`descripcion-${causal.id}`} defaultValue={v.descripcion} />
      </div>
      <BotonEnviar className="self-end px-3 py-1.5 text-sm">Guardar</BotonEnviar>
    </form>
  );
}

/** HU-027 · Pantalla 19: el comprador escoge el reembolso. */
export function FormularioReembolso({ codigo }: { codigo: string }) {
  const [estado, accion] = useActionState<EstadoFormulario, FormData>(escogerReembolso, {});
  return (
    <form action={accion} className="flex flex-col gap-3">
      <input type="hidden" name="codigo" value={codigo} />
      <Mensaje estado={estado} />
      <BotonEnviar pendiente="Reembolsando…">Quiero el reembolso del 100 %</BotonEnviar>
    </form>
  );
}

/** HU-028: escoger el vuelo nuevo. */
export function BotonReprogramar({ codigo, vuelo }: { codigo: string; vuelo: string }) {
  const [estado, accion] = useActionState<EstadoFormulario, FormData>(reprogramar, {});
  return (
    <form action={accion} className="flex flex-col items-end gap-2">
      <input type="hidden" name="codigo" value={codigo} />
      <input type="hidden" name="vuelo" value={vuelo} />
      {estado.mensaje ? <Aviso tipo="error">{estado.mensaje}</Aviso> : null}
      <BotonEnviar pendiente="Reprogramando…" className="text-sm">
        Escoger este vuelo
      </BotonEnviar>
    </form>
  );
}

/** HU-030 · Pantalla 24: escribir a la administración. */
export function FormularioMensajeNuevo() {
  const [estado, accion] = useActionState<EstadoFormulario, FormData>(escribirMensaje, {});
  const v = estado.valores ?? {};
  return (
    <form action={accion} className="flex flex-col gap-4" noValidate key={JSON.stringify(estado)}>
      <Mensaje estado={estado} />
      <Campo etiqueta="Asunto" nombre="asunto" defaultValue={v.asunto} error={estado.campos?.asunto} required />
      <div className="flex flex-col gap-1.5">
        <label htmlFor="texto" className="text-sm font-medium">
          Mensaje
        </label>
        <textarea
          id="texto"
          name="texto"
          rows={4}
          defaultValue={v.texto}
          className="rounded-lg border border-linea bg-superficie px-3.5 py-2.5 text-[15px] outline-none focus:border-cielo focus:ring-2 focus:ring-cielo/20"
        />
        {estado.campos?.texto ? <p className="text-sm text-error">{estado.campos.texto}</p> : null}
      </div>
      <BotonEnviar className="self-end" pendiente="Enviando…">Enviar mensaje</BotonEnviar>
    </form>
  );
}

/** HU-030 y HU-031: responder en el mismo hilo. */
export function FormularioRespuesta({ id }: { id: string }) {
  const [estado, accion] = useActionState<EstadoFormulario, FormData>(responderMensaje.bind(null, id), {});
  const formulario = useRef<HTMLFormElement>(null);
  useEffect(() => {
    if (estado.ok) formulario.current?.reset();
  }, [estado]);
  return (
    <form ref={formulario} action={accion} className="flex flex-col gap-3" noValidate>
      {estado.ok ? null : <Mensaje estado={estado} />}
      <label htmlFor="texto" className="text-sm font-medium">
        Respuesta
      </label>
      <textarea
        id="texto"
        name="texto"
        rows={3}
        defaultValue={estado.ok ? "" : estado.valores?.texto}
        className="rounded-lg border border-linea bg-superficie px-3.5 py-2.5 text-[15px] outline-none focus:border-cielo focus:ring-2 focus:ring-cielo/20"
      />
      {estado.campos?.texto ? <p className="text-sm text-error">{estado.campos.texto}</p> : null}
      <BotonEnviar className="self-end" pendiente="Enviando…">Enviar</BotonEnviar>
    </form>
  );
}
