import Link from "next/link";

import { cerrarSesion } from "@/acciones/auth";
import { api } from "@/lib/api";
import { obtenerSesion } from "@/lib/sesion";
import type { Bandeja, Rol } from "@/lib/tipos";

import { botonClases } from "./ui";

const ENLACES: Record<Rol | "VISITANTE", { href: string; texto: string }[]> = {
  VISITANTE: [
    { href: "/vuelos", texto: "Buscar vuelos" },
    { href: "/noticias", texto: "Noticias" },
    { href: "/checkin", texto: "Check-in" },
  ],
  CLIENTE: [
    { href: "/vuelos", texto: "Buscar vuelos" },
    { href: "/cliente", texto: "Mi cuenta" },
    { href: "/cliente/carrito", texto: "Carrito" },
    { href: "/cliente/reservas", texto: "Mis reservas" },
    { href: "/cliente/monedero", texto: "Monedero" },
    { href: "/cliente/mensajes", texto: "Mensajes" },
    { href: "/checkin", texto: "Check-in" },
    { href: "/perfil", texto: "Perfil" },
  ],
  ADMINISTRADOR: [
    { href: "/admin/vuelos", texto: "Gestión de vuelos" },
    { href: "/admin/vuelos/realizados", texto: "Realizados" },
    { href: "/admin/causales", texto: "Causales" },
    { href: "/admin/mensajes", texto: "Mensajes" },
    { href: "/noticias", texto: "Noticias" },
    { href: "/perfil", texto: "Perfil" },
  ],
  ROOT: [
    { href: "/admin/administradores", texto: "Administradores" },
    { href: "/perfil", texto: "Contraseña" },
  ],
};

const NOMBRE_ROL: Record<Rol, string> = { CLIENTE: "Cliente", ADMINISTRADOR: "Administrador", ROOT: "Root" };

export function Marca() {
  return (
    <span className="flex items-center gap-2 text-lg font-bold tracking-tight">
      <svg aria-hidden viewBox="0 0 24 24" className="h-7 w-7 text-cielo" fill="currentColor">
        <path d="M21.5 15.5v-2l-8-5V3a1.5 1.5 0 0 0-3 0v5.5l-8 5v2l8-2.5V19l-2 1.5V22l3.5-1 3.5 1v-1.5l-2-1.5v-6z" />
      </svg>
      Flight
    </span>
  );
}

export async function EncabezadoSitio() {
  const sesion = await obtenerSesion();
  const enlaces = ENLACES[sesion?.rol ?? "VISITANTE"];
  // HU-029: avisos sin leer del cliente suscrito.
  const sinLeer =
    sesion?.rol === "CLIENTE"
      ? await api<Bandeja>("/notificaciones", { token: sesion.token })
          .then((b) => b.sin_leer)
          .catch(() => 0)
      : 0;
  return (
    <header className="border-b border-linea bg-superficie">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <Link href="/" aria-label="Flight, inicio">
          <Marca />
        </Link>
        <nav aria-label="Principal" className="order-3 flex w-full gap-1 overflow-x-auto sm:order-none sm:w-auto">
          {enlaces.map((e) => (
            <Link
              key={e.href}
              href={e.href}
              className="whitespace-nowrap rounded-lg px-2.5 py-2 text-sm font-medium text-tinta-suave hover:bg-fondo hover:text-tinta"
            >
              {e.texto}
            </Link>
          ))}
        </nav>
        <div className="flex items-center gap-2">
          {sesion ? (
            <>
              <span className="hidden text-right text-xs leading-tight text-tinta-suave sm:block" data-testid="sesion">
                <span className="block font-semibold text-tinta">{sesion.usuario}</span>
                {NOMBRE_ROL[sesion.rol]}
              </span>
              {sesion.rol === "CLIENTE" ? (
                <Link
                  href="/cliente/notificaciones"
                  aria-label={sinLeer ? `Notificaciones, ${sinLeer} sin leer` : "Notificaciones"}
                  className="relative rounded-lg p-2 text-tinta-suave hover:bg-fondo hover:text-tinta"
                  data-testid="campana"
                >
                  <svg aria-hidden viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2">
                    <path d="M18 8a6 6 0 1 0-12 0c0 7-3 9-3 9h18s-3-2-3-9M13.7 21a2 2 0 0 1-3.4 0" />
                  </svg>
                  {sinLeer ? (
                    <span className="cifra absolute -right-0.5 -top-0.5 rounded-full bg-error px-1.5 text-[10px] font-bold text-white">{sinLeer}</span>
                  ) : null}
                </Link>
              ) : null}
              <form action={cerrarSesion}>
                <button className={botonClases("secundario", "px-3 py-2 text-sm")}>Salir</button>
              </form>
            </>
          ) : (
            <>
              <Link href="/login" className={botonClases("fantasma", "px-3 py-2 text-sm")}>
                Iniciar sesión
              </Link>
              <Link href="/registro" className={botonClases("primario", "px-3 py-2 text-sm")}>
                Registrarse
              </Link>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
