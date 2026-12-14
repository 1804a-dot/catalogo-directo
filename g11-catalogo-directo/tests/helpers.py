"""Utilidades de las pruebas de Catalogo Directo: almacen temporal, pey FALSO (ninguna prueba sale a la red),
webhooks firmados y reloj controlable."""

import base64
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

AQUI = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AQUI / "app"))

for _v in ("PEY_API_KEY", "PEY_API_KEY_PARAM", "PEY_WEBHOOK_SECRET_PARAM", "TABLE_NAME", "PIN_EMPRESA", "PIN_EMPRESA_PARAM", "EMPRESA_NOMBRE", "CAMPANA", "COMISION_DEFECTO",
           "SIMULADOR_LOCAL", "PRODUCTOS", "PRUEBA_JURADO",
           "PEY_BANK_ACCOUNT_ID", "SECRETO_SERVIDOR"):
    os.environ.pop(_v, None)
SECRETO = "whsec_" + base64.b64encode(b"clave-de-prueba-catalogo-directo").decode()
os.environ["PEY_WEBHOOK_SECRET"] = SECRETO

from peycore import almacen, cobros, config, firma, pey  # noqa: E402
from peycore.devserver import invocar  # noqa: E402

import catalogo  # noqa: E402
import handler  # noqa: E402
import util  # noqa: E402

TEL = "5500000001"


class PeyFalso:
    """Reemplaza peycore.pey._solicitud. Guarda cada llamada y responde como la API documentada."""

    def __init__(self):
        self.llamadas = []
        self.tx = {}
        self.qr_items = {}
        self.falla = {}

    def __call__(self, metodo, ruta, cuerpo=None):
        self.llamadas.append((metodo, ruta, cuerpo))
        for prefijo, error in self.falla.items():
            if ruta.startswith(prefijo):
                raise error
        n = len(self.llamadas)
        if ruta == "/codi/pn":
            return {"transactionId": f"01PN{n:06d}", "codiId": f"9{n:019d}"}
        if ruta == "/codi/qr":
            return {"id": f"qr{n:06d}", "qrString": '{"TYP":20,"v":{"DEV":"falso"}}', "qrImage": "iVBORw0KGgo="}
        if ruta.startswith("/transaction/codi/qr/"):
            return {"items": self.qr_items.get(ruta.rsplit("/", 1)[1], [])}
        if ruta.startswith("/transaction/"):
            return self.tx.get(ruta.rsplit("/", 1)[1], {"status": "PENDING"})
        raise AssertionError("ruta inesperada " + ruta)

    def rutas(self, prefijo):
        return [(m, r, c) for m, r, c in self.llamadas if r.startswith(prefijo)]


class Reloj:
    """time.time controlable: avanzar(s) mueve el reloj de toda la app (util, cobros, firma)."""

    def __init__(self):
        self.t = float(int(time.time()))

    def __call__(self):
        return self.t

    def avanzar(self, s):
        self.t += s


class Base(unittest.TestCase):
    real = True

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        almacen.usar(almacen.AlmacenLocal(Path(self.tmp) / "datos.json"))
        config._cache.clear()
        self.pey = PeyFalso()
        self.reloj = Reloj()
        entorno = {"PIN_EMPRESA": "4826", "PRUEBA_JURADO": "1"}
        if self.real:
            entorno["PEY_API_KEY"] = "llave-falsa-de-prueba"
        self.parches = [mock.patch.dict(os.environ, entorno), mock.patch.object(pey, "_solicitud", self.pey),
                        mock.patch("time.time", self.reloj)]
        for p in self.parches:
            p.start()
        self.db = almacen.obtener()
        self._wid = 0

    def tearDown(self):
        for p in reversed(self.parches):
            p.stop()
        almacen.usar(None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ------------------------------------------------------------------ HTTP
    def http(self, metodo, ruta, cuerpo=None, headers=None):
        return invocar(handler.app, metodo, ruta, cuerpo, headers)

    def k(self, codigo="V1027"):
        handler._preparar()
        return catalogo.llave_vendedora(codigo)

    def pedir(self, codigo="V1027", items=None, telefono=TEL, metodo="push", clienta="Clienta Uno", esperado=201):
        st, r = self.http("POST", f"/api/v/{codigo}/pedidos?k={self.k(codigo)}",
                          {"clienta": clienta, "telefono": telefono, "metodo": metodo,
                           "items": items if items is not None else [{"clave": "perfume-lirio", "cantidad": 1}]})
        self.assertEqual(st, esperado, r)
        return r

    def ver(self, r):
        p = r["pedido"]
        st, x = self.http("GET", f"/api/p/{p['id']}?k={p['llave']}")
        self.assertEqual(st, 200, x)
        return x

    def cobros_de(self, r):
        return [cobros.obtener(i) for i in catalogo.pedido(r["pedido"]["id"])["cobros"]]
    def evento(self, c, txid=None, rastreo="RK123456789", monto=None):
        ev = {"amount": monto if monto is not None else c["monto"], "apiKeyId": "01APIKEY", "concept": c["concepto"],
              "datePaid": int(self.reloj.t), "numRef": c["numRef"],
              "metadata": {"clabe": "000000000000000000", "bankCode": 40012, "accountType": 40, "trackingKey": rastreo,
                           "externalMetadata": {"cobroId": c["id"], "ref": c["ref"]}}}
        if c["metodo"] == "push":
            ev.update({"type": "codi.pn.payment_received", "transactionId": txid or c["transactionId"]})
        else:
            ev.update({"type": "codi.qr.payment_received", "codiQrId": c["codiQrId"], "transactionId": txid or "01QRPAGO1"})
        return ev

    def webhook(self, cuerpo, wid=None, firma_valida=True):
        texto = cuerpo if isinstance(cuerpo, str) else json.dumps(cuerpo)
        if wid is None:
            self._wid += 1
            wid = f"msg_{self._wid}_{util.nuevo_id(3)}"
        ts = str(int(self.reloj.t))
        sig = firma.firmar(SECRETO if firma_valida else SECRETO[:-6] + "AAAAA=", wid, ts, texto)
        return self.http("POST", "/webhooks/pey", texto, {"webhook-id": wid, "webhook-timestamp": ts, "webhook-signature": sig})

    def pagar(self, r, cobro=-1, **kw):
        st, w = self.webhook(self.evento(self.cobros_de(r)[cobro], **kw))
        self.assertEqual(st, 200, w)
        return w

    def login(self, pin="4826"):
        st, r = self.http("POST", "/api/empresa/login", {"pin": pin})
        self.assertEqual(st, 200, r)
        return {"authorization": "Bearer " + r["token"]}

    def alertas(self, tipo=None):
        return [a for a in catalogo.alertas() if tipo is None or a["tipo"] == tipo]

    def en_paralelo(self, funciones):
        barrera = threading.Barrier(len(funciones))
        salida = [None] * len(funciones)

        def corre(i, fn):
            barrera.wait()
            try:
                salida[i] = (True, fn())
            except Exception as e:  # noqa: BLE001
                salida[i] = (False, e)

        hilos = [threading.Thread(target=corre, args=(i, fn)) for i, fn in enumerate(funciones)]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join(60)
        return salida
