"use server";

import { randomBytes } from "node:crypto";

import { revalidatePath } from "next/cache";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { api, ApiError, estadoDeError } from "@/lib/api";
import { exigirSesion, obtenerSesion } from "@/lib/sesion";
import type {
  Chatbot,
  ConversacionDetalle,
  EstadoFormulario,
  MapaSillas,
  ReservaDetalle,
  Tiquete,
} from "@/lib/tipos";

const texto = (form: FormData, campo: string) => String(form.get(campo) ?? "").trim();

export type Resultado<T> = { ok: true; datos: T } | { ok: false; mensaje: string };

async function intentar<T>(fn: () => Promise<T>): Promise<Resultado<T>> {
  try {
    return { ok: true, datos: await fn() };
  } catch (e) {
    if (e instanceof ApiError) {
      const detalle = Object.values(e.campos)[0];
      return { ok: false, mensaje: detalle && e.codigo === "DATOS_INVALIDOS" ? detalle : e.message };
    }
    throw e;
  }
}

// --- HU-019 Check-in rápido y HU-021 cambio de silla sin sesión ------------------------

export interface Acceso {
  codigo?: string;
  documento?: string;
  apellido: string;
}

function limpiar(a: Acceso) {
  return {
    apellido: a.apellido.trim(),
    codigo: a.codigo?.trim() || null,
    documento: a.documento?.trim() || null,
  };
}

export async function buscarCheckin(acceso: Acceso) {
  return intentar(() => api<Tiquete[]>("/checkin/buscar", { metodo: "POST", cuerpo: limpiar(acceso) }));
}

export async function confirmarCheckin(acceso: Acceso, tiqueteId: string) {
  return intentar(() =>
    api<Tiquete>("/checkin/confirmar", { metodo: "POST", cuerpo: { ...limpiar(acceso), tiquete_id: tiqueteId } }),
  );
}

export async function mapaRapido(acceso: Acceso, tiqueteId: string) {
  return intentar(() =>
    api<MapaSillas>("/checkin/sillas", { metodo: "POST", cuerpo: { ...limpiar(acceso), tiquete_id: tiqueteId } }),
  );
}

export async function cambiarSillaRapido(acceso: Acceso, tiqueteId: string, silla: number) {
  return intentar(() =>
    api<Tiquete>("/checkin/silla", { metodo: "POST", cuerpo: { ...limpiar(acceso), tiquete_id: tiqueteId, silla } }),
  );
}

// --- HU-020 Check-in de la compra y HU-021 cambio de silla del cliente -------------------

export async function checkinDeLaCompra(form: FormData) {
  const sesion = await exigirSesion("CLIENTE");
  const codigo = texto(form, "codigo");
  await api<ReservaDetalle>(`/reservas/${encodeURIComponent(codigo)}/checkin`, {
    metodo: "POST",
    token: sesion.token,
    cuerpo: { vuelo_codigo: texto(form, "vuelo") },
  });
  revalidatePath(`/cliente/reservas/${codigo}`);
  redirect(`/cliente/reservas/${codigo}?checkin=1`);
}

export async function cambiarSillaCliente(codigo: string, tiqueteId: string, silla: number) {
  const sesion = await exigirSesion("CLIENTE");
  const r = await intentar(() =>
    api<Tiquete>(`/reservas/${encodeURIComponent(codigo)}/tiquetes/${tiqueteId}/silla`, {
      metodo: "POST",
      token: sesion.token,
      cuerpo: { silla },
    }),
  );
  if (r.ok) revalidatePath(`/cliente/reservas/${codigo}`);
  return r;
}

// --- HU-027 y HU-028 Vuelo cancelado -----------------------------------------------------

export async function escogerReembolso(_: EstadoFormulario, form: FormData): Promise<EstadoFormulario> {
  const sesion = await exigirSesion("CLIENTE");
  const codigo = texto(form, "codigo");
  try {
    await api(`/reservas/${encodeURIComponent(codigo)}/reembolso`, { metodo: "POST", token: sesion.token });
  } catch (e) {
    return estadoDeError(e);
  }
  revalidatePath("/cliente", "layout");
  redirect(`/cliente/reservas/${codigo}?reembolsada=1`);
}

