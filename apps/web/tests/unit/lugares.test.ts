import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

import { LUGARES_NACIMIENTO } from "@/lib/lugares";

describe("lugares de nacimiento", () => {
  it("usa el mismo catálogo que la API", () => {
    const api = readFileSync(resolve(__dirname, "../../../api/app/catalogos/lugares.json"), "utf8");
    const web = readFileSync(resolve(__dirname, "../../src/lib/lugares.json"), "utf8");
    expect(web).toBe(api);
  });

  it("incluye municipios con su departamento y países, pero no lugares inventados", () => {
    expect(LUGARES_NACIMIENTO).toContain("Pereira, Risaralda");
    expect(LUGARES_NACIMIENTO).toContain("Armenia, Quindío");
    expect(LUGARES_NACIMIENTO).toContain("España");
    expect(LUGARES_NACIMIENTO).not.toContain("Mordor");
  });
});
