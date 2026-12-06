"""HU-027 Resolución ante un vuelo cancelado y HU-028 Reprogramación de compra."""

from sqlalchemy import text

from tests.ayudas_compras import mover_salida, reserva, viajero
from tests.conftest import manana


def _fuerza_mayor(client, admin_headers, codigo):
    causal = client.get("/causales", headers=admin_headers).json()[0]["id"]
    r = client.post(
        f"/vuelos/{codigo}/cancelar-fuerza-mayor", json={"causal_id": causal}, headers=admin_headers
    )
    assert r.status_code == 200, r.text


def test_compra_afectada_aparece_pendiente_con_causal_y_fecha(
    client, admin_headers, cliente_headers, comprar, vuelo
):
    compra = comprar(reserva(vuelo["codigo"], viajero("AAA1111")))
    _fuerza_mayor(client, admin_headers, vuelo["codigo"])
    lista = client.get("/reservas", headers=cliente_headers).json()
    assert lista[0]["decision_pendiente"] is True and lista[0]["puede_cancelar"] is False
    d = client.get(f"/reservas/{compra['codigo']}", headers=cliente_headers).json()
    a = d["afectacion"]
    assert a["decision"] == "PENDIENTE" and a["causal"] and a["fecha_cancelacion"] and a["limite_decision"]
    # No se cancela por la vía normal mientras decide.
    r = client.post(f"/reservas/{compra['codigo']}/cancelar", headers=cliente_headers)
    assert r.status_code == 409 and r.json()["detail"]["codigo"] == "DECISION_PENDIENTE"


def test_escoger_reembolso_abona_el_100(client, admin_headers, cliente_headers, comprar, vuelo):
    compra = comprar(reserva(vuelo["codigo"], viajero("AAA1111"), viajero("BBB2222")))
    saldo = float(client.get("/monedero", headers=cliente_headers).json()["saldo"])
    _fuerza_mayor(client, admin_headers, vuelo["codigo"])
    r = client.post(f"/reservas/{compra['codigo']}/reembolso", headers=cliente_headers)
    assert r.status_code == 200, r.text
    assert r.json()["estado"] == "CANCELADA" and r.json()["reembolso_motivo"] == "CANCELACION_VUELO"
    m = client.get("/monedero", headers=cliente_headers).json()
    assert float(m["saldo"]) == saldo + 560000
    assert any(
        x["tipo"] == "ABONO_REEMBOLSO" and "vuelo cancelado" in x["descripcion"] for x in m["movimientos"]
    )
    assert client.post(f"/reservas/{compra['codigo']}/reembolso", headers=cliente_headers).status_code == 409


def test_sin_decision_antes_de_la_fecha_se_reembolsa_solo(
    client, db, admin_headers, cliente_headers, comprar, vuelo
):
    compra = comprar(reserva(vuelo["codigo"], viajero("AAA1111")))
    _fuerza_mayor(client, admin_headers, vuelo["codigo"])
    mover_salida(db, vuelo["codigo"], -1)
    d = client.get(f"/reservas/{compra['codigo']}", headers=cliente_headers).json()
    assert (
        d["estado"] == "CANCELADA"
        and d["afectacion"]["decision"] == "REEMBOLSO"
        and float(d["reembolso"]) == 280000
    )


def test_reprogramar_ofrece_vuelos_posteriores_de_la_ruta_con_sillas(
    client, admin_headers, cliente_headers, comprar, programar, vuelo
):
    compra = comprar(reserva(vuelo["codigo"], viajero("AAA1111")))
    posterior = programar(fecha_salida=manana(12))
    programar(fecha_salida=manana(8))  # anterior al cancelado: no se ofrece
    programar(destino="CTG", fecha_salida=manana(12))  # otra ruta: no se ofrece
    _fuerza_mayor(client, admin_headers, vuelo["codigo"])
    opciones = client.get(f"/reservas/{compra['codigo']}/reprogramacion", headers=cliente_headers).json()
    assert [v["codigo"] for v in opciones] == [posterior["codigo"]]


