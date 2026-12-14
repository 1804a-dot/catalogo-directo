"""Ciclo de vida de un cobro CoDi, comun a todos los proyectos.

Estados: pendiente -> pagado | vencido | cancelado.  (vencido -> pagado tambien se acepta:
si el banco confirma un pago, el dinero ya llego y hay que reflejarlo.)

Garantias:
- La confirmacion SOLO ocurre en el servidor: por webhook de pey con firma verificada, o
  consultando a pey con la API key (sondeo / consulta bajo demanda). Nunca desde el navegador.
- marcar_pagado es idempotente: una escritura condicional (estado in [pendiente, vencido])
  garantiza que el efecto del pago (marcar orden, liberar cita, etc.) se dispara una sola vez.
- Los webhooks repetidos se descartan por webhook-id.
- Si el efecto falla (p. ej. Shopify no responde) queda en la lista EFECTOS y se reintenta.

Llaves en la tabla:
  COBRO#<id> / COBRO           el cobro
  REF#<ref>  / COBRO#<id>      cobros de una referencia del proyecto (orden, cita, alumno...)
  PENDIENTES / <id>            cobros por vigilar (sondeo)
  EFECTOS    / <id>            efectos pendientes de reintento
  WEBHOOK#<webhook-id> / WH    deduplicacion de webhooks (con ttl)
  PEYTX#<transactionId> / IDX  indice transaccion -> cobro
  PEYQR#<codiQrId> / IDX       indice QR -> cobro
"""

import json
import logging
import secrets
import time

from . import almacen, config, firma, pey

log = logging.getLogger("peycore")

ESTADOS_FINALES = ("pagado", "cancelado")
VENTANA_SONDEO_S = 3  # no consultar a pey mas de una vez cada 3 s por cobro
GRACIA_VENCIMIENTO_S = 60  # tras vencer, se sigue consultando un minuto por si el pago llego tarde

_al_pagar = []


def al_pagar(fn):
    """Registra fn(cobro) para ejecutarse UNA vez cuando un cobro pasa a pagado. Uso: @cobros.al_pagar"""
    _al_pagar.append(fn)
    return fn


def _ahora():
    return int(time.time())


def _nuevo_id():
    return secrets.token_hex(6)


def _db():
    return almacen.obtener()


def _num_ref():
    return str(secrets.randbelow(9_999_999) + 1)


def solo_digitos(tel):
    d = "".join(ch for ch in str(tel or "") if ch.isdigit())
    return d[-10:] if len(d) >= 10 else d


def crear(ref, monto, concepto, metodo="push", telefono=None, vigencia=360, tipo="", meta=None, datos=None):
    """Crea el cobro en pey y lo guarda.

    ref: identificador del proyecto (orden, cita, alumno...). metodo: 'push' | 'qr' | 'link'.
    vigencia: segundos (minimo 360 en pey). meta: pares extra que viajan a pey en metadata.
    datos: dict libre que se guarda junto al cobro (no viaja a pey).
    """
    monto = round(float(monto), 2)
    if not (0 < monto <= 1_000_000):
        raise ValueError("El monto debe ser mayor a 0 y hasta 1,000,000.")
    metodo = metodo if metodo in ("push", "qr", "link") else "push"
    telefono = solo_digitos(telefono)
    if metodo == "push" and len(telefono) != 10:
        raise ValueError("Para mandar la solicitud al banco se necesita un celular de 10 digitos.")
    vigencia = max(int(vigencia or 360), 360)
    cid = _nuevo_id()
    ahora = _ahora()
    c = {
        "pk": f"COBRO#{cid}",
        "sk": "COBRO",
        "id": cid,
        "ref": str(ref),
        "tipo": tipo,
        "monto": monto,
        "concepto": (concepto or "Pago")[:40],
        "metodo": metodo,
        "telefono": telefono,
        "estado": "pendiente",
        "modo": config.modo(),
        "creado": ahora,
        "vence": ahora + vigencia,
        "numRef": _num_ref(),
        "datos": datos or {},
    }
    metadata = {"cobroId": cid, "ref": str(ref)}
    metadata.update(meta or {})
    if c["modo"] == "real":
        if metodo == "push":
            r = pey.crear_push(monto, telefono, c["concepto"], c["numRef"], vigencia, metadata)
            c["transactionId"] = r.get("transactionId")
            c["codiId"] = r.get("codiId")
        elif metodo == "qr":
            r = pey.crear_qr(monto, c["concepto"], c["numRef"], vigencia, metadata, imagen=True)
            c["codiQrId"] = r.get("id")
            c["qrString"] = r.get("qrString")
            if r.get("qrImage"):
                c["qrImagen"] = "data:image/png;base64," + r["qrImage"]
        else:
            raise ValueError("Para links de pago usa crear_link().")
    else:
        if metodo == "qr":
            c["qrString"] = json.dumps({"DEMO": True, "cobro": cid})
    db = _db()
    db.put(c)
    db.put({"pk": f"REF#{c['ref']}", "sk": f"COBRO#{cid}", "id": cid, "creado": ahora})
    db.put({"pk": "PENDIENTES", "sk": cid, "vence": c["vence"]})
    if c.get("transactionId"):
        db.put({"pk": f"PEYTX#{c['transactionId']}", "sk": "IDX", "id": cid})
    if c.get("codiQrId"):
        db.put({"pk": f"PEYQR#{c['codiQrId']}", "sk": "IDX", "id": cid})
    log.info("cobro creado %s ref=%s $%s %s modo=%s", cid, ref, monto, metodo, c["modo"])
    return c


