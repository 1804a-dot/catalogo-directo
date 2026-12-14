"""Catalogo Directo: pedido -> cobro CoDi (pey falso) -> pago a la empresa -> comision acreditada una sola vez."""

import os
from unittest import mock

from helpers import TEL, Base, catalogo, cobros, pey


class TestPedidoYCobro(Base):
    def test_pedido_manda_push_a_la_clienta(self):
        r = self.pedir(items=[{"clave": "perfume-lirio", "cantidad": 2}, {"clave": "labial-mate", "cantidad": 1}],
                       telefono="+52 1 55 0000 0001")
        p = r["pedido"]
        self.assertEqual(p["total"], 459 * 2 + 129)
        self.assertEqual(p["comisionPct"], 25)
        self.assertEqual(p["comision"], round(1047 * 0.25, 2))
        self.assertEqual(p["estado"], "por_cobrar")
        self.assertIn(f"/p/{p['id']}?k={p['llave']}", r["enlace"])
        (m, ruta, cuerpo), = self.pey.rutas("/codi/pn")
        self.assertEqual(cuerpo["phoneNumber"], TEL)
        self.assertEqual(cuerpo["amount"], 1047.0)
        self.assertEqual(cuerpo["metadata"]["pedido"], p["id"])
        self.assertEqual(cuerpo["metadata"]["vendedora"], "V1027")
        self.assertTrue(cuerpo["concept"].isascii() and len(cuerpo["concept"]) <= 40)

    def test_pago_acredita_comision_una_vez(self):
        r = self.pedir()
        self.reloj.avanzar(7)
        ev = self.evento(self.cobros_de(r)[0])
        self.webhook(ev, wid="msg_a")
        self.webhook(ev, wid="msg_a")
        self.webhook(ev)
        x = self.ver(r)
        self.assertEqual(x["estado"], "pagado")
        self.assertEqual(x["tiempoPago"], 7)
        self.assertEqual(x["rastreo"], "RK123456789")
        s = catalogo.saldo("V1027")
        self.assertEqual(s["ganada"], round(459 * 0.25, 2))
        self.assertEqual(s["porPagar"], round(459 * 0.25, 2))
        self.assertEqual(len([e for e in catalogo.eventos() if e["tipo"] == "pago"]), 1)

    def test_comision_congelada_al_crear(self):
        r = self.pedir()
        v = catalogo.vendedora("V1027")
        self.db.put({**v, "comision": 50})
        self.pagar(r)
        self.assertEqual(catalogo.saldo("V1027")["ganada"], round(459 * 0.25, 2))

    def test_consulta_de_respaldo(self):
        r = self.pedir()
        c = self.cobros_de(r)[0]
        self.pey.tx[c["transactionId"]] = {"id": c["transactionId"], "status": "PAID", "metadata": {"trackingKey": "RKC"}}
        self.reloj.avanzar(4)
        x = self.ver(r)
        self.assertEqual(x["estado"], "pagado")
        self.assertEqual(x["rastreo"], "RKC")

    def test_clienta_paga_con_qr_desde_el_enlace(self):
        r = self.pedir(metodo="enlace", telefono=None)
        self.assertEqual(self.pey.rutas("/codi/pn"), [])
        p = r["pedido"]
        st, x = self.http("POST", f"/api/p/{p['id']}/cobro?k={p['llave']}", {"metodo": "qr"})
        self.assertEqual(st, 201, x)
        (qr,) = x["cobrosActivos"]
        self.assertTrue(qr["qrImagen"].startswith("data:image/png;base64,"))
        st, x2 = self.http("POST", f"/api/p/{p['id']}/cobro?k={p['llave']}", {"metodo": "qr"})
        self.assertEqual(len(self.pey.rutas("/codi/qr")), 1)  # reutiliza el QR vigente
        self.pagar(r, txid="01QRPAGO1")
        self.assertEqual(self.ver(r)["estado"], "pagado")
        self.assertEqual(self.ver(r)["cobrosActivos"], [])

    def test_clienta_pide_push_a_otro_numero(self):
        r = self.pedir(metodo="enlace", telefono=None)
        p = r["pedido"]
        st, x = self.http("POST", f"/api/p/{p['id']}/cobro?k={p['llave']}", {"metodo": "push", "telefono": "55 0000 0007"})
        self.assertEqual(st, 201, x)
        self.assertEqual(self.pey.rutas("/codi/pn")[0][2]["phoneNumber"], "5500000007")

    def test_enlace_exige_llave(self):
        r = self.pedir()
        p = r["pedido"]
        for k in ("", "otra", "x" * 300):
            st, _ = self.http("GET", f"/api/p/{p['id']}?k={k}")
            self.assertEqual(st, 404)
        st, _ = self.http("POST", f"/api/p/{p['id']}/cobro?k=otra", {"metodo": "qr"})
        self.assertEqual(st, 404)
        st, x = self.http("GET", f"/api/p/{p['id']}?k={p['llave']}")
        self.assertNotIn("comision", x)
        self.assertNotIn("llave", x)


