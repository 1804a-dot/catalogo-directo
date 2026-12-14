"""Catalogo Directo: la vendedora cobra con CoDi, el dinero llega a la empresa y la comision se acredita al instante.

Una sola Lambda sirve la API, el webhook de pey, las paginas (portada, app de la vendedora, pagina de pago de la clienta,
panel de la empresa y demo en vivo) y la tarea programada "sondear".
"""

import hmac
import json
import logging
import time
from pathlib import Path
from urllib.parse import unquote

from peycore import cobros, config, http
from peycore.http import HttpError, respuesta

import acceso
import catalogo
import util

log = logging.getLogger("catalogo")
ESTATICOS = Path(__file__).resolve().parent / "static"

app = http.App(estaticos=ESTATICOS)
for _ruta, _archivo in (("/v/{codigo}", "vendedora.html"), ("/p/{id}", "clienta.html"), ("/empresa", "empresa.html"),
                        ("/demo", "demo.html")):
    app.pagina(_ruta, _archivo)

_limpio_en = 0
_sembrado_en = None


def _preparar():
    """Olvida cada minuto los parametros SSM vacios (claves recien configuradas) y siembra las vendedoras de ejemplo."""
    global _limpio_en, _sembrado_en
    ahora = time.time()
    if ahora - _limpio_en >= 60:
        _limpio_en = ahora
        for k in [k for k, v in config._cache.items() if not v]:
            config._cache.pop(k, None)
    db = util.db()
    if _sembrado_en is not db:
        try:
            catalogo.semilla()
        except Exception:  # nunca tumbar la pagina por la semilla
            log.exception("no se pudo sembrar")
        _sembrado_en = db


def _empresa(req):
    _preparar()
    acceso.exigir_empresa(req)


def _texto(d, campo, maximo=80):
    v = d.get(campo)
    if v is None:
        return None
    if not isinstance(v, (str, int)) or isinstance(v, bool):
        raise ValueError(f"Dato no válido: {campo}.")
    return str(v)[:maximo]


def _llave_pedido(req, p):
    k = req.query.get("k") or req.headers.get("x-llave") or ""
    if not p or not isinstance(k, str) or not k or not k.isascii() or \
            not hmac.compare_digest(k.encode(), str(p.get("llave", "")).encode()):
        raise HttpError(404, "No encontramos ese pedido. Pide a tu vendedora el enlace otra vez.")
    return p


# ------------------------------------------------------------------ salud, configuracion y webhook

@app.get("/api/salud")
def salud(req):
    _preparar()
    return {"ok": True, "modo": config.modo(), "peyConfigurado": catalogo.configurada()}


@app.get("/api/config")
def configuracion(req):
    _preparar()
    r = {**catalogo.config_publica(), "pinPrueba": acceso.pin_visible()}
    if catalogo.prueba_jurado() or catalogo.simulador_local():
        # Demo del jurado: enlaces de las vendedoras de ejemplo (datos ficticios).
        r["vendedorasDemo"] = [{"codigo": v["codigo"], "nombre": v["nombre"],
                                "url": f"/v/{v['codigo']}?k={catalogo.llave_vendedora(v['codigo'])}"}
                               for v in catalogo.vendedoras() if v["codigo"] in {x["codigo"] for x in catalogo.VENDEDORAS_DEMO}]
    return r


@app.post("/webhooks/pey")
def webhook_pey(req):
    _preparar()
    st, r = cobros.procesar_webhook(req.headers, req.cuerpo)
    if st == 200:
        util.db().put({"pk": "WEBHOOK", "sk": "ULTIMO", "ts": util.ahora()})
        if r.get("cobro") and r.get("cambio") is False:
            try:
                ev = json.loads(req.cuerpo)
                c = cobros.obtener(r["cobro"])
                tx = ev.get("transactionId")
                if c and tx and c.get("transactionId") and tx != c["transactionId"]:
                    catalogo.pago_repetido(c, tx, ev.get("amount") or c["monto"], (ev.get("metadata") or {}).get("trackingKey"))
            except (ValueError, KeyError, TypeError):
                log.warning("no se pudo revisar un pago repetido")
    return respuesta(st, r)


# ------------------------------------------------------------------ vendedora (enlace personal)

@app.get("/api/v/{codigo}")
def vendedora(req):
    _preparar()
    v = acceso.exigir_vendedora(req, req.params["codigo"])
    return catalogo.vista_vendedora(v["codigo"])


@app.post("/api/v/{codigo}/pedidos")
def vendedora_pedido(req):
    _preparar()
    v = acceso.exigir_vendedora(req, req.params["codigo"])
    d = req.json()
    p, aviso = catalogo.crear_pedido(v["codigo"], d.get("clienta"), _texto(d, "telefono", 30), d.get("items"),
                                     d.get("metodo", "push"))
    return respuesta(201, {"pedido": catalogo.pedido_publico(p, "vendedora"), "aviso": aviso,
                           "enlace": f"{req.origen}/p/{p['id']}?k={p['llave']}"})