def test_reprogramar_traslada_la_compra_con_nuevo_codigo(
    client, admin_headers, cliente_headers, comprar, programar, buzon, vuelo
):
    compra = comprar(reserva(vuelo["codigo"], viajero("AAA1111"), viajero("BBB2222")))
    posterior = programar(fecha_salida=manana(12), tarifa_economica="400000")
    _fuerza_mayor(client, admin_headers, vuelo["codigo"])
    saldo = client.get("/monedero", headers=cliente_headers).json()["saldo"]
    r = client.post(
        f"/reservas/{compra['codigo']}/reprogramacion",
        json={"vuelo_codigo": posterior["codigo"]},
        headers=cliente_headers,
    )
    assert r.status_code == 201, r.text
    nueva = r.json()
    assert nueva["codigo"] != compra["codigo"] and nueva["estado"] == "PAGADA"
    assert nueva["reprogramada_desde"] == compra["codigo"]
    assert {t["vuelo_codigo"] for t in nueva["tiquetes"]} == {posterior["codigo"]}
    assert {float(t["precio"]) for t in nueva["tiquetes"]} == {280000}  # conserva lo pagado
    assert client.get("/monedero", headers=cliente_headers).json()["saldo"] == saldo
    original = client.get(f"/reservas/{compra['codigo']}", headers=cliente_headers).json()
    assert original["estado"] == "REPROGRAMADA" and original["afectacion"]["reserva_nueva"] == nueva["codigo"]
    destinos = {m.para for m in buzon.enviados if nueva["codigo"] in m.cuerpo}
    assert destinos == {"aaa1111@example.com", "bbb2222@example.com"}
    # Las sillas del vuelo nuevo quedan ocupadas.
    assert client.get(f"/vuelos/{posterior['codigo']}").json()["disponibles"]["economica"] == 123


def test_ida_y_vuelta_conserva_el_tramo_no_cancelado(
    client, admin_headers, cliente_headers, comprar, programar
):
    ida = programar(origen="PEI", destino="CTG", fecha_salida=manana(5))
    vuelta = programar(origen="CTG", destino="PEI", fecha_salida=manana(10))
    otra_ida = programar(origen="PEI", destino="CTG", fecha_salida=manana(7))
    programar(origen="PEI", destino="CTG", fecha_salida=manana(11))  # llega después del regreso
    compra = comprar(reserva(ida["codigo"], viajero("AAA1111"), regreso=vuelta["codigo"]))
    _fuerza_mayor(client, admin_headers, ida["codigo"])
    opciones = client.get(f"/reservas/{compra['codigo']}/reprogramacion", headers=cliente_headers).json()
    assert [v["codigo"] for v in opciones] == [otra_ida["codigo"]]
    nueva = client.post(
        f"/reservas/{compra['codigo']}/reprogramacion",
        json={"vuelo_codigo": otra_ida["codigo"]},
        headers=cliente_headers,
    ).json()
    assert sorted(t["vuelo_codigo"] for t in nueva["tiquetes"]) == sorted(
        [otra_ida["codigo"], vuelta["codigo"]]
    )


def test_vuelo_fuera_de_las_opciones_se_rechaza(
    client, admin_headers, cliente_headers, comprar, programar, vuelo
):
    compra = comprar(reserva(vuelo["codigo"], viajero("AAA1111")))
    otra_ruta = programar(destino="CTG", fecha_salida=manana(12))
    _fuerza_mayor(client, admin_headers, vuelo["codigo"])
    r = client.post(
        f"/reservas/{compra['codigo']}/reprogramacion",
        json={"vuelo_codigo": otra_ruta["codigo"]},
        headers=cliente_headers,
    )
    assert r.status_code == 422


def test_compra_sin_afectacion_no_tiene_decision(client, cliente_headers, comprar, vuelo):
    compra = comprar(reserva(vuelo["codigo"], viajero("AAA1111")))
    assert client.post(f"/reservas/{compra['codigo']}/reembolso", headers=cliente_headers).status_code == 409


def test_checkin_bloqueado_en_vuelo_cancelado(client, db, admin_headers, cliente_headers, comprar, vuelo):
    compra = comprar(reserva(vuelo["codigo"], viajero("AAA1111")))
    _fuerza_mayor(client, admin_headers, vuelo["codigo"])
    r = client.post(
        f"/reservas/{compra['codigo']}/checkin",
        json={"vuelo_codigo": vuelo["codigo"]},
        headers=cliente_headers,
    )
    assert r.status_code == 409
    assert db.execute(text("SELECT count(*) FROM checkin")).scalar() == 0