class TestPagosRaros(Base):
    def test_push_y_qr_pagados(self):
        r = self.pedir()
        p = r["pedido"]
        self.http("POST", f"/api/p/{p['id']}/cobro?k={p['llave']}", {"metodo": "qr"})
        self.pagar(r, cobro=0)
        self.pagar(r, cobro=1, txid="01QRPAGO9", rastreo="RK2")
        (a,) = self.alertas("duplicado")
        self.assertIn("Devuélvelo", a["texto"])
        self.assertEqual(catalogo.saldo("V1027")["ganada"], round(459 * 0.25, 2))

    def test_qr_pagado_dos_veces(self):
        r = self.pedir(metodo="enlace", telefono=None)
        p = r["pedido"]
        self.http("POST", f"/api/p/{p['id']}/cobro?k={p['llave']}", {"metodo": "qr"})
        self.pagar(r, txid="01QR1")
        self.pagar(r, txid="01QR2", rastreo="RK2")
        self.pagar(r, txid="01QR2", rastreo="RK2")
        self.assertEqual(len(self.alertas("duplicado")), 1)
        self.assertEqual(catalogo.saldo("V1027")["ganada"], round(459 * 0.25, 2))

    def test_pago_despues_de_cancelar_no_se_pierde(self):
        r = self.pedir()
        p = r["pedido"]
        st, x = self.http("POST", f"/api/v/V1027/pedidos/{p['id']}/cancelar?k={self.k()}", {})
        self.assertEqual((st, x["estado"]), (200, "cancelado"))
        self.pagar(r)
        self.assertEqual(self.ver(r)["estado"], "pagado")
        self.assertEqual(catalogo.saldo("V1027")["ganada"], round(459 * 0.25, 2))
        st, _ = self.http("POST", f"/api/p/{p['id']}/cobro?k={p['llave']}", {"metodo": "qr"})
        self.assertEqual(st, 409)

    def test_pedido_cancelado_no_genera_cobros(self):
        r = self.pedir(metodo="enlace", telefono=None)
        p = r["pedido"]
        self.http("POST", f"/api/v/V1027/pedidos/{p['id']}/cancelar?k={self.k()}", {})
        st, x = self.http("POST", f"/api/p/{p['id']}/cobro?k={p['llave']}", {"metodo": "qr"})
        self.assertEqual(st, 409)
        self.assertIn("canceló", x["error"])

    def test_pagos_simultaneos_una_comision(self):
        r = self.pedir()
        c = self.cobros_de(r)[0]
        self.pey.tx[c["transactionId"]] = {"id": c["transactionId"], "status": "PAID", "metadata": {"trackingKey": "RK1"}}
        res = self.en_paralelo([lambda: self.webhook(self.evento(c)) for _ in range(3)] +
                               [lambda: cobros.consultar_pey(cobros.obtener(c["id"]), True) for _ in range(3)])
        self.assertTrue(all(x[0] for x in res), res)
        self.assertEqual(catalogo.saldo("V1027")["ganada"], round(459 * 0.25, 2))

    def test_pey_rechaza_el_push(self):
        self.pey.falla["/codi/pn"] = pey.PeyError("phoneNumber invalido", status=400)
        r = self.pedir()
        self.assertIn("pedido quedó guardado", r["aviso"])
        self.assertEqual(r["pedido"]["estado"], "por_cobrar")


