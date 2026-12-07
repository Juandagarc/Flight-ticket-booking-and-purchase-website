"""HU-029 Suscripción a noticias, HU-030 Mensajes a la administración y HU-031 Respuesta de mensajes."""

from sqlalchemy import text

from tests.conftest import datos_vuelo

# HU-029


def test_cliente_con_perfil_completo_se_suscribe(client, cliente_headers):
    estado = client.get("/suscripcion", headers=cliente_headers).json()
    assert estado == {"activa": False, "fecha_alta": None, "puede_suscribirse": True, "motivo": None}
    r = client.post("/suscripcion", headers=cliente_headers)
    assert r.status_code == 200 and r.json()["activa"] is True


def test_perfil_incompleto_no_se_suscribe(client, db, cliente_headers):
    db.execute(text("UPDATE perfil SET direccion_facturacion = '' WHERE documento = '1088123456'"))
    db.commit()
    r = client.post("/suscripcion", headers=cliente_headers)
    assert r.status_code == 409 and r.json()["detail"]["codigo"] == "PERFIL_INCOMPLETO"
    assert client.get("/suscripcion", headers=cliente_headers).json()["puede_suscribirse"] is False


def test_al_crear_un_vuelo_el_suscriptor_recibe_correo_y_notificacion(
    client, cliente_headers, admin_headers, buzon
):
    client.post("/suscripcion", headers=cliente_headers)
    r = client.post("/vuelos", json=datos_vuelo(destino="SMR"), headers=admin_headers)
    codigo = r.json()["codigo"]
    assert any(m.para == "ana@example.com" and codigo in m.cuerpo for m in buzon.enviados)
    bandeja = client.get("/notificaciones", headers=cliente_headers).json()
    assert bandeja["sin_leer"] == 1 and bandeja["notificaciones"][0]["vuelo_codigo"] == codigo
    bandeja = client.post("/notificaciones/leidas", headers=cliente_headers).json()
    assert bandeja["sin_leer"] == 0 and bandeja["notificaciones"][0]["leida"] is True


def test_cancelar_la_suscripcion_corta_los_avisos(client, cliente_headers, admin_headers, buzon):
    client.post("/suscripcion", headers=cliente_headers)
    r = client.delete("/suscripcion", headers=cliente_headers)
    assert r.json()["activa"] is False
    client.post("/vuelos", json=datos_vuelo(), headers=admin_headers)
    assert not [m for m in buzon.enviados if m.para == "ana@example.com"]
    assert client.get("/notificaciones", headers=cliente_headers).json()["sin_leer"] == 0


def test_suscripcion_solo_para_clientes(client, admin_headers):
    assert client.post("/suscripcion", headers=admin_headers).status_code == 403
    assert client.get("/notificaciones").status_code == 401


# HU-030


def test_mensaje_queda_registrado_con_asunto_fecha_y_remitente(client, cliente_headers):
    r = client.post(
        "/conversaciones",
        json={"asunto": "Equipaje", "texto": "¿Cuántas maletas puedo llevar?"},
        headers=cliente_headers,
    )
    assert r.status_code == 201, r.text
    c = r.json()
    assert c["asunto"] == "Equipaje" and c["cliente"] == "Ana María López Restrepo" and c["fecha_inicio"]
    assert c["mensajes"][0]["autor"] == "Ana María López Restrepo" and c["sin_responder"] is True


def test_mensaje_vacio_no_se_envia(client, cliente_headers):
    r = client.post("/conversaciones", json={"asunto": "Hola", "texto": "   "}, headers=cliente_headers)
    assert r.status_code == 422
    c = client.post(
        "/conversaciones", json={"asunto": "Hola", "texto": "Prueba"}, headers=cliente_headers
    ).json()
    assert (
        client.post(
            f"/conversaciones/{c['id']}/mensajes", json={"texto": ""}, headers=cliente_headers
        ).status_code
        == 422
    )


def test_cliente_solo_ve_sus_conversaciones(client, cliente_headers, registrar):
    c = client.post(
        "/conversaciones", json={"asunto": "Mi duda", "texto": "Hola"}, headers=cliente_headers
    ).json()
    otro = registrar(documento="99887766", nombre_usuario="pedro", correo="pedro@example.com")
    assert client.get("/conversaciones", headers=otro).json() == []
    assert client.get(f"/conversaciones/{c['id']}", headers=otro).status_code == 404


# HU-031


def test_bandeja_identifica_los_sin_responder_y_la_respuesta_queda_en_el_hilo(
    client, cliente_headers, admin_headers
):
    c = client.post(
        "/conversaciones", json={"asunto": "Factura", "texto": "Necesito la factura"}, headers=cliente_headers
    ).json()
    bandeja = client.get("/conversaciones", headers=admin_headers).json()
    assert bandeja[0]["id"] == c["id"] and bandeja[0]["sin_responder"] is True
    assert [
        x["id"]
        for x in client.get(
            "/conversaciones", params={"solo_sin_responder": True}, headers=admin_headers
        ).json()
    ] == [c["id"]]
    r = client.post(
        f"/conversaciones/{c['id']}/mensajes",
        json={"texto": "Se la enviamos al correo."},
        headers=admin_headers,
    )
    assert r.status_code == 201
    assert client.get("/conversaciones", headers=admin_headers).json()[0]["sin_responder"] is False
    # El cliente la ve la próxima vez que entra a sus mensajes.
    mias = client.get("/conversaciones", headers=cliente_headers).json()
    assert mias[0]["sin_leer"] == 1
    hilo = client.get(f"/conversaciones/{c['id']}", headers=cliente_headers).json()
    assert hilo["mensajes"][-1] == {
        **hilo["mensajes"][-1],
        "de_administracion": True,
        "autor": "Administración",
        "texto": "Se la enviamos al correo.",
    }
    assert client.get("/conversaciones", headers=cliente_headers).json()[0]["sin_leer"] == 0


def test_root_no_atiende_mensajes(client, root_headers):
    assert client.get("/conversaciones", headers=root_headers).status_code == 403
