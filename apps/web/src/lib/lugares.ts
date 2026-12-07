import catalogo from "./lugares.json";

/**
 * Lugares de nacimiento que acepta la API: "Municipio, Departamento" para Colombia
 * y el nombre del país para quien nació en el exterior.
 */
export const LUGARES_NACIMIENTO: string[] = [
  ...Object.entries(catalogo.colombia as Record<string, string[]>).flatMap(([departamento, municipios]) =>
    municipios.map((m) => `${m}, ${departamento}`),
  ),
  ...catalogo.paises,
];
