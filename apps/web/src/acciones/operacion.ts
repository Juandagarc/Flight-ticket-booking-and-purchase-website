"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { api, estadoDeError } from "@/lib/api";
import { exigirSesion } from "@/lib/sesion";
import type { EstadoFormulario } from "@/lib/tipos";

const texto = (form: FormData, campo: string) => String(form.get(campo) ?? "").trim();

/** HU-022: promoción sobre la tarifa de una clase, solo para los cupos disponibles. */
export async function crearPromocion(codigo: string, _: EstadoFormulario, form: FormData): Promise<EstadoFormulario> {
  const sesion = await exigirSesion("ADMINISTRADOR");
  const valores = {
    clase: texto(form, "clase"),
    tipo_descuento: texto(form, "tipo_descuento"),
    valor: texto(form, "valor").replace(/[.\s$%]/g, "").replace(",", "."),
    fecha_inicio: texto(form, "fecha_inicio"),
    fecha_fin: texto(form, "fecha_fin"),
  };
  try {
    await api(`/vuelos/${encodeURIComponent(codigo)}/promociones`, { metodo: "POST", token: sesion.token, cuerpo: valores });
  } catch (e) {
    return estadoDeError(e, valores);
  }
  revalidatePath(`/admin/vuelos/${codigo}`);
  return { ok: true, mensaje: "Promoción aplicada y publicada en Noticias." };
}

export async function desactivarPromocion(form: FormData) {
  const sesion = await exigirSesion("ADMINISTRADOR");
  await api(`/promociones/${encodeURIComponent(texto(form, "id"))}/desactivar`, { metodo: "POST", token: sesion.token });
  revalidatePath(`/admin/vuelos/${texto(form, "vuelo")}`);
}

/** HU-023: cancelación ordinaria, solo sin tiquetes vendidos. */
export async function cancelarVuelo(codigo: string, _: EstadoFormulario, form: FormData): Promise<EstadoFormulario> {
  const sesion = await exigirSesion("ADMINISTRADOR");
  const motivo = texto(form, "motivo");
  try {
    await api(`/vuelos/${encodeURIComponent(codigo)}/cancelar`, {
      metodo: "POST",
      token: sesion.token,
      cuerpo: { motivo, sin_ventas: form.get("sin_ventas") === "on" },
    });
  } catch (e) {
    return estadoDeError(e, { motivo });
  }
  revalidatePath("/admin/vuelos", "layout");
  redirect(`/admin/vuelos?cancelado=${codigo}`);
}

/** HU-024: cancelación por fuerza mayor; cada comprador decide reembolso o reprogramación. */
export async function cancelarPorFuerzaMayor(codigo: string, _: EstadoFormulario, form: FormData): Promise<EstadoFormulario> {
  const sesion = await exigirSesion("ADMINISTRADOR");
  const causal = texto(form, "causal_id");
  const observacion = texto(form, "observacion");
  if (!causal) return { ok: false, mensaje: "Escoge la causal.", campos: { causal_id: "Escoge la causal." } };
  try {
    await api(`/vuelos/${encodeURIComponent(codigo)}/cancelar-fuerza-mayor`, {
      metodo: "POST",
      token: sesion.token,
      cuerpo: { causal_id: Number(causal), observacion: observacion || null },
    });
  } catch (e) {
    return estadoDeError(e, { causal_id: causal, observacion });
  }
  revalidatePath("/admin/vuelos", "layout");
  redirect(`/admin/vuelos?cancelado=${codigo}&fuerza_mayor=1`);
}

/** HU-025: crear una causal de fuerza mayor. */
export async function crearCausal(_: EstadoFormulario, form: FormData): Promise<EstadoFormulario> {
  const sesion = await exigirSesion("ADMINISTRADOR");
  const valores = { nombre: texto(form, "nombre"), descripcion: texto(form, "descripcion") };
  try {
    await api("/causales", { metodo: "POST", token: sesion.token, cuerpo: { ...valores, descripcion: valores.descripcion || null } });
  } catch (e) {
    return estadoDeError(e, valores);
  }
  revalidatePath("/admin/causales");
  return { ok: true, mensaje: `Causal «${valores.nombre}» creada.` };
}

/** HU-025: editar nombre y descripción de una causal. */
export async function editarCausal(id: number, _: EstadoFormulario, form: FormData): Promise<EstadoFormulario> {
  const sesion = await exigirSesion("ADMINISTRADOR");
  const valores = { nombre: texto(form, `nombre-${id}`), descripcion: texto(form, `descripcion-${id}`) };
  try {
    await api(`/causales/${id}`, { metodo: "PUT", token: sesion.token, cuerpo: { ...valores, descripcion: valores.descripcion || null } });
  } catch (e) {
    return estadoDeError(e, valores);
  }
  revalidatePath("/admin/causales");
  return { ok: true, mensaje: "Cambios guardados." };
}

export async function cambiarEstadoCausal(form: FormData) {
  const sesion = await exigirSesion("ADMINISTRADOR");
  await api(`/causales/${Number(texto(form, "id"))}`, {
    metodo: "PUT",
    token: sesion.token,
    cuerpo: { activa: texto(form, "activa") === "1" },
  });
  revalidatePath("/admin/causales");
}
