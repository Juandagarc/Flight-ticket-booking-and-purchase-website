"""HU-023 Cancelación ordinaria, HU-024 Fuerza mayor, HU-025 Causales y HU-026 Vuelos realizados."""

from sqlalchemy import text

from tests.ayudas_compras import mover_salida, reserva, viajero


def _causal(client, admin_headers, nombre="Huelga") -> int:
    return next(
        c["id"] for c in client.get("/causales", headers=admin_headers).json() if c["nombre"] == nombre
    )


# HU-023


def test_cancelacion_ordinaria_sin_ventas(client, admin_headers, vuelo):
    r = client.post(
        f"/vuelos/{vuelo['codigo']}/cancelar", json={"motivo": "Baja demanda"}, headers=admin_headers
    )
    assert r.status_code == 200, r.text
    assert r.json()["estado"] == "CANCELADO"
    assert (
        r.json()["cancelacion"]["tipo"] == "ORDINARIA"
        and r.json()["cancelacion"]["observacion"] == "Baja demanda"
    )
    assert vuelo["codigo"] not in [v["codigo"] for v in client.get("/vuelos/buscar").json()["vuelos"]]
    assert vuelo["codigo"] not in [n["vuelo_codigo"] for n in client.get("/noticias").json()]


def test_vuelo_sin_ventas_queda_registrado_como_tal(client, admin_headers, vuelo):
    r = client.post(
        f"/vuelos/{vuelo['codigo']}/cancelar",
        json={"motivo": "No vendió", "sin_ventas": True},
        headers=admin_headers,
    )
    assert r.json()["cancelacion"]["tipo"] == "SIN_VENTAS"


def test_con_tiquetes_vendidos_no_procede_la_ordinaria(client, admin_headers, comprar, vuelo):
    comprar(reserva(vuelo["codigo"], viajero("AAA1111")))
    r = client.post(
        f"/vuelos/{vuelo['codigo']}/cancelar",
        json={"motivo": "Mantenimiento de la aeronave"},
        headers=admin_headers,
    )
    assert r.status_code == 409 and r.json()["detail"]["codigo"] == "VUELO_CON_VENTAS"


def test_reservas_sin_pagar_se_cancelan_con_el_vuelo(
    client, admin_headers, cliente_headers, reservar, buzon, vuelo
):
    r = reservar(reserva(vuelo["codigo"], viajero("AAA1111")))
    client.post(f"/vuelos/{vuelo['codigo']}/cancelar", json={"motivo": "Clima"}, headers=admin_headers)
    assert client.get(f"/reservas/{r['codigo']}", headers=cliente_headers).json()["estado"] == "CANCELADA"
    assert any(r["codigo"] in m.asunto for m in buzon.enviados)


def test_vuelo_salido_no_se_cancela(client, db, admin_headers, vuelo):
    mover_salida(db, vuelo["codigo"], -1)
    r = client.post(
        f"/vuelos/{vuelo['codigo']}/cancelar",
        json={"motivo": "Mantenimiento de la aeronave"},
        headers=admin_headers,
    )
    assert r.status_code == 409


# HU-024


def test_fuerza_mayor_deja_compras_pendientes_y_avisa(
    client, admin_headers, cliente_headers, comprar, buzon, vuelo
):
    compra = comprar(reserva(vuelo["codigo"], viajero("AAA1111")))
    r = client.post(
        f"/vuelos/{vuelo['codigo']}/cancelar-fuerza-mayor",
        json={"causal_id": _causal(client, admin_headers), "observacion": "Paro de controladores"},
        headers=admin_headers,
    )
    assert r.status_code == 200, r.text
    c = r.json()["cancelacion"]
    assert (
        c["tipo"] == "FUERZA_MAYOR"
        and c["causal"] == "Huelga"
        and c["afectadas"] == 1
        and c["pendientes"] == 1
    )
    d = client.get(f"/reservas/{compra['codigo']}", headers=cliente_headers).json()
    assert d["decision_pendiente"] is True and d["afectacion"]["causal"] == "Huelga"
    assert any("cancelado" in m.asunto and "ana" in m.cuerpo.lower() for m in buzon.enviados)
    # No admite nuevas ventas.
    r = client.post("/reservas", json=reserva(vuelo["codigo"], viajero("ZZZ9999")), headers=cliente_headers)
    assert r.status_code == 409


def test_solo_se_ofrecen_causales_activas(client, admin_headers, vuelo):
    causal = _causal(client, admin_headers, "Mal tiempo")
    client.put(f"/causales/{causal}", json={"activa": False}, headers=admin_headers)
    activas = [
        c["nombre"] for c in client.get("/causales", params={"activas": True}, headers=admin_headers).json()
    ]
    assert "Mal tiempo" not in activas
    r = client.post(
        f"/vuelos/{vuelo['codigo']}/cancelar-fuerza-mayor", json={"causal_id": causal}, headers=admin_headers
    )
    assert r.status_code == 422 and r.json()["detail"]["codigo"] == "CAUSAL_INVALIDA"


