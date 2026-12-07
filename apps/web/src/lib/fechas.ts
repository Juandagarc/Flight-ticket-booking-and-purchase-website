/** Fecha de hoy en Colombia como AAAA-MM-DD, desplazada en años o días. */
export function fechaColombia({ anios = 0, dias = 0 }: { anios?: number; dias?: number } = {}): string {
  const hoy = new Date(new Date().toLocaleString("en-US", { timeZone: "America/Bogota" }));
  hoy.setFullYear(hoy.getFullYear() + anios);
  hoy.setDate(hoy.getDate() + dias);
  const dos = (n: number) => String(n).padStart(2, "0");
  return `${hoy.getFullYear()}-${dos(hoy.getMonth() + 1)}-${dos(hoy.getDate())}`;
}