def obtener(cid):
    return _db().get(f"COBRO#{cid}", "COBRO")


def de_referencia(ref):
    """Cobros de una referencia, del mas nuevo al mas viejo."""
    ids = [x["id"] for x in _db().consultar(f"REF#{ref}", "COBRO#")]
    cobros = [c for c in (obtener(i) for i in ids) if c]
    return sorted(cobros, key=lambda c: c["creado"], reverse=True)


def _quitar_pendiente(cid):
    _db().borrar("PENDIENTES", cid)


def _ejecutar_efectos(c):
    if not _al_pagar:
        return
    try:
        for fn in _al_pagar:
            fn(c)
        _db().actualizar_si(c["pk"], "COBRO", {"efecto": "ok"})
        _db().borrar("EFECTOS", c["id"])
    except Exception as e:  # se reintenta en el siguiente sondeo
        log.exception("efecto fallo para %s", c["id"])
        _db().actualizar_si(c["pk"], "COBRO", {"efecto": "error", "efectoError": str(e)[:300]})
        _db().put({"pk": "EFECTOS", "sk": c["id"], "intentos": int(c.get("efectoIntentos", 0)) + 1})


def marcar_pagado(cid, transaction_id=None, rastreo=None, fuente="consulta", fecha_pago=None):
    """Unica puerta para marcar pagado. Devuelve (cobro, cambio). cambio=False si ya estaba pagado."""
    pagado = int(fecha_pago) if fecha_pago else _ahora()
    cambios = {"estado": "pagado", "pagado": pagado, "confirmadoPor": fuente, "efecto": "pendiente"}
    if transaction_id:
        cambios["transactionId"] = transaction_id
    if rastreo:
        cambios["rastreo"] = rastreo
    c = _db().actualizar_si(f"COBRO#{cid}", "COBRO", cambios, {"estado": ["pendiente", "vencido"]})
    if c is None:
        return obtener(cid), False
    _quitar_pendiente(cid)
    log.info("PAGADO %s $%s via %s", cid, c["monto"], fuente)
    if _al_pagar:
        # Se anota ANTES de ejecutar: si el proceso muere a medias, el sondeo lo reintenta.
        _db().put({"pk": "EFECTOS", "sk": cid, "intentos": 0})
    _ejecutar_efectos(c)
    return obtener(cid), True


def cancelar(cid, motivo="cancelado"):
    c = _db().actualizar_si(f"COBRO#{cid}", "COBRO", {"estado": "cancelado", "motivo": motivo}, {"estado": "pendiente"})
    if c:
        _quitar_pendiente(cid)
    return c


def _vencer(c):
    r = _db().actualizar_si(c["pk"], "COBRO", {"estado": "vencido"}, {"estado": "pendiente"})
    return r or c


def consultar_pey(c, forzar=False):
    """Pregunta a pey por un cobro pendiente/vencido (modo real). Devuelve el cobro actualizado."""
    if c is None or c["estado"] in ESTADOS_FINALES or c.get("modo") != "real":
        return c
    ahora = _ahora()
    if not forzar and ahora - int(c.get("consultado", 0)) < VENTANA_SONDEO_S:
        return c
    _db().actualizar_si(c["pk"], "COBRO", {"consultado": ahora})
    try:
        if c["metodo"] == "push" and c.get("transactionId"):
            t = pey.transaccion(c["transactionId"])
            if t.get("status") == "PAID":
                return marcar_pagado(c["id"], t.get("id"), (t.get("metadata") or {}).get("trackingKey"), "consulta", t.get("datePaid"))[0]
        elif c["metodo"] == "qr" and c.get("codiQrId"):
            r = pey.transacciones_qr(c["codiQrId"])
            pagada = next((x for x in r.get("items", []) if x.get("status") == "PAID"), None)
            if pagada:
                return marcar_pagado(c["id"], pagada.get("id"), (pagada.get("metadata") or {}).get("trackingKey"), "consulta", pagada.get("datePaid"))[0]
    except pey.PeyError as e:
        if e.status != 404:
            log.warning("consulta a pey fallo para %s: %s (requestId=%s)", c["id"], e, e.request_id)
    return obtener(c["id"])


