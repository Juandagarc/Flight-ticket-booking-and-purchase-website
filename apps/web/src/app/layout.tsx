import type { Metadata } from "next";

import { Chatbot } from "@/components/Chatbot";
import { EncabezadoSitio } from "@/components/EncabezadoSitio";
import { obtenerSesion } from "@/lib/sesion";

import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Flight · Tiquetes aéreos", template: "%s · Flight" },
  description: "Compra y reserva de tiquetes aéreos en línea: vuelos nacionales e internacionales directos.",
};

export default async function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  // HU-033: el asistente atiende a visitantes y clientes.
  const sesion = await obtenerSesion();
  const conAsistente = !sesion || sesion.rol === "CLIENTE";
  return (
    <html lang="es">
      <body className="min-h-screen">
        <EncabezadoSitio />
        <main className="mx-auto w-full max-w-6xl px-4 pb-16 pt-6 sm:px-6">{children}</main>
        <footer className="border-t border-linea py-6 text-center text-xs text-tinta-suave">
          Flight · Laboratorio de Software 2026-02 · Universidad Tecnológica de Pereira
        </footer>
        {conAsistente ? <Chatbot /> : null}
      </body>
    </html>
  );
}