export async function reprogramar(_: EstadoFormulario, form: FormData): Promise<EstadoFormulario> {
  const sesion = await exigirSesion("CLIENTE");
  const codigo = texto(form, "codigo");
  let nueva: ReservaDetalle;
  try {
    nueva = await api<ReservaDetalle>(`/reservas/${encodeURIComponent(codigo)}/reprogramacion`, {
      metodo: "POST",
      token: sesion.token,
      cuerpo: { vuelo_codigo: texto(form, "vuelo") },
    });
  } catch (e) {
    return estadoDeError(e);
  }
  revalidatePath("/cliente", "layout");
  redirect(`/cliente/reservas/${nueva.codigo}?reprogramada=1`);
}

// --- HU-029 Suscripción y notificaciones -------------------------------------------------

export async function cambiarSuscripcion(form: FormData) {
  const sesion = await exigirSesion("CLIENTE");
  await api("/suscripcion", { metodo: texto(form, "activar") === "1" ? "POST" : "DELETE", token: sesion.token });
  revalidatePath("/cliente", "layout");
}

export async function marcarNotificacionesLeidas() {
  const sesion = await exigirSesion("CLIENTE");
  await api("/notificaciones/leidas", { metodo: "POST", token: sesion.token });
  revalidatePath("/", "layout");
}

// --- HU-030 y HU-031 Mensajería ---------------------------------------------------------

export async function escribirMensaje(_: EstadoFormulario, form: FormData): Promise<EstadoFormulario> {
  const sesion = await exigirSesion("CLIENTE");
  const valores = { asunto: texto(form, "asunto"), texto: texto(form, "texto") };
  let c: ConversacionDetalle;
  try {
    c = await api<ConversacionDetalle>("/conversaciones", { metodo: "POST", token: sesion.token, cuerpo: valores });
  } catch (e) {
    return estadoDeError(e, valores);
  }
  revalidatePath("/cliente/mensajes");
  redirect(`/cliente/mensajes/${c.id}`);
}

export async function responderMensaje(id: string, _: EstadoFormulario, form: FormData): Promise<EstadoFormulario> {
  const sesion = await exigirSesion("CLIENTE", "ADMINISTRADOR");
  const valor = texto(form, "texto");
  try {
    await api(`/conversaciones/${encodeURIComponent(id)}/mensajes`, { metodo: "POST", token: sesion.token, cuerpo: { texto: valor } });
  } catch (e) {
    return estadoDeError(e, { texto: valor });
  }
  revalidatePath(sesion.rol === "CLIENTE" ? `/cliente/mensajes/${id}` : `/admin/mensajes/${id}`);
  return { ok: true, mensaje: "Mensaje enviado." };
}

// --- HU-033 Chatbot ---------------------------------------------------------------------

const COOKIE_CHAT = "chat_sesion";

async function sesionDeChat(): Promise<string> {
  const almacen = await cookies();
  let id = almacen.get(COOKIE_CHAT)?.value;
  if (!id || !/^[A-Za-z0-9_-]{8,64}$/.test(id)) {
    id = randomBytes(16).toString("hex");
    almacen.set(COOKIE_CHAT, id, { httpOnly: true, sameSite: "lax", path: "/", maxAge: 60 * 60 * 24 * 30 });
  }
  return id;
}

export async function cargarChatbot() {
  const sesion = await obtenerSesion();
  const id = await sesionDeChat();
  return intentar(() => api<Chatbot>("/chatbot", { token: sesion?.token, consulta: { sesion_id: id } }));
}

export async function enviarAlChatbot(mensaje: string) {
  const sesion = await obtenerSesion();
  const id = await sesionDeChat();
  return intentar(() =>
    api<Chatbot>("/chatbot", { metodo: "POST", token: sesion?.token, cuerpo: { sesion_id: id, texto: mensaje.slice(0, 500) } }),
  );
}