def refrescar(cid):
    """Estado al dia de un cobro: consulta a pey si hace falta y lo vence si ya expiro."""
    c = obtener(cid)
    if c is None or c["estado"] in ESTADOS_FINALES:
        return c
    c = consultar_pey(c)
    if c["estado"] == "pendiente" and _ahora() > c["vence"]:
        c = _vencer(c)
    return c


def sondear():
    """Tarea programada: revisa todos los pendientes y reintenta efectos fallidos."""
    db = _db()
    ahora = _ahora()
    revisados = 0
    for p in db.consultar("PENDIENTES"):
        c = obtener(p["sk"])
        if c is None or c["estado"] in ESTADOS_FINALES:
            _quitar_pendiente(p["sk"])
            continue
        c = consultar_pey(c, forzar=True)
        revisados += 1
        if c["estado"] == "pendiente" and ahora > c["vence"]:
            c = _vencer(c)
        if c["estado"] == "vencido" and ahora > c["vence"] + GRACIA_VENCIMIENTO_S:
            _quitar_pendiente(c["id"])
    for e in db.consultar("EFECTOS"):
        c = obtener(e["sk"])
        if c and c["estado"] == "pagado" and c.get("efecto") != "ok" and int(e.get("intentos", 0)) < 20:
            _ejecutar_efectos({**c, "efectoIntentos": e.get("intentos", 0)})
    return revisados


def procesar_webhook(headers, cuerpo):
    """Procesa un webhook de pey. headers en minusculas, cuerpo = string crudo.

    Devuelve (status_http, dict). Verifica firma, descarta repetidos y marca pagado.
    """
    secreto = config.pey_webhook_secret()
    if not secreto:
        return 503, {"error": "Webhook sin secreto configurado; se confirma por consulta."}
    if not firma.verificar(secreto, headers, cuerpo):
        return 401, {"error": "Firma invalida"}
    wid = headers.get("webhook-id")
    if not _db().put_si_no_existe({"pk": f"WEBHOOK#{wid}", "sk": "WH", "ttl": _ahora() + 7 * 86400}):
        return 200, {"ok": True, "repetido": True}
    try:
        return _procesar_evento(cuerpo)
    except Exception:
        # Si algo falla, se borra la marca para que el reintento de pey no se tome como repetido.
        _db().borrar(f"WEBHOOK#{wid}", "WH")
        raise


def _procesar_evento(cuerpo):
    ev = json.loads(cuerpo)
    tipo = ev.get("type")
    if tipo not in ("codi.qr.payment_received", "codi.pn.payment_received"):
        return 200, {"ok": True, "ignorado": tipo}
    meta = (ev.get("metadata") or {}).get("externalMetadata") or {}
    cid = meta.get("cobroId")
    if not cid:
        idx = None
        if ev.get("codiQrId"):
            idx = _db().get(f"PEYQR#{ev['codiQrId']}", "IDX")
        if not idx and ev.get("transactionId"):
            idx = _db().get(f"PEYTX#{ev['transactionId']}", "IDX")
        cid = idx and idx["id"]
    if not cid or not obtener(cid):
        return 200, {"ok": True, "sinCobro": True}
    c, cambio = marcar_pagado(cid, ev.get("transactionId"), (ev.get("metadata") or {}).get("trackingKey"), "webhook", ev.get("datePaid"))
    return 200, {"ok": True, "cobro": cid, "cambio": cambio}


def simular_pago(cid):
    """Solo en modo demo: marca pagado un cobro simulado (se indica en la interfaz)."""
    c = obtener(cid)
    if not c or c.get("modo") != "demo":
        raise PermissionError("Solo disponible para cobros en modo demo.")
    return marcar_pagado(cid, "DEMO-" + secrets.token_hex(4), "DEMO", "simulado")


def publico(c):
    """Lo que puede ver el pagador (sin ids internos de pey ni telefono completo)."""
    if not c:
        return None
    tel = c.get("telefono") or ""
    return {
        "id": c["id"],
        "monto": c["monto"],
        "concepto": c["concepto"],
        "metodo": c["metodo"],
        "estado": c["estado"],
        "modo": c.get("modo"),
        "vence": c["vence"],
        "creado": c["creado"],
        "pagado": c.get("pagado"),
        "rastreo": c.get("rastreo"),
        "telefono": ("••••••" + tel[-4:]) if tel else "",
        "qrImagen": c.get("qrImagen"),
        "qrString": c.get("qrString"),
        "ahora": _ahora(),
    }
