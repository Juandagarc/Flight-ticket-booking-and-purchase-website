"""HU-019 Check-in rápido, HU-020 Check-in de la compra y HU-021 Cambio de silla."""

from sqlalchemy import text

from tests.ayudas_compras import mover_salida, reserva, viajero


def _acceso(compra: dict, apellido: str = "López", **extra) -> dict:
    return {"codigo": compra["codigo"], "apellido": apellido, **extra}


# HU-019


def test_con_codigo_y_apellido_muestra_vuelo_y_silla(client, comprar, vuelo):
    compra = comprar(reserva(vuelo["codigo"], viajero("AAA1111")))
    r = client.post("/checkin/buscar", json=_acceso(compra, "lopez"))  # sin tildes ni mayúsculas
    assert r.status_code == 200, r.text
    [t] = r.json()
    assert t["vuelo_codigo"] == vuelo["codigo"]
    assert t["silla"] == compra["tiquetes"][0]["silla"]
    assert t["puede_checkin"] is True and t["puede_cambiar_silla"] is True


def test_con_documento_y_apellido(client, comprar, vuelo):
    comprar(reserva(vuelo["codigo"], viajero("AAA1111")))
    r = client.post("/checkin/buscar", json={"documento": "AAA1111", "apellido": "López Restrepo"})
    assert r.status_code == 200 and len(r.json()) == 1


def test_apellido_equivocado_o_reserva_sin_pagar_no_muestran_nada(
    client, comprar, reservar, vuelo, programar
):
    compra = comprar(reserva(vuelo["codigo"], viajero("AAA1111")))
    assert client.post("/checkin/buscar", json=_acceso(compra, "Pérez")).status_code == 404
    sin_pagar = reservar(reserva(programar()["codigo"], viajero("BBB2222")))
    assert client.post("/checkin/buscar", json=_acceso(sin_pagar)).status_code == 404


def test_confirmar_envia_el_pasabordo_en_pdf(client, comprar, buzon, vuelo):
    compra = comprar(reserva(vuelo["codigo"], viajero("AAA1111"), viajero("BBB2222", apellidos="Gómez")))
    t = next(x for x in compra["tiquetes"] if x["pasajero_documento"] == "AAA1111")
    r = client.post("/checkin/confirmar", json=_acceso(compra, tiquete_id=t["id"]))
    assert r.status_code == 200, r.text
    assert r.json()["checkin"] == "REALIZADO"
    correo = next(m for m in buzon.enviados if m.para == "aaa1111@example.com" and m.adjuntos)
    nombre, pdf = correo.adjuntos[0]
    assert nombre.endswith(".pdf") and pdf.startswith(b"%PDF")
    # El otro viajero de la compra hace el suyo por separado.
    otro = next(x for x in compra["tiquetes"] if x["pasajero_documento"] == "BBB2222")
    assert client.post("/checkin/confirmar", json=_acceso(compra, tiquete_id=otro["id"])).status_code == 404
    assert (
        client.post("/checkin/confirmar", json=_acceso(compra, "Gómez", tiquete_id=otro["id"])).status_code
        == 200
    )


def test_no_se_repite_ni_se_hace_con_el_vuelo_ya_salido(client, db, comprar, vuelo, programar):
    compra = comprar(reserva(vuelo["codigo"], viajero("AAA1111")))
    t = compra["tiquetes"][0]
    client.post("/checkin/confirmar", json=_acceso(compra, tiquete_id=t["id"]))
    r = client.post("/checkin/confirmar", json=_acceso(compra, tiquete_id=t["id"]))
    assert r.status_code == 409 and r.json()["detail"]["codigo"] == "CHECKIN_REALIZADO"
    otro = programar()
    compra2 = comprar(reserva(otro["codigo"], viajero("CCC3333")))
    db.execute(
        text("UPDATE vuelo SET fecha_hora_salida = now() - interval '1 hour' WHERE codigo = :c"),
        {"c": otro["codigo"]},
    )
    db.commit()
    r = client.post("/checkin/confirmar", json=_acceso(compra2, tiquete_id=compra2["tiquetes"][0]["id"]))
    assert r.status_code == 409


def test_pasabordo_descargable_despues_del_checkin(client, comprar, vuelo):
    compra = comprar(reserva(vuelo["codigo"], viajero("AAA1111")))
    cuerpo = _acceso(compra, tiquete_id=compra["tiquetes"][0]["id"])
    assert client.post("/checkin/pasabordo", json=cuerpo).status_code == 404
    client.post("/checkin/confirmar", json=cuerpo)
    r = client.post("/checkin/pasabordo", json=cuerpo)
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"


