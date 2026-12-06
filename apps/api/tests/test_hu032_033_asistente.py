"""HU-032 Recomendaciones de vuelos y HU-033 Chatbot del portal."""

from datetime import UTC, datetime, timedelta

from tests.ayudas_compras import mover_salida, reserva, viajero
from tests.conftest import datos_vuelo

SESION = "sesion-de-prueba-0001"


def _proximo(dia_semana: int, semanas: int = 1) -> str:
    """Fecha del próximo día de la semana (0 = lunes) dentro de `semanas` semanas."""
    hoy = datetime.now(UTC).date() + timedelta(days=7 * semanas)
    return (hoy + timedelta(days=(dia_semana - hoy.weekday()) % 7)).isoformat()


# HU-032


def test_sin_historico_ve_los_mas_comprados(client, cliente_headers, registrar, comprar, programar):
    a = programar(destino="CTG")
    b = programar(destino="SMR")
    otro = registrar(documento="99887766", nombre_usuario="pedro", correo="pedro@example.com")
    comprar(reserva(b["codigo"], viajero("PAX0001"), viajero("PAX0002")), otro)
    comprar(reserva(a["codigo"], viajero("PAX0003")), otro)
    recs = client.get("/recomendaciones", headers=cliente_headers).json()
    assert [r["vuelo"]["codigo"] for r in recs[:2]] == [b["codigo"], a["codigo"]]
    assert recs[0]["motivo"] == "De los vuelos más comprados"


def test_quien_viaja_en_fin_de_semana_recibe_vuelos_de_fin_de_semana(
    client, cliente_headers, comprar, programar
):
    for semana in (1, 2):
        v = programar(destino="BGA", fecha_salida=_proximo(5, semana))  # sábados
        comprar(reserva(v["codigo"], viajero(f"FSEM{semana:03d}")))
    sabado = programar(destino="CUC", fecha_salida=_proximo(5, 3))
    martes = programar(destino="CUC", fecha_salida=_proximo(1, 3))
    recs = client.get("/recomendaciones", headers=cliente_headers).json()
    codigos = [r["vuelo"]["codigo"] for r in recs]
    assert sabado["codigo"] in codigos and martes["codigo"] not in codigos
    assert "fin de semana" in next(r["motivo"] for r in recs if r["vuelo"]["codigo"] == sabado["codigo"])


def test_quien_busca_vuelos_cortos_recibe_vuelos_cortos(client, cliente_headers, programar):
    corto = programar(origen="PEI", destino="MDE")
    largo = programar(origen="BOG", destino="MAD")
    for destino in ("MDE", "BOG", "MDE"):
        client.get(
            "/vuelos/buscar",
            params={"origen": "PEI", "destino": destino, "fecha_desde": _proximo(2)},
            headers=cliente_headers,
        )
    codigos = [r["vuelo"]["codigo"] for r in client.get("/recomendaciones", headers=cliente_headers).json()]
    assert corto["codigo"] in codigos and largo["codigo"] not in codigos[:1]


def test_quien_viaja_al_caribe_recibe_destinos_del_caribe(client, cliente_headers, programar):
    caribe = programar(destino="SMR")
    programar(destino="LET")
    for destino in ("CTG", "BAQ", "ADZ"):
        client.get("/vuelos/buscar", params={"destino": destino}, headers=cliente_headers)
    recs = client.get("/recomendaciones", headers=cliente_headers).json()
    assert recs[0]["vuelo"]["codigo"] == caribe["codigo"] and "Caribe" in recs[0]["motivo"]


def test_solo_vuelos_programados_con_sillas(client, db, cliente_headers, programar):
    pasado = programar()
    mover_salida(db, pasado["codigo"], -1)
    vigente = programar(destino="CTG")
    codigos = [r["vuelo"]["codigo"] for r in client.get("/recomendaciones", headers=cliente_headers).json()]
    assert codigos == [vigente["codigo"]]


def test_recomendaciones_solo_para_clientes(client, admin_headers):
    assert client.get("/recomendaciones", headers=admin_headers).status_code == 403