class TestValidaciones(Base):
    def test_items(self):
        for items in ([], None, "x", [{"clave": "no-existe"}], [{"clave": "labial-mate", "cantidad": 0}],
                      [{"clave": "labial-mate", "cantidad": 21}], [{"clave": "labial-mate", "cantidad": True}],
                      [{"clave": "labial-mate", "cantidad": 1.5}], [1], [{"clave": ["x"]}]):
            st, r = self.http("POST", f"/api/v/V1027/pedidos?k={self.k()}", {"clienta": "Ana", "telefono": TEL, "items": items})
            self.assertEqual(st, 400, (items, r))
        self.assertEqual(self.pey.llamadas, [])

    def test_clienta_y_celular(self):
        casos = [{"clienta": "", "telefono": TEL}, {"clienta": None, "telefono": TEL}, {"clienta": ["x"], "telefono": TEL},
                 {"clienta": "Ana", "telefono": "55000000"}, {"clienta": "Ana", "telefono": "155 0000 00041"},
                 {"clienta": "Ana", "telefono": None}, {"clienta": "Ana", "telefono": {"a": 1}}]
        for c in casos:
            st, r = self.http("POST", f"/api/v/V1027/pedidos?k={self.k()}", {**c, "items": [{"clave": "labial-mate"}]})
            self.assertEqual(st, 400, (c, r))

    def test_renglones_repetidos_se_suman(self):
        r = self.pedir(items=[{"clave": "labial-mate", "cantidad": 2}, {"clave": "labial-mate", "cantidad": 3}])
        self.assertEqual(r["pedido"]["renglones"][0]["cantidad"], 5)
        self.assertEqual(r["pedido"]["total"], 645.0)

    def test_nombre_se_limpia(self):
        r = self.pedir(clienta="  María\n\tLópez\u0000  ")
        self.assertEqual(r["pedido"]["clienta"], "María López")

    def test_prueba_del_jurado(self):
        r = self.pedir(items=[{"clave": "prueba-jurado"}])
        self.assertEqual(r["pedido"]["total"], 1.0)
        self.assertEqual(r["pedido"]["comision"], 0.25)
        with mock.patch.dict(os.environ, {"PRUEBA_JURADO": "0"}):
            st, _ = self.http("POST", f"/api/v/V1027/pedidos?k={self.k()}",
                              {"clienta": "Ana", "telefono": TEL, "items": [{"clave": "prueba-jurado"}]})
            self.assertEqual(st, 400)

    def test_freno_por_celular(self):
        for i in range(3):
            self.pedir(clienta=f"Clienta {i}")
        r = self.pedir(clienta="Otra")
        self.assertIn("varias solicitudes", r["aviso"])


class TestAccesoVendedora(Base):
    def test_enlace_de_vendedora(self):
        for k in ("", "malo", self.k("V2048")):
            st, _ = self.http("GET", f"/api/v/V1027?k={k}")
            self.assertEqual(st, 401, k)
        st, _ = self.http("GET", f"/api/v/NOEXISTE?k={self.k()}")
        self.assertEqual(st, 404)
        st, v = self.http("GET", f"/api/v/V1027?k={self.k()}")
        self.assertEqual(st, 200)
        self.assertEqual(v["vendedora"]["nombre"], "Ana Torres")

    def test_vista_de_la_vendedora(self):
        r = self.pedir()
        self.pagar(r)
        self.pedir(items=[{"clave": "labial-mate"}], clienta="Dos")
        st, v = self.http("GET", f"/api/v/V1027?k={self.k()}")
        self.assertEqual(v["hoy"]["cobrado"], 459.0)
        self.assertEqual(v["hoy"]["comision"], 114.75)
        self.assertEqual(len(v["pedidos"]), 2)
        self.assertEqual(v["movimientos"][0]["tipo"], "comision")

    def test_no_ve_pedidos_ajenos(self):
        r = self.pedir()
        p = r["pedido"]
        st, _ = self.http("POST", f"/api/v/V2048/pedidos/{p['id']}/cancelar?k={self.k('V2048')}", {})
        self.assertEqual(st, 404)
        st, _ = self.http("POST", f"/api/v/V2048/pedidos/{p['id']}/cobrar?k={self.k('V2048')}", {})
        self.assertEqual(st, 404)