@app.post("/api/v/{codigo}/pedidos/{id}/cobrar")
def vendedora_cobrar(req):
    _preparar()
    v = acceso.exigir_vendedora(req, req.params["codigo"])
    p = catalogo.pedido(req.params["id"])
    if not p or p["vendedora"] != v["codigo"]:
        raise HttpError(404, "No encontramos ese pedido.")
    catalogo.cobrar(p["id"], "push", _texto(req.json(), "telefono", 30), "vendedora")
    return catalogo.pedido_publico(catalogo.pedido(p["id"]), "vendedora")


@app.post("/api/v/{codigo}/pedidos/{id}/cancelar")
def vendedora_cancelar(req):
    _preparar()
    v = acceso.exigir_vendedora(req, req.params["codigo"])
    return catalogo.pedido_publico(catalogo.cancelar_pedido(v["codigo"], req.params["id"]), "vendedora")


# ------------------------------------------------------------------ clienta (enlace del pedido)

@app.get("/api/p/{id}")
def clienta_pedido(req):
    _preparar()
    p = _llave_pedido(req, catalogo.pedido(req.params["id"]))
    p = catalogo.refrescar_pedido(p)
    return catalogo.pedido_publico(p, "clienta")


@app.post("/api/p/{id}/cobro")
def clienta_cobro(req):
    _preparar()
    p = _llave_pedido(req, catalogo.pedido(req.params["id"]))
    d = req.json()
    metodo = d.get("metodo")
    catalogo.cobrar(p["id"], metodo if metodo in ("push", "qr") else "", _texto(d, "telefono", 30), "clienta")
    return respuesta(201, catalogo.pedido_publico(catalogo.pedido(p["id"]), "clienta"))


# ------------------------------------------------------------------ demo del jurado

@app.get("/api/demo/feed")
def demo_feed(req):
    """Solo con PRUEBA_JURADO=1 (o en el simulador): llamadas a pey sin datos personales (celular enmascarado)."""
    _preparar()
    if not catalogo.prueba_jurado() and not catalogo.simulador_local():
        raise HttpError(404, "No encontrado")
    return {"feed": catalogo.eventos(20), "peyConfigurado": catalogo.configurada(), "ahora": util.ahora()}


# ------------------------------------------------------------------ panel de la empresa

@app.post("/api/empresa/login")
def empresa_login(req):
    _preparar()
    return {"token": acceso.iniciar_sesion(req.json().get("pin"), req.ip)}


@app.get("/api/empresa")
def empresa(req):
    _empresa(req)
    r = catalogo.resumen_empresa(req.query.get("fecha") or None)
    ultimo = util.db().get("WEBHOOK", "ULTIMO")
    r["webhookUltimo"] = ultimo["ts"] if ultimo else None
    r["webhookConfigurado"] = bool(config.pey_webhook_secret())
    r["pinPrueba"] = acceso.pin_visible()
    return r


@app.post("/api/empresa/vendedoras")
def empresa_alta(req):
    _empresa(req)
    d = req.json()
    v = catalogo.alta_vendedora(d.get("nombre"), d.get("comision"))
    return respuesta(201, {"codigo": v["codigo"], "nombre": v["nombre"], "comision": v["comision"],
                           "enlace": f"{req.origen}/v/{v['codigo']}?k={catalogo.llave_vendedora(v['codigo'])}"})


@app.get("/api/empresa/vendedoras/{codigo}/enlace")
def empresa_enlace(req):
    _empresa(req)
    v = catalogo.exigir_vendedora(req.params["codigo"])
    return {"codigo": v["codigo"], "enlace": f"{req.origen}/v/{v['codigo']}?k={catalogo.llave_vendedora(v['codigo'])}"}


@app.post("/api/empresa/vendedoras/{codigo}/corte")
def empresa_corte(req):
    _empresa(req)
    return catalogo.registrar_corte(req.params["codigo"], req.json().get("referencia"))


@app.post("/api/empresa/alertas/{id}/{accion}")
def empresa_alerta(req):
    _empresa(req)
    return catalogo.atender_alerta(unquote(req.params["id"]), req.params["accion"])


# ------------------------------------------------------------------ simulador local (nunca en AWS)

@app.post("/api/simulador/{id}/pagar")
def simulador_pagar(req):
    """Solo `python dev.py --simulador`: el "banco" autoriza el cobro simulado vigente del pedido."""
    if not catalogo.simulador_local():
        raise HttpError(404, "No encontrado")
    p = _llave_pedido(req, catalogo.pedido(req.params["id"]))
    pendientes = [c for c in (cobros.obtener(i) for i in p.get("cobros") or []) if c and c["estado"] == "pendiente"]
    if not pendientes:
        raise HttpError(409, "No hay un cobro pendiente en este pedido.")
    cobros.simular_pago(pendientes[-1]["id"])
    return catalogo.pedido_publico(catalogo.pedido(p["id"]), "clienta")


# ------------------------------------------------------------------ tarea programada (cada minuto)

@app.tarea("sondear")
def sondear():
    _preparar()
    return {"cobros": cobros.sondear()}


handler = app.handler
