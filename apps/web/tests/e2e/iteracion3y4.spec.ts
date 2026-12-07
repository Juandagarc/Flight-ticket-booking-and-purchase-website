import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

/**
 * Recorrido de las iteraciones 3 (HU-019 a HU-028) y 4 (HU-029 a HU-033).
 * Los vuelos, el cliente y sus compras se preparan por la API; lo que se prueba se hace en pantalla.
 */

const API = "http://localhost:8000";
const ROOT_PASSWORD = process.env.E2E_ROOT_PASSWORD ?? "root-e2e";
const sufijo = Date.now().toString().slice(-7);
const cliente = { usuario: `viaje${sufijo}`, clave: "clave-cliente", documento: `30${sufijo}` };
const admin = { usuario: `opr${sufijo}`, clave: "clave-admin-e2e" };
const v: Record<string, string> = {};
const compras: Record<string, string> = {};
let tokenAdmin = "";
let tokenCliente = "";

function enDias(dias: number) {
  return new Date(Date.now() + dias * 86_400_000).toISOString().slice(0, 10);
}

async function token(request: APIRequestContext, usuario: string, clave: string) {
  const r = await request.post(`${API}/auth/login`, { data: { nombre_usuario: usuario, contrasena: clave } });
  expect(r.ok()).toBeTruthy();
  return (await r.json()).access_token as string;
}

const viajero = (documento: string, apellidos = "Torres Marín") => ({
  documento,
  nombres: "Sofía",
  apellidos,
  fecha_nacimiento: "1990-02-10",
  genero: "FEMENINO",
  telefono: "3001234567",
  correo: `${documento.toLowerCase()}@example.com`,
  nombre_contacto: "Luis Torres",
  telefono_contacto: "3109876543",
});

async function entrar(page: Page, usuario: string, clave: string) {
  await page.goto("/login");
  await page.getByLabel("Usuario", { exact: true }).fill(usuario);
  await page.getByLabel("Contraseña").fill(clave);
  await page.getByRole("button", { name: "Iniciar sesión" }).click();
  await page.waitForURL(/\/(cliente|admin)/);
}