class TestEmpresa(Base):
    def test_panel_y_corte(self):
        h = self.login()
        r = self.pedir()
        self.reloj.avanzar(5)
        self.pagar(r)
        r2 = self.pedir(codigo="V2048", items=[{"clave": "tenis-ligeros"}], telefono="5500000002")
        self.pagar(r2)
        st, e = self.http("GET", "/api/empresa", headers=h)
        self.assertEqual(st, 200, e)
        self.assertEqual(e["cobrado"], 459 + 699)
        self.assertEqual(e["comisiones"], round(459 * .25 + 699 * .30, 2))
        self.assertEqual(e["neto"], round(1158 - e["comisiones"], 2))
        self.assertEqual(e["porPagarComisiones"], e["comisiones"])
        st, x = self.http("POST", "/api/empresa/vendedoras/V1027/corte", {"referencia": "SPEI 123456"}, h)
        self.assertEqual(st, 200, x)
        self.assertEqual(x["porPagar"], 0)
        self.assertEqual(x["pagada"], 114.75)
        st, _ = self.http("POST", "/api/empresa/vendedoras/V1027/corte", {"referencia": "SPEI 123456"}, h)
        self.assertEqual(st, 409)
        st, _ = self.http("POST", "/api/empresa/vendedoras/V2048/corte", {"referencia": ""}, h)
        self.assertEqual(st, 400)

    def test_alta_de_vendedora(self):
        h = self.login()
        st, v = self.http("POST", "/api/empresa/vendedoras", {"nombre": "Paty Gómez", "comision": 28}, h)
        self.assertEqual(st, 201, v)
        self.assertIn(f"/v/{v['codigo']}?k=", v["enlace"])
        for d in ({"nombre": ""}, {"nombre": "X", "comision": 28}, {"nombre": "Paty", "comision": 80},
                  {"nombre": "Paty", "comision": True}, {"nombre": "Paty", "comision": "abc"}):
            st, _ = self.http("POST", "/api/empresa/vendedoras", d, h)
            self.assertEqual(st, 400, d)

    def test_panel_exige_pin(self):
        st, _ = self.http("GET", "/api/empresa")
        self.assertEqual(st, 401)
        for _ in range(7):
            st, r = self.http("POST", "/api/empresa/login", {"pin": "0000"})
        self.assertIn("Te queda 1 intento.", r["error"])
        st, _ = self.http("POST", "/api/empresa/login", {"pin": "0000"})
        self.assertEqual(st, 429)

    def test_alerta_devuelta(self):
        h = self.login()
        r = self.pedir(metodo="enlace", telefono=None)
        p = r["pedido"]
        self.http("POST", f"/api/p/{p['id']}/cobro?k={p['llave']}", {"metodo": "qr"})
        self.pagar(r, txid="01QR1")
        self.pagar(r, txid="01QR2")
        (a,) = self.alertas("duplicado")
        st, _ = self.http("POST", f"/api/empresa/alertas/{a['id']}/devuelto", {}, h)
        self.assertEqual(st, 200)
        st, _ = self.http("POST", f"/api/empresa/alertas/{a['id']}/devuelto", {}, h)
        self.assertEqual(st, 409)


class TestSinApiKey(Base):
    real = False

    def test_no_cobra_sin_llave(self):
        st, r = self.http("POST", f"/api/v/V1027/pedidos?k={self.k()}",
                          {"clienta": "Ana", "telefono": TEL, "items": [{"clave": "labial-mate"}]})
        self.assertEqual(st, 503)
        st, _ = self.http("POST", "/api/simulador/abc/pagar", {})
        self.assertEqual(st, 404)

    def test_paginas(self):
        for ruta in ("/", "/v/V1027", "/p/abc", "/empresa", "/demo"):
            st, html = self.http("GET", ruta)
            self.assertEqual(st, 200, ruta)
            self.assertIn("<html", html)

    def test_config_demo(self):
        st, c = self.http("GET", "/api/config")
        self.assertFalse(c["peyConfigurado"])
        self.assertEqual(len(c["vendedorasDemo"]), 3)
        self.assertEqual(c["pinPrueba"], None)  # hay PIN_EMPRESA propio en las pruebas

    def test_sin_prueba_jurado_no_hay_demo(self):
        with mock.patch.dict(os.environ, {"PRUEBA_JURADO": "0"}):
            st, _ = self.http("GET", "/api/demo/feed")
            self.assertEqual(st, 404)
            st, c = self.http("GET", "/api/config")
            self.assertNotIn("vendedorasDemo", c)
