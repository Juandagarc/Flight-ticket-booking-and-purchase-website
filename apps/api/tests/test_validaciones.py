"""Validación de datos: fechas imposibles, lugares inexistentes y valores fuera de rango."""

from datetime import UTC, datetime, timedelta

import pytest

from tests.ayudas_compras import reserva, viajero
from tests.conftest import datos_cliente, datos_vuelo, manana
from tests.test_hu014_monedero import TARJETA


def _errores(r) -> dict[str, str]:
    assert r.status_code == 422, r.text
    return {c["campo"]: c["mensaje"] for c in r.json()["detail"]["campos"]}


@pytest.mark.parametrize(
    ("campo", "valor"),
    [
        ("fecha_nacimiento", "1715-03-01"),
        ("fecha_nacimiento", "1890-01-01"),
        ("lugar_nacimiento", "Mordor"),
        ("lugar_nacimiento", "Narnia"),
        ("lugar_nacimiento", "123"),
        ("nombres", "R2D2"),
        ("apellidos", "López!!"),
        ("nombres", "A"),
        ("direccion_facturacion", "123"),
        ("imagen_url", "no es un enlace"),
    ],
)
def test_registro_rechaza_datos_imposibles(client, campo, valor):
    errores = _errores(client.post("/auth/registro", json=datos_cliente(**{campo: valor})))
    assert set(errores) == {campo}


def test_registro_exige_mayoria_de_edad(client):
    hace_diez_anios = (datetime.now(UTC).date() - timedelta(days=10 * 365)).isoformat()
    errores = _errores(client.post("/auth/registro", json=datos_cliente(fecha_nacimiento=hace_diez_anios)))
    assert "mayor de edad" in errores["fecha_nacimiento"]


def test_cedula_solo_numeros_y_pasaporte_alfanumerico(client):
    errores = _errores(client.post("/auth/registro", json=datos_cliente(documento="ABC123")))
    assert "cédula" in errores["documento"]
    r = client.post("/auth/registro", json=datos_cliente(documento="AB123456", tipo_documento="PASAPORTE"))
    assert r.status_code == 201, r.text


@pytest.mark.parametrize(
    ("escrito", "guardado"),
    [
        ("pereira", "Pereira, Risaralda"),
        ("Medellin", "Medellín, Antioquia"),
        ("Armenia, Quindio", "Armenia, Quindío"),
        ("bogota", "Bogotá, Bogotá D.C."),
        ("venezuela", "Venezuela"),
    ],
)
def test_lugar_se_guarda_con_su_nombre_oficial(client, registrar, escrito, guardado):
    headers = registrar(lugar_nacimiento=escrito)
    assert client.get("/usuarios/me/perfil", headers=headers).json()["lugar_nacimiento"] == guardado


def test_perfil_no_acepta_lugar_ni_fecha_inventados(client, cliente_headers):
    perfil = client.get("/usuarios/me/perfil", headers=cliente_headers).json()
    editable = {
        k: perfil[k]
        for k in (
            "nombres",
            "apellidos",
            "fecha_nacimiento",
            "lugar_nacimiento",
            "direccion_facturacion",
            "genero",
            "correo",
        )
    }
    r = client.put(
        "/usuarios/me/perfil",
        json={**editable, "lugar_nacimiento": "Mordor", "fecha_nacimiento": "1715-01-01"},
        headers=cliente_headers,
    )
    assert set(_errores(r)) == {"lugar_nacimiento", "fecha_nacimiento"}


def test_viajero_con_fecha_imposible_o_nombre_con_numeros(client, cliente_headers, vuelo):
    for cambio in ({"fecha_nacimiento": "1715-01-01"}, {"nombres": "Ana 2"}, {"nombre_contacto": "123"}):
        r = client.post(
            "/reservas", json=reserva(vuelo["codigo"], viajero(**cambio)), headers=cliente_headers
        )
        assert r.status_code == 422, cambio


def test_vuelo_a_mas_de_un_anio_o_con_tarifa_absurda(client, admin_headers):
    lejos = (datetime.now(UTC) + timedelta(days=400)).date().isoformat()
    r = client.post("/vuelos", json=datos_vuelo(fecha_salida=lejos), headers=admin_headers)
    assert r.status_code == 422 and r.json()["detail"]["codigo"] == "SALIDA_MUY_LEJANA"
    errores = _errores(
        client.post("/vuelos", json=datos_vuelo(tarifa_economica="999999999999"), headers=admin_headers)
    )
    assert "máximo" in errores["tarifa_economica"]


def test_tarjeta_con_vencimiento_lejano_o_titular_con_numeros(client, cliente_headers):
    for cambio in ({"vencimiento": "12/99"}, {"titular": "ANA 123"}):
        r = client.post("/monedero/tarjetas", json={**TARJETA, **cambio}, headers=cliente_headers)
        assert r.status_code == 422, cambio