# HU-020


def test_quien_compro_hace_el_checkin_de_todos_en_una_accion(client, cliente_headers, comprar, buzon, vuelo):
    compra = comprar(reserva(vuelo["codigo"], viajero("AAA1111"), viajero("BBB2222"), viajero("CCC3333")))
    r = client.post(
        f"/reservas/{compra['codigo']}/checkin",
        json={"vuelo_codigo": vuelo["codigo"]},
        headers=cliente_headers,
    )
    assert r.status_code == 200, r.text
    assert {t["checkin"] for t in r.json()["tiquetes"]} == {"REALIZADO"}
    con_pdf = {m.para for m in buzon.enviados if m.adjuntos}
    assert con_pdf == {"aaa1111@example.com", "bbb2222@example.com", "ccc3333@example.com"}
    assert all(not t["puede_cambiar_silla"] for t in r.json()["tiquetes"])
    otra = client.post(
        f"/reservas/{compra['codigo']}/checkin",
        json={"vuelo_codigo": vuelo["codigo"]},
        headers=cliente_headers,
    )
    assert otra.status_code == 409


def test_ida_y_vuelta_se_hace_por_tramo(client, cliente_headers, comprar, programar):
    from tests.conftest import manana

    ida = programar(origen="PEI", destino="CTG", fecha_salida=manana(5))
    vuelta = programar(origen="CTG", destino="PEI", fecha_salida=manana(8))
    compra = comprar(reserva(ida["codigo"], viajero("AAA1111"), regreso=vuelta["codigo"]))
    r = client.post(
        f"/reservas/{compra['codigo']}/checkin", json={"vuelo_codigo": ida["codigo"]}, headers=cliente_headers
    )
    estados = {t["vuelo_codigo"]: t["checkin"] for t in r.json()["tiquetes"]}
    assert estados == {ida["codigo"]: "REALIZADO", vuelta["codigo"]: "PENDIENTE"}


def test_viajero_registrado_se_autocompleta_con_su_perfil(client, db, cliente_headers, comprar, vuelo):
    # El documento 1088123456 es el del cliente «analopez»; el formulario trae otro nombre.
    compra = comprar(
        reserva(vuelo["codigo"], viajero("1088123456", nombres="Anita", correo="otro@example.com"))
    )
    assert compra["tiquetes"][0]["pasajero_registrado"] is True
    r = client.post(
        f"/reservas/{compra['codigo']}/checkin",
        json={"vuelo_codigo": vuelo["codigo"]},
        headers=cliente_headers,
    )
    assert r.json()["tiquetes"][0]["pasajero_nombre"].startswith("Ana María")


def test_solo_el_comprador(client, comprar, registrar, vuelo):
    compra = comprar(reserva(vuelo["codigo"], viajero("AAA1111")))
    otro = registrar(documento="99887766", nombre_usuario="pedro", correo="pedro@example.com")
    r = client.post(
        f"/reservas/{compra['codigo']}/checkin", json={"vuelo_codigo": vuelo["codigo"]}, headers=otro
    )
    assert r.status_code == 404


# HU-021


def test_mapa_marca_ocupadas_las_reservadas_o_compradas(client, cliente_headers, comprar, reservar, vuelo):
    compra = comprar(reserva(vuelo["codigo"], viajero("AAA1111"), clase="PRIMERA"))
    otra = reservar(reserva(vuelo["codigo"], viajero("BBB2222"), clase="PRIMERA"))  # sin pagar, también ocupa
    t = compra["tiquetes"][0]
    r = client.get(f"/reservas/{compra['codigo']}/tiquetes/{t['id']}/sillas", headers=cliente_headers)
    assert r.status_code == 200
    mapa = r.json()
    assert len(mapa["sillas"]) == 150 and mapa["columnas"] == "ABC-DEF"
    por_numero = {s["numero"]: s for s in mapa["sillas"]}
    assert por_numero[otra["tiquetes"][0]["silla"]]["ocupada"] is True
    assert por_numero[t["silla"]]["propia"] is True and por_numero[t["silla"]]["ocupada"] is False
    assert {s["posicion"] for s in mapa["sillas"]} == {"VENTANA", "CENTRO", "PASILLO"}


def _libre(mapa: dict, clase: str) -> int:
    return next(
        s["numero"] for s in mapa["sillas"] if s["clase"] == clase and not s["ocupada"] and not s["propia"]
    )