# HU-033


def _chat(client, texto: str, headers: dict | None = None, sesion: str = SESION) -> dict:
    r = client.post("/chatbot", json={"sesion_id": sesion, "texto": texto}, headers=headers or {})
    assert r.status_code == 200, r.text
    return r.json()["mensajes"][-1]


def test_visitante_busca_y_lo_invita_a_registrarse(client, programar):
    v = programar(origen="PEI", destino="CTG")
    m = _chat(client, "Hola, ¿hay vuelos de Pereira a Cartagena?")
    assert [x["codigo"] for x in m["vuelos"]] == [v["codigo"]]
    assert any(a["url"] == "/registro" for a in m["acciones"])
    m = _chat(client, f"quiero comprar el {v['codigo']}")
    assert "cuenta" in m["texto"] and any(a["url"] == "/registro" for a in m["acciones"])


def test_cliente_va_a_la_reserva_de_un_vuelo_encontrado(client, cliente_headers, programar):
    v = programar(origen="BOG", destino="SMR")
    m = _chat(client, "vuelos a santa marta", cliente_headers)
    assert any(a["url"] == f"/reservar/{v['codigo']}" for a in m["acciones"])
    m = _chat(client, f"reservar {v['codigo'].lower()}", cliente_headers)
    assert m["acciones"] == [{"etiqueta": f"Reservar {v['codigo']}", "url": f"/reservar/{v['codigo']}"}]


def test_entiende_fechas(client, programar):
    manana = (datetime.now(UTC) + timedelta(days=1)).astimezone().date()
    programar(origen="CLO", destino="BOG", fecha_salida=manana.isoformat(), hora_salida="23:00")
    otro = programar(origen="CLO", destino="BOG", fecha_salida=(manana + timedelta(days=5)).isoformat())
    m = _chat(client, "vuelos de Cali a Bogotá mañana")
    assert otro["codigo"] not in [x["codigo"] for x in m["vuelos"]]


def test_cada_usuario_tiene_su_propia_conversacion(client, cliente_headers):
    _chat(client, "hola", sesion="visitante-uno-000")
    _chat(client, "ayuda", sesion="visitante-dos-000")
    uno = client.get("/chatbot", params={"sesion_id": "visitante-uno-000"}).json()
    assert [m["texto"] for m in uno["mensajes"] if m["emisor"] == "USUARIO"] == ["hola"]
    _chat(client, "hola", cliente_headers, sesion="visitante-uno-000")
    del_cliente = client.get(
        "/chatbot", params={"sesion_id": "otra-sesion-000"}, headers=cliente_headers
    ).json()
    assert del_cliente["contexto"] == "CLIENTE" and len(del_cliente["mensajes"]) == 2


def test_cliente_recibe_recomendaciones_y_saludo_por_nombre(client, cliente_headers, programar):
    programar(destino="CTG")
    assert "Ana" in _chat(client, "hola", cliente_headers)["texto"]
    m = _chat(client, "¿qué me recomiendas?", cliente_headers)
    assert m["vuelos"] and m["vuelos"][0]["motivo"]


def test_mensaje_que_no_entiende(client):
    m = _chat(client, "xyzzy")
    assert "No te entendí" in m["texto"]


def test_busqueda_del_cliente_alimenta_el_recomendador(client, db, cliente_headers):
    from sqlalchemy import text

    _chat(client, "vuelos de Pereira a Cartagena", cliente_headers)
    n = db.execute(
        text("SELECT count(*) FROM actividad_usuario WHERE tipo = 'BUSQUEDA' AND destino = 'CTG'")
    ).scalar()
    assert n == 1


def test_vuelo_internacional_por_alias(client, programar):
    v = programar(**{k: v for k, v in datos_vuelo(origen="BOG", destino="NYC").items()})
    m = _chat(client, "vuelos a nueva york")
    assert [x["codigo"] for x in m["vuelos"]] == [v["codigo"]]