def test_saldo_con_tope(client, cliente_headers):
    r = client.put("/monedero/saldo", json={"saldo": "999999999999"}, headers=cliente_headers)
    assert r.status_code == 422


# --- Segunda revisión: entradas que antes rompían el servidor o pasaban sin control --------


def test_caracter_nulo_y_numeros_fuera_de_rango_no_rompen_el_servidor(client, admin_headers, vuelo):
    assert client.get("/vuelos/%00%27").status_code == 400
    r = client.post(
        f"/vuelos/{vuelo['codigo']}/cancelar-fuerza-mayor", json={"causal_id": 99999}, headers=admin_headers
    )
    assert r.status_code == 422
    assert client.put("/causales/99999", json={"nombre": "Algo"}, headers=admin_headers).status_code == 422


def test_silla_fuera_de_rango(client, cliente_headers, comprar, vuelo):
    compra = comprar(reserva(vuelo["codigo"], viajero("SILLA001")))
    tiquete = compra["tiquetes"][0]["id"]
    for silla in (0, -1, 99999):
        r = client.post(
            f"/reservas/{compra['codigo']}/tiquetes/{tiquete}/silla",
            json={"silla": silla},
            headers=cliente_headers,
        )
        assert r.status_code == 422, silla


def test_primera_clase_debe_costar_mas_que_economica(client, admin_headers, vuelo):
    errores = _errores(
        client.post(
            "/vuelos",
            json=datos_vuelo(tarifa_primera="200000", tarifa_economica="300000"),
            headers=admin_headers,
        )
    )
    assert "primera" in errores["tarifa_primera"]
    r = client.put(f"/vuelos/{vuelo['codigo']}", json={"tarifa_economica": "900000"}, headers=admin_headers)
    assert r.status_code == 422 and r.json()["detail"]["codigo"] == "TARIFAS_INVALIDAS"


def test_promocion_no_empieza_en_el_pasado_ni_con_decimales(client, admin_headers, vuelo):
    base = {"clase": "ECONOMICA", "tipo_descuento": "PORCENTAJE", "valor": "20", "fecha_fin": manana(3)}
    for cambio in ({"fecha_inicio": "1715-01-01"}, {"fecha_inicio": manana(0), "valor": "0.5"}):
        r = client.post(
            f"/vuelos/{vuelo['codigo']}/promociones", json={**base, **cambio}, headers=admin_headers
        )
        assert r.status_code == 422, cambio


def test_textos_sin_sentido(client, admin_headers, cliente_headers, vuelo):
    r = client.post(f"/vuelos/{vuelo['codigo']}/cancelar", json={"motivo": "x"}, headers=admin_headers)
    assert r.status_code == 422
    for nombre in ("!!!", "123"):
        assert client.post("/causales", json={"nombre": nombre}, headers=admin_headers).status_code == 422
    r = client.post("/conversaciones", json={"asunto": "!!!", "texto": "hola"}, headers=cliente_headers)
    assert r.status_code == 422


@pytest.mark.parametrize(
    ("telefono", "valido"),
    [
        ("0000000", False),
        ("3333333333", False),
        ("12345", False),
        ("3104567890", True),
        ("6063345678", True),
        ("+34 612 345 678", True),
    ],
)
def test_telefonos(client, cliente_headers, vuelo, telefono, valido):
    r = client.post(
        "/reservas",
        json=reserva(vuelo["codigo"], viajero("TEL00001", telefono=telefono)),
        headers=cliente_headers,
    )
    assert (r.status_code == 201) is valido, r.text


def test_la_franquicia_debe_corresponder_al_numero(client, cliente_headers):
    r = client.post(
        "/monedero/tarjetas", json={**TARJETA, "franquicia": "MASTERCARD"}, headers=cliente_headers
    )
    assert "franquicia" in _errores(r)
    master = {**TARJETA, "franquicia": "MASTERCARD", "numero": "5555555555554444"}
    assert client.post("/monedero/tarjetas", json=master, headers=cliente_headers).status_code == 201


def test_usuario_sin_distinguir_mayusculas_y_correo_unico(client, registrar):
    registrar()
    r = client.post(
        "/auth/registro", json=datos_cliente(documento="55667789", nombre_usuario="ANALOPEZ", correo="z@z.co")
    )
    assert r.status_code == 409 and r.json()["detail"]["codigo"] == "USUARIO_EN_USO"
    r = client.post(
        "/auth/registro",
        json=datos_cliente(documento="55667790", nombre_usuario="otra", correo="ANA@example.com"),
    )
    assert r.status_code == 409 and r.json()["detail"]["codigo"] == "CORREO_EN_USO"
    assert (
        client.post(
            "/auth/login", json={"nombre_usuario": "AnaLopez", "contrasena": "clave-segura"}
        ).status_code
        == 200
    )


def test_filtros_con_valores_inexistentes(client, admin_headers):
    assert client.get("/noticias", params={"tipo": "X"}).status_code == 422
    assert client.get("/vuelos/gestion", params={"estado": "X"}, headers=admin_headers).status_code == 422