def test_cancelar_es_solo_del_administrador(client, cliente_headers, vuelo):
    r = client.post(
        f"/vuelos/{vuelo['codigo']}/cancelar",
        json={"motivo": "Mantenimiento de la aeronave"},
        headers=cliente_headers,
    )
    assert r.status_code == 403


# HU-025


def test_causales_vienen_cargadas(client, admin_headers):
    nombres = {c["nombre"] for c in client.get("/causales", headers=admin_headers).json()}
    assert nombres == {"Terremoto", "Huelga", "Pista inhabilitada", "Avería de la aeronave", "Mal tiempo"}


def test_causal_nueva_aparece_al_cancelar(client, admin_headers, vuelo):
    r = client.post("/causales", json={"nombre": "Cierre del espacio aéreo"}, headers=admin_headers)
    assert r.status_code == 201
    r2 = client.post(
        f"/vuelos/{vuelo['codigo']}/cancelar-fuerza-mayor",
        json={"causal_id": r.json()["id"]},
        headers=admin_headers,
    )
    assert r2.json()["cancelacion"]["causal"] == "Cierre del espacio aéreo"


def test_desactivada_se_conserva_en_las_cancelaciones(client, admin_headers, vuelo):
    causal = _causal(client, admin_headers, "Terremoto")
    client.post(
        f"/vuelos/{vuelo['codigo']}/cancelar-fuerza-mayor", json={"causal_id": causal}, headers=admin_headers
    )
    r = client.put(f"/causales/{causal}", json={"activa": False}, headers=admin_headers)
    assert r.json()["activa"] is False and r.json()["usos"] == 1
    cancelados = client.get("/vuelos/gestion", params={"estado": "CANCELADO"}, headers=admin_headers).json()
    assert cancelados[0]["cancelacion"]["causal"] == "Terremoto"


def test_no_hay_dos_causales_con_el_mismo_nombre(client, admin_headers):
    r = client.post("/causales", json={"nombre": "huelga"}, headers=admin_headers)
    assert r.status_code == 409 and r.json()["detail"]["codigo"] == "CAUSAL_REPETIDA"
    otra = client.post("/causales", json={"nombre": "Inundación"}, headers=admin_headers).json()
    r = client.put(f"/causales/{otra['id']}", json={"nombre": "Mal Tiempo"}, headers=admin_headers)
    assert r.status_code == 409


# HU-026


def test_al_pasar_la_hora_el_vuelo_queda_realizado(client, db, admin_headers, vuelo):
    mover_salida(db, vuelo["codigo"], -0.5)
    realizados = client.get("/vuelos/realizados", headers=admin_headers).json()
    assert [v["codigo"] for v in realizados] == [vuelo["codigo"]]
    assert realizados[0]["estado"] == "REALIZADO" and realizados[0]["editable"] is False


def test_filtra_por_fechas_y_ruta(client, db, admin_headers, programar):
    a = programar(origen="PEI", destino="BOG")
    b = programar(origen="PEI", destino="CTG")
    for codigo, horas in ((a["codigo"], -30), (b["codigo"], -80)):
        mover_salida(db, codigo, horas)
    hoy = client.get("/vuelos/realizados", params={"destino": "BOG"}, headers=admin_headers).json()
    assert [v["codigo"] for v in hoy] == [a["codigo"]]
    hace_tres = db.execute(text("SELECT (now() - interval '80 hours')::date")).scalar().isoformat()
    r = client.get(
        "/vuelos/realizados", params={"desde": hace_tres, "hasta": hace_tres}, headers=admin_headers
    ).json()
    assert b["codigo"] in [v["codigo"] for v in r]


def test_realizado_no_admite_edicion_cancelacion_ni_ventas(client, db, admin_headers, cliente_headers, vuelo):
    mover_salida(db, vuelo["codigo"], -1)
    client.get("/vuelos/realizados", headers=admin_headers)
    assert (
        client.put(
            f"/vuelos/{vuelo['codigo']}", json={"hora_salida": "10:00"}, headers=admin_headers
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/vuelos/{vuelo['codigo']}/cancelar",
            json={"motivo": "Mantenimiento de la aeronave"},
            headers=admin_headers,
        ).status_code
        == 409
    )
    r = client.post("/reservas", json=reserva(vuelo["codigo"], viajero("AAA1111")), headers=cliente_headers)
    assert r.status_code == 409


def test_tarea_periodica_marca_realizados(db, vuelo):
    from app.services.tareas import poner_al_dia

    mover_salida(db, vuelo["codigo"], -1)
    assert poner_al_dia(db) is True
    assert (
        db.execute(text("SELECT estado FROM vuelo WHERE codigo = :c"), {"c": vuelo["codigo"]}).scalar()
        == "REALIZADO"
    )