def test_cambio_libera_la_anterior_y_ocupa_la_nueva(client, db, cliente_headers, comprar, vuelo):
    compra = comprar(reserva(vuelo["codigo"], viajero("AAA1111")))
    t = compra["tiquetes"][0]
    url = f"/reservas/{compra['codigo']}/tiquetes/{t['id']}"
    nueva = _libre(client.get(url + "/sillas", headers=cliente_headers).json(), "ECONOMICA")
    r = client.post(url + "/silla", json={"silla": nueva}, headers=cliente_headers)
    assert r.status_code == 200, r.text
    assert r.json()["silla"] == nueva and r.json()["cambio_silla_usado"] is True
    mapa = {s["numero"]: s for s in client.get(url + "/sillas", headers=cliente_headers).json()["sillas"]}
    assert mapa[t["silla"]]["ocupada"] is False and mapa[nueva]["propia"] is True
    assert db.execute(text("SELECT count(*) FROM cambio_silla")).scalar() == 1


def test_solo_un_cambio_por_tiquete_aun_antes_del_checkin(client, cliente_headers, comprar, vuelo):
    compra = comprar(reserva(vuelo["codigo"], viajero("AAA1111")))
    t = compra["tiquetes"][0]
    url = f"/reservas/{compra['codigo']}/tiquetes/{t['id']}"
    mapa = client.get(url + "/sillas", headers=cliente_headers).json()
    client.post(url + "/silla", json={"silla": _libre(mapa, "ECONOMICA")}, headers=cliente_headers)
    mapa = client.get(url + "/sillas", headers=cliente_headers).json()
    assert mapa["motivo_no_disponible"]
    r = client.post(url + "/silla", json={"silla": _libre(mapa, "ECONOMICA")}, headers=cliente_headers)
    assert r.status_code == 409 and r.json()["detail"]["codigo"] == "CAMBIO_NO_PERMITIDO"


def test_no_se_cambia_a_ocupada_ni_a_otra_clase_ni_despues_del_checkin(
    client, cliente_headers, comprar, vuelo
):
    compra = comprar(reserva(vuelo["codigo"], viajero("AAA1111"), viajero("BBB2222")))
    a, b = compra["tiquetes"]
    url = f"/reservas/{compra['codigo']}/tiquetes/{a['id']}"
    r = client.post(url + "/silla", json={"silla": b["silla"]}, headers=cliente_headers)
    assert r.status_code == 409 and r.json()["detail"]["codigo"] == "SILLA_OCUPADA"
    r = client.post(url + "/silla", json={"silla": 3}, headers=cliente_headers)
    assert r.status_code == 422 and r.json()["detail"]["codigo"] == "SILLA_OTRA_CLASE"
    client.post(
        f"/reservas/{compra['codigo']}/checkin",
        json={"vuelo_codigo": vuelo["codigo"]},
        headers=cliente_headers,
    )
    mapa = client.get(url + "/sillas", headers=cliente_headers).json()
    r = client.post(url + "/silla", json={"silla": _libre(mapa, "ECONOMICA")}, headers=cliente_headers)
    assert r.status_code == 409


def test_el_viajero_cambia_su_silla_desde_el_checkin_rapido(client, comprar, vuelo):
    compra = comprar(reserva(vuelo["codigo"], viajero("AAA1111")))
    cuerpo = _acceso(compra, tiquete_id=compra["tiquetes"][0]["id"])
    mapa = client.post("/checkin/sillas", json=cuerpo).json()
    nueva = _libre(mapa, "ECONOMICA")
    r = client.post("/checkin/silla", json={**cuerpo, "silla": nueva})
    assert r.status_code == 200 and r.json()["silla"] == nueva


def test_reserva_sin_pagar_no_cambia_silla(client, cliente_headers, reservar, vuelo):
    r = reservar(reserva(vuelo["codigo"], viajero("AAA1111")))
    t = r["tiquetes"][0]
    resp = client.post(
        f"/reservas/{r['codigo']}/tiquetes/{t['id']}/silla", json={"silla": 140}, headers=cliente_headers
    )
    assert resp.status_code == 409


def test_checkin_rapido_por_documento_solo_ve_vuelos_futuros(client, db, comprar, vuelo):
    comprar(reserva(vuelo["codigo"], viajero("AAA1111")))
    mover_salida(db, vuelo["codigo"], -2)
    assert (
        client.post("/checkin/buscar", json={"documento": "AAA1111", "apellido": "López"}).status_code == 404
    )
