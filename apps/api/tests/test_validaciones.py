"""Validación de datos: fechas imposibles, lugares inexistentes y valores fuera de rango."""

from datetime import UTC, datetime, timedelta

import pytest

from tests.ayudas_compras import reserva, viajero
from tests.conftest import datos_cliente, datos_vuelo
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