test.describe.serial("Iteraciones 3 y 4", () => {
  test.beforeAll(async ({ request }) => {
    const root = await token(request, "root", ROOT_PASSWORD);
    await request.post(`${API}/administradores`, {
      data: { nombre_usuario: admin.usuario, contrasena: admin.clave },
      headers: { Authorization: `Bearer ${root}` },
    });
    tokenAdmin = await token(request, admin.usuario, admin.clave);
    const programar = async (nombre: string, origen: string, destino: string, dias: number) => {
      const r = await request.post(`${API}/vuelos`, {
        headers: { Authorization: `Bearer ${tokenAdmin}` },
        data: { origen, destino, fecha_salida: enDias(dias), hora_salida: "10:00", tarifa_primera: "700000", tarifa_economica: "300000" },
      });
      expect(r.status(), await r.text()).toBe(201);
      v[nombre] = (await r.json()).codigo;
    };
    await programar("promo", "PEI", "BAQ", 6);
    await programar("checkin", "PEI", "CUC", 7);
    await programar("cancelado", "PEI", "LET", 8);
    await programar("alterno", "PEI", "LET", 12);
    await programar("sinVentas", "CLO", "MVP", 9);

    const r = await request.post(`${API}/auth/registro`, {
      data: {
        documento: cliente.documento,
        tipo_documento: "CEDULA",
        nombres: "Sofía",
        apellidos: "Torres Marín",
        fecha_nacimiento: "1990-02-10",
        lugar_nacimiento: "Pereira",
        direccion_facturacion: "Calle 14 # 9-20",
        genero: "FEMENINO",
        correo: `viaje${sufijo}@example.com`,
        nombre_usuario: cliente.usuario,
        contrasena: cliente.clave,
      },
    });
    expect(r.status(), await r.text()).toBe(201);
    tokenCliente = await token(request, cliente.usuario, cliente.clave);
    const h = { Authorization: `Bearer ${tokenCliente}` };
    await request.put(`${API}/monedero/saldo`, { headers: h, data: { saldo: "5000000" } });
    const comprar = async (nombre: string, vuelo: string, docs: string[]) => {
      const res = await request.post(`${API}/reservas`, {
        headers: h,
        data: { vuelo_codigo: vuelo, clase: "ECONOMICA", pasajeros: docs.map((d) => viajero(d)) },
      });
      expect(res.status(), await res.text()).toBe(201);
      const codigo = (await res.json()).codigo;
      expect((await request.post(`${API}/pagos`, { headers: h, data: { reservas: [codigo] } })).status()).toBe(201);
      compras[nombre] = codigo;
    };
    await comprar("checkin", v.checkin, [`A${sufijo}`, `B${sufijo}`]);
    await comprar("rapido", v.promo, [`C${sufijo}`]);
    await comprar("afectada", v.cancelado, [`D${sufijo}`]);
  });

  test("HU-022 · el administrador aplica una promoción y el cliente ve el precio rebajado", async ({ page, browser }) => {
    await entrar(page, admin.usuario, admin.clave);
    await page.goto(`/admin/vuelos/${v.promo}`);
    await page.getByLabel("Valor").fill("20");
    await page.getByLabel("Hasta").fill(enDias(5));
    await page.getByRole("button", { name: "Aplicar promoción" }).click();
    await expect(page.getByTestId("promociones")).toContainText("20 % de descuento en clase económica");

    const visitante = await (await browser.newContext()).newPage();
    await visitante.goto(`/vuelos?origen=PEI&destino=BAQ`);
    await expect(visitante.getByTestId("precio-promocion").first()).toContainText("240.000");
  });

  test("HU-021 y HU-020 · cambio de silla en el mapa y check-in de toda la compra", async ({ page }) => {
    await entrar(page, cliente.usuario, cliente.clave);
    await page.goto(`/cliente/reservas/${compras.checkin}`);
    await page.getByRole("link", { name: "Cambiar silla" }).first().click();
    const libre = page.locator('[data-testid="mapa-sillas"] button:not([disabled])').first();
    const numero = await libre.textContent();
    await libre.click();
    await page.getByRole("button", { name: "Confirmar cambio de silla" }).click();
    await expect(page.getByText(`Tu nueva silla es la ${numero}`)).toBeVisible();

    await page.goto(`/cliente/reservas/${compras.checkin}`);
    await page.getByRole("button", { name: "Hacer check-in de todos" }).click();
    await page.waitForURL(/checkin=1/);
    await expect(page.getByText("Cada viajero recibió su pasabordo")).toBeVisible();
    await expect(page.getByRole("link", { name: "Pasabordo" })).toHaveCount(2);
    await expect(page.getByRole("link", { name: "Cambiar silla" })).toHaveCount(0);
  });

  test("HU-019 · check-in rápido sin sesión, con código y apellido", async ({ page }) => {
    await page.goto("/checkin");
    await page.getByLabel("Código de reserva").fill(compras.rapido);
    await page.getByLabel("Apellido").fill("torres");
    await page.getByRole("button", { name: "Buscar" }).click();
    await expect(page.getByTestId("tiquete-checkin")).toHaveCount(1);
    await page.getByRole("button", { name: "Confirmar check-in" }).click();
    await expect(page.getByText("Check-in confirmado")).toBeVisible();
    await expect(page.getByRole("button", { name: "Descargar pasabordo" })).toBeVisible();
  });

  test("HU-025 · la administración crea una causal", async ({ page }) => {
    await entrar(page, admin.usuario, admin.clave);
    await page.goto("/admin/causales");
    await page.locator("#nombre").fill(`Cierre de aeropuerto ${sufijo}`);
    await page.getByRole("button", { name: "Crear causal" }).click();
    await expect(page.getByText(`Causal «Cierre de aeropuerto ${sufijo}» creada.`)).toBeVisible();
  });

  test("HU-023 · cancelación ordinaria de un vuelo sin ventas", async ({ page }) => {
    await entrar(page, admin.usuario, admin.clave);
    await page.goto(`/admin/vuelos/${v.sinVentas}`);
    await page.getByLabel("Motivo").fill("Baja demanda");
    await page.getByRole("button", { name: "Cancelar vuelo", exact: true }).click();
    await page.waitForURL(/cancelado=/);
    await expect(page.getByTestId(`fila-${v.sinVentas}`)).toContainText("cancelado");
  });

  test("HU-024, HU-027 y HU-028 · fuerza mayor; el comprador reprograma", async ({ page, browser }) => {
    await entrar(page, admin.usuario, admin.clave);
    await page.goto(`/admin/vuelos/${v.cancelado}`);
    await page.getByLabel("Causal").selectOption({ label: "Mal tiempo" });
    await page.getByRole("button", { name: "Cancelar por fuerza mayor" }).click();
    await page.waitForURL(/fuerza_mayor=1/);
    await expect(page.getByTestId(`fila-${v.cancelado}`)).toContainText("Fuerza mayor: Mal tiempo");

    const c = await (await browser.newContext()).newPage();
    await entrar(c, cliente.usuario, cliente.clave);
    await c.goto(`/cliente/reservas/${compras.afectada}`);
    await expect(c.getByTestId("decision")).toContainText("Causal: Mal tiempo");
    await c.getByRole("link", { name: "Reprogramar en otro vuelo" }).click();
    await expect(c.getByTestId("opcion-reprogramacion")).toHaveCount(1);
    await c.getByRole("button", { name: "Escoger este vuelo" }).click();
    await c.waitForURL(/reprogramada=1/);
    await expect(c.getByText("Compra reprogramada")).toBeVisible();
    await expect(c.getByTestId("tiquete")).toContainText("LET");
  });

  test("HU-029 · suscripción y aviso de un vuelo nuevo", async ({ page, request }) => {
    await entrar(page, cliente.usuario, cliente.clave);
    await page.goto("/cliente/notificaciones");
    await page.getByRole("button", { name: "Suscribirme" }).click();
    await expect(page.getByTestId("suscripcion")).toContainText("Suscrito desde");
    await request.post(`${API}/vuelos`, {
      headers: { Authorization: `Bearer ${tokenAdmin}` },
      data: { origen: "PEI", destino: "SMR", fecha_salida: enDias(20), hora_salida: "07:00", tarifa_primera: "700000", tarifa_economica: "300000" },
    });
    await page.reload();
    await expect(page.getByTestId("campana")).toContainText("1");
    await expect(page.getByTestId("notificaciones")).toContainText("Santa Marta");
  });

  test("HU-030 y HU-031 · mensaje a la administración y respuesta en el hilo", async ({ page, browser }) => {
    await entrar(page, cliente.usuario, cliente.clave);
    await page.goto("/cliente/mensajes");
    await page.getByLabel("Asunto").fill("Mascotas en cabina");
    await page.getByLabel("Mensaje").fill("¿Puedo viajar con mi gato?");
    await page.getByRole("button", { name: "Enviar mensaje" }).click();
    await page.waitForURL(/\/cliente\/mensajes\/.+/);

    const a = await (await browser.newContext()).newPage();
    await entrar(a, admin.usuario, admin.clave);
    await a.goto("/admin/mensajes");
    await a.getByRole("link", { name: /Mascotas en cabina/ }).click();
    await a.getByLabel("Respuesta").fill("Sí, en un guacal de hasta 8 kg.");
    await a.getByRole("button", { name: "Enviar", exact: true }).click();
    await expect(a.getByTestId("hilo")).toContainText("guacal");

    await page.goto("/cliente/mensajes");
    await expect(page.getByText("Respuesta nueva")).toBeVisible();
  });

  test("HU-032 · recomendaciones en el inicio del cliente", async ({ page }) => {
    await entrar(page, cliente.usuario, cliente.clave);
    await expect(page.getByTestId("recomendaciones")).toBeVisible();
  });

  test("HU-033 · el asistente ayuda a buscar y pide registro para comprar", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Abrir asistente" }).click();
    await page.getByLabel("Mensaje para el asistente").fill("vuelos de Pereira a Barranquilla");
    await page.getByRole("button", { name: "Enviar", exact: true }).click();
    await expect(page.getByTestId("chat-respuesta").last()).toContainText("Encontré estos vuelos");
    await page.getByLabel("Mensaje para el asistente").fill(`quiero comprar el ${v.promo}`);
    await page.getByRole("button", { name: "Enviar", exact: true }).click();
    await expect(page.getByTestId("chat-respuesta").last()).toContainText("necesitas una cuenta");
  });

  test("HU-026 · la pantalla de vuelos realizados filtra por ruta", async ({ page }) => {
    await entrar(page, admin.usuario, admin.clave);
    await page.goto("/admin/vuelos/realizados?destino=MVP");
    await expect(page.getByText("No hay vuelos realizados con esos filtros.")).toBeVisible();
  });
});
