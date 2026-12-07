"""HU-022 Promociones (CU-09)."""

from datetime import datetime, timedelta

from sqlalchemy import text

from app.services.promociones import COLOMBIA
from tests.ayudas_compras import reserva, viajero
from tests.conftest import manana


def _promo(**cambios) -> dict:
    datos = {
        "clase": "ECONOMICA",
        "tipo_descuento": "PORCENTAJE",
        "valor": "25",
        "fecha_inicio": datetime.now(COLOMBIA).date().isoformat(),
        "fecha_fin": manana(5),
    }
    datos.update(cambios)
    return datos


def test_precio_con_promocion_solo_para_ventas_nuevas(client, admin_headers, comprar, reservar, vuelo):
    antes = comprar(reserva(vuelo["codigo"], viajero("AAA1111")))
    r = client.post(f"/vuelos/{vuelo['codigo']}/promociones", json=_promo(), headers=admin_headers)
    assert r.status_code == 201, r.text
    assert float(r.json()["precio_promocion"]) == 210000 and r.json()["vigente"] is True
    v = client.get(f"/vuelos/{vuelo['codigo']}").json()
    assert float(v["precios"]["economica"]) == 210000 and float(v["precios"]["primera"]) == 650000
    nueva = reservar(reserva(vuelo["codigo"], viajero("BBB2222")))
    assert float(nueva["total"]) == 210000
    # Quien ya compró conserva su precio.
    assert float(antes["tiquetes"][0]["precio"]) == 280000


def test_valor_fijo(client, admin_headers, vuelo):
    r = client.post(
        f"/vuelos/{vuelo['codigo']}/promociones",
        json=_promo(clase="PRIMERA", tipo_descuento="VALOR_FIJO", valor="150000"),
        headers=admin_headers,
    )
    assert float(r.json()["precio_promocion"]) == 500000


def test_se_publica_en_noticias_con_su_precio(client, admin_headers, vuelo):
    client.post(f"/vuelos/{vuelo['codigo']}/promociones", json=_promo(), headers=admin_headers)
    noticias = client.get("/noticias", params={"tipo": "PROMOCION"}).json()
    [n] = [x for x in noticias if x["vuelo_codigo"] == vuelo["codigo"]]
    assert float(n["precio_unitario"]) == 210000
    assert "25 %" in n["titulo"]


def test_fuera_de_vigencia_se_cobra_el_precio_normal(client, db, admin_headers, reservar, vuelo):
    r = client.post(
        f"/vuelos/{vuelo['codigo']}/promociones",
        json=_promo(fecha_inicio=manana(3), fecha_fin=manana(5)),
        headers=admin_headers,
    )
    assert r.json()["vigente"] is False
    assert float(reservar(reserva(vuelo["codigo"], viajero("AAA1111")))["total"]) == 280000
    # Cuando termina, su noticia deja de mostrarse.
    db.execute(
        text(
            "UPDATE promocion SET fecha_inicio = now() - interval '3 days', fecha_fin = now() - interval '1 hour'"
        )
    )
    db.commit()
    client.get("/vuelos/buscar")  # cualquier consulta pone al día las promociones terminadas
    assert client.get("/noticias", params={"tipo": "PROMOCION"}).json() == []


def test_desactivar_retira_la_promocion(client, admin_headers, reservar, vuelo):
    p = client.post(f"/vuelos/{vuelo['codigo']}/promociones", json=_promo(), headers=admin_headers).json()
    r = client.post(f"/promociones/{p['id']}/desactivar", headers=admin_headers)
    assert r.json()["activa"] is False
    assert float(reservar(reserva(vuelo["codigo"], viajero("AAA1111")))["total"]) == 280000
    assert client.get("/noticias", params={"tipo": "PROMOCION"}).json() == []


def test_validaciones(client, admin_headers, vuelo):
    url = f"/vuelos/{vuelo['codigo']}/promociones"
    casos = [
        (_promo(valor="100"), "DESCUENTO_INVALIDO"),
        (_promo(tipo_descuento="VALOR_FIJO", valor="280000"), "DESCUENTO_INVALIDO"),
        (_promo(fecha_inicio=manana(4), fecha_fin=manana(2)), "FECHAS_INVALIDAS"),
        (_promo(fecha_inicio=manana(20), fecha_fin=manana(25)), "FECHAS_INVALIDAS"),  # después de la salida
    ]
    for cuerpo, codigo in casos:
        r = client.post(url, json=cuerpo, headers=admin_headers)
        assert r.status_code == 422 and r.json()["detail"]["codigo"] == codigo, cuerpo
    client.post(url, json=_promo(), headers=admin_headers)
    r = client.post(url, json=_promo(fecha_inicio=manana(2), fecha_fin=manana(3)), headers=admin_headers)
    assert r.status_code == 409 and r.json()["detail"]["codigo"] == "PROMOCION_CRUZADA"
    assert client.post(url, json=_promo(clase="PRIMERA"), headers=admin_headers).status_code == 201


def test_solo_administrador_y_vuelo_programado(client, db, cliente_headers, admin_headers, vuelo):
    url = f"/vuelos/{vuelo['codigo']}/promociones"
    assert client.post(url, json=_promo(), headers=cliente_headers).status_code == 403
    db.execute(text("UPDATE vuelo SET estado = 'CANCELADO' WHERE codigo = :c"), {"c": vuelo["codigo"]})
    db.commit()
    assert client.post(url, json=_promo(), headers=admin_headers).status_code == 409


def test_la_promocion_termina_con_la_salida_del_vuelo(client, admin_headers, programar):
    v = programar(fecha_salida=manana(2))
    p = client.post(
        f"/vuelos/{v['codigo']}/promociones", json=_promo(fecha_fin=manana(9)), headers=admin_headers
    ).json()
    assert datetime.fromisoformat(p["fecha_fin"]) <= datetime.fromisoformat(v["salida_utc"]) + timedelta(
        seconds=1
    )
