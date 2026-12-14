"""Catalogo Directo: la vendedora de catalogo cobra con CoDi, el dinero llega a la empresa y su comision queda
acreditada en el mismo instante en que el banco confirma.

Flujo:
  1. La vendedora arma el pedido de su clienta con productos de la campana y lo cobra: solicitud push al celular de la
     clienta (POST /codi/pn) o enlace por WhatsApp a /p/<pedido>, donde la clienta paga con push o QR (POST /codi/qr).
  2. El cobro se crea con la API key de la EMPRESA: el dinero llega a su cuenta, no a la vendedora (sin efectivo).
  3. Cuando el banco confirma (webhook firmado o consulta GET /transaction/...), el pedido pasa a pagado UNA vez y la
     comision (porcentaje congelado al crear el pedido) se acredita en el saldo de la vendedora.
  4. La empresa paga las comisiones por fuera (pey no hace pagos salientes por API) y registra el corte.
  El pedido entra a la campana ya pagado: nunca se entrega primero y se cobra despues.

Llaves:
  VEND#<codigo> / V          vendedora (nombre, comision %)
  VENDS / <codigo>           indice de vendedoras
  PED#<id> / P               pedido
  VPED#<codigo> / <ts>-<id>  pedidos de una vendedora
  DIA#<fecha> / <ts>-<id>    pedidos del dia
  SALDO#<codigo> / S         comision ganada y pagada (centavos)
  MOV#<codigo> / <ts>-<ref>  movimientos (comision acreditada, corte pagado)
  FEED / ..., ALERTAS / ...
"""

import hashlib
import hmac
import json
import logging
import secrets
import unicodedata

from peycore import cobros, config, pey
from peycore.http import HttpError

import util

log = logging.getLogger("catalogo")

VIGENCIA_S = 360
FRENO_TEL = (3, 600)          # solicitudes push por celular cada 10 min
FRENO_VENDEDORA = (30, 3600)  # pedidos por vendedora por hora
MAX_RENGLONES = 12
MAX_CANTIDAD = 20

PRODUCTOS_DEFECTO = [
    {"clave": "crema-noche", "nombre": "Crema de noche Rosa Mosqueta", "precio": 289, "categoria": "Cuidado"},
    {"clave": "perfume-lirio", "nombre": "Perfume Lirio 50 ml", "precio": 459, "categoria": "Fragancias"},
    {"clave": "labial-mate", "nombre": "Labial mate Coral", "precio": 129, "categoria": "Maquillaje"},
    {"clave": "set-brochas", "nombre": "Set de 6 brochas", "precio": 349, "categoria": "Maquillaje"},
    {"clave": "tenis-ligeros", "nombre": "Tenis ligeros Nube", "precio": 699, "categoria": "Calzado"},
    {"clave": "termo-acero", "nombre": "Termo de acero 750 ml", "precio": 219, "categoria": "Hogar"},
    {"clave": "toallas-algodon", "nombre": "Juego de toallas de algodón", "precio": 399, "categoria": "Hogar"},
    {"clave": "shampoo-romero", "nombre": "Shampoo de romero 400 ml", "precio": 149, "categoria": "Cuidado"},
]
PRODUCTO_PRUEBA = {"clave": "prueba-jurado", "nombre": "Prueba del jurado", "precio": 1, "categoria": "Prueba"}

VENDEDORAS_DEMO = [
    {"codigo": "V1027", "nombre": "Ana Torres", "comision": 25},
    {"codigo": "V2048", "nombre": "Lupita Ramírez", "comision": 30},
    {"codigo": "V3311", "nombre": "Rocío Méndez", "comision": 25},
]


# ----------------------------------------------------------------------------- configuracion

def _json_env(nombre, defecto):
    texto = config.get(nombre)
    if not texto:
        return defecto
    try:
        return json.loads(texto)
    except ValueError:
        log.warning("%s no es JSON valido; se usa el valor por defecto", nombre)
        return defecto


def prueba_jurado():
    return config.get("PRUEBA_JURADO") == "1"


def simulador_local():
    """Solo `python dev.py --simulador` (nunca en AWS): cobros simulados para probar la interfaz sin dinero."""
    return config.get("SIMULADOR_LOCAL") == "1" and config.modo() == "demo" and not config.get("TABLE_NAME")


def configurada():
    return config.modo() == "real" or simulador_local()


def empresa():
    return config.get("EMPRESA_NOMBRE", "Catálogo Primavera")


def campana():
    return config.get("CAMPANA", "Campaña 26 · Diciembre")


def productos():
    salida = []
    for p in _json_env("PRODUCTOS", PRODUCTOS_DEFECTO):
        try:
            salida.append({"clave": str(p["clave"])[:40], "nombre": str(p["nombre"])[:60], "precio": round(float(p["precio"]), 2),
                           "categoria": str(p.get("categoria") or "")[:30]})
        except (KeyError, TypeError, ValueError):
            continue
    salida = salida or list(PRODUCTOS_DEFECTO)
    if prueba_jurado():
        salida.append(dict(PRODUCTO_PRUEBA))
    return salida


def comision_defecto():
    try:
        return max(0.0, min(60.0, float(config.get("COMISION_DEFECTO", "25"))))
    except ValueError:
        return 25.0


def config_publica():
    return {"empresa": empresa(), "campana": campana(), "productos": productos(), "pruebaJurado": prueba_jurado(),
            "peyConfigurado": configurada(), "simulador": simulador_local(), "vigencia": VIGENCIA_S,
            "comisionDefecto": comision_defecto(), "ahora": util.ahora()}


def _ascii(texto):
    return unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode("ascii")


def _limpio(texto, maximo):
    if texto is None:
        return ""
    if not isinstance(texto, str):
        raise ValueError("Dato de texto no válido.")
    t = " ".join(texto.split())
    return "".join(ch for ch in t if ch.isprintable())[:maximo]


# ----------------------------------------------------------------------------- feed y alertas

def feed(tipo, texto, api=None, **extra):
    t = util.ahora()
    item = {"pk": "FEED", "sk": f"{t:012d}-{secrets.token_hex(3)}", "tipo": tipo, "texto": texto, "ts": t, "ttl": t + 3 * 86400}
    if api:
        item["api"] = api
    item.update({k: v for k, v in extra.items() if v is not None})
    util.db().put(item)


def eventos(limite=30, vendedora=None):
    filas = util.db().consultar("FEED")
    if vendedora:
        filas = [f for f in filas if f.get("vendedora") == vendedora]
    return [{k: v for k, v in e.items() if k not in ("pk", "sk", "ttl")} for e in reversed(filas[-limite:])]


def alerta(tipo, texto, **extra):
    t = util.ahora()
    item = {"pk": "ALERTAS", "sk": f"{t:012d}-{secrets.token_hex(3)}", "tipo": tipo, "texto": texto, "estado": "abierta",
            "creado": t, "ttl": t + 30 * 86400}
    item.update({k: v for k, v in extra.items() if v is not None})
    util.db().put(item)


def alertas():
    return [{**{k: v for k, v in a.items() if k not in ("pk", "ttl")}, "id": a["sk"]} for a in reversed(util.db().consultar("ALERTAS"))]


def atender_alerta(aid, accion):
    if accion != "devuelto":
        raise ValueError("Acción no válida.")
    r = util.db().actualizar_si("ALERTAS", str(aid)[:40], {"estado": "devuelta", "resuelta": util.ahora()}, {"estado": "abierta"})
    if r is None:
        if util.db().get("ALERTAS", str(aid)[:40]):
            raise HttpError(409, "Esa alerta ya se atendió.")
        raise HttpError(404, "No encontramos esa alerta.")
    feed("devuelto", f"Se registró la devolución de {util.pesos_txt(r.get('monto') or 0)}.")
    return {**{k: v for k, v in r.items() if k not in ("pk", "ttl")}, "id": aid}


# ----------------------------------------------------------------------------- vendedoras

def _codigo_valido(codigo):
    return isinstance(codigo, str) and 2 <= len(codigo) <= 12 and codigo.isascii() and codigo.isalnum()


def vendedora(codigo):
    if not _codigo_valido(codigo):
        return None
    return util.db().get(f"VEND#{codigo.upper()}", "V")


def exigir_vendedora(codigo):
    v = vendedora(codigo)
    if not v or not v.get("activa", True):
        raise HttpError(404, "No encontramos a esa vendedora.")
    return v


def vendedoras():
    return [v for v in (util.db().get(f"VEND#{x['sk']}", "V") for x in util.db().consultar("VENDS")) if v]


def alta_vendedora(nombre, comision=None, codigo=None):
    nombre = _limpio(nombre, 40)
    if len(nombre) < 2:
        raise ValueError("Escribe el nombre de la vendedora.")
    if comision is None or comision == "":
        comision = comision_defecto()
    if isinstance(comision, bool):
        raise ValueError("La comisión va de 0% a 60%.")
    try:
        comision = round(float(comision), 2)
    except (TypeError, ValueError):
        raise ValueError("La comisión va de 0% a 60%.") from None
    if not 0 <= comision <= 60:
        raise ValueError("La comisión va de 0% a 60%.")
    for _ in range(5):
        cod = (codigo or f"V{secrets.randbelow(9000) + 1000}").upper()
        v = {"pk": f"VEND#{cod}", "sk": "V", "codigo": cod, "nombre": nombre, "comision": comision, "activa": True,
             "creado": util.ahora()}
        if util.db().put_si_no_existe(v):
            util.db().put({"pk": "VENDS", "sk": cod})
            util.db().put_si_no_existe({"pk": f"SALDO#{cod}", "sk": "S", "ganada": 0, "pagada": 0})
            return v
        if codigo:
            raise HttpError(409, "Ya existe una vendedora con ese código.")
    raise HttpError(503, "No se pudo asignar un código. Intenta otra vez.")


def semilla():
    """Vendedoras de ejemplo (datos ficticios) para la demo del jurado. No crea pedidos ni cobros."""
    if util.db().get("SEMILLA", "V") or not (prueba_jurado() or simulador_local()):
        return False
    for v in VENDEDORAS_DEMO:
        if not vendedora(v["codigo"]):
            alta_vendedora(v["nombre"], v["comision"], v["codigo"])
    util.db().put({"pk": "SEMILLA", "sk": "V", "t": util.ahora()})
    return True


def llave_vendedora(codigo):
    mac = hmac.new(util.secreto_servidor().encode(), f"vendedora|{codigo.upper()}".encode(), hashlib.sha256).hexdigest()
    return mac[:20]


def llave_valida(codigo, k):
    return isinstance(k, str) and k.isascii() and len(k) <= 64 and hmac.compare_digest(k, llave_vendedora(codigo))


def saldo(codigo):
    s = util.db().get(f"SALDO#{codigo}", "S") or {"ganada": 0, "pagada": 0}
    g, p = int(s.get("ganada", 0)), int(s.get("pagada", 0))
    return {"ganada": g / 100, "pagada": p / 100, "porPagar": (g - p) / 100}


def _sumar_saldo(codigo, campo, centavos):
    pk = f"SALDO#{codigo}"
    util.db().put_si_no_existe({"pk": pk, "sk": "S", "ganada": 0, "pagada": 0})
    for _ in range(20):
        s = util.db().get(pk, "S")
        actual = int(s.get(campo, 0))
        if util.db().actualizar_si(pk, "S", {campo: actual + int(centavos)}, {campo: actual}) is not None:
            return
    raise HttpError(503, "No se pudo actualizar el saldo. Intenta otra vez.")


# ----------------------------------------------------------------------------- pedidos

def pedido(pid):
    if not isinstance(pid, str) or not pid.isascii() or not pid.isalnum() or len(pid) > 20:
        return None
    return util.db().get(f"PED#{pid}", "P")


def _renglones(items):
    if not isinstance(items, list) or not items:
        raise ValueError("Agrega al menos un producto al pedido.")
    if len(items) > MAX_RENGLONES:
        raise ValueError(f"Máximo {MAX_RENGLONES} productos distintos por pedido.")
    catalogo = {p["clave"]: p for p in productos()}
    salida = {}
    for it in items:
        if not isinstance(it, dict):
            raise ValueError("Producto no válido.")
        p = catalogo.get(it.get("clave")) if isinstance(it.get("clave"), str) else None
        if not p:
            raise ValueError("Ese producto no está en la campaña.")
        cant = it.get("cantidad", 1)
        if isinstance(cant, bool) or not isinstance(cant, int) or not 1 <= cant <= MAX_CANTIDAD:
            raise ValueError(f"La cantidad va de 1 a {MAX_CANTIDAD}.")
        r = salida.setdefault(p["clave"], {"clave": p["clave"], "nombre": p["nombre"], "precio": p["precio"], "cantidad": 0})
        r["cantidad"] = min(MAX_CANTIDAD, r["cantidad"] + cant)
    return list(salida.values())


def crear_pedido(codigo, clienta, telefono, items, metodo="push"):
    v = exigir_vendedora(codigo)
    if not configurada():
        raise HttpError(503, "La empresa todavía no tiene configurada su API key de pey: no se puede cobrar.")
    clienta = _limpio(clienta, 40)
    if len(clienta) < 2:
        raise ValueError("Escribe el nombre de tu clienta.")
    renglones = _renglones(items)
    total = round(sum(r["precio"] * r["cantidad"] for r in renglones), 2)
    if not 0 < total <= 50_000:
        raise ValueError("El total del pedido va de $1 a $50,000.")
    tel = util.celular_10(telefono) if telefono not in (None, "") else ""
    if tel and len(tel) != 10:
        raise ValueError("El celular de la clienta debe tener 10 dígitos.")
    if metodo == "push" and not tel:
        raise ValueError("Para mandarle la solicitud a su banco escribe el celular de tu clienta.")
    if metodo not in ("push", "enlace"):
        raise ValueError("El cobro se manda a su celular (push) o por enlace.")
    if not util.freno(f"VEND#{v['codigo']}", *FRENO_VENDEDORA):
        raise HttpError(429, "Llevas muchos pedidos en esta hora. Espera unos minutos.")
    t = util.ahora()
    pid = util.nuevo_id(5)
    pct = float(v["comision"])
    comision = round(total * pct / 100, 2)
    p = {"pk": f"PED#{pid}", "sk": "P", "id": pid, "vendedora": v["codigo"], "vendedoraNombre": v["nombre"],
         "clienta": clienta, "tel": tel, "renglones": renglones, "total": total, "comisionPct": pct, "comision": comision,
         "estado": "por_cobrar", "llave": secrets.token_urlsafe(12), "cobros": [], "cv": 0, "creado": t, "fecha": util.fecha_de(t),
         "ttl": t + 180 * 86400}
    util.db().put(p)
    util.db().put({"pk": f"VPED#{v['codigo']}", "sk": f"{t:012d}-{pid}", "pedido": pid, "ttl": t + 180 * 86400})
    util.db().put({"pk": f"DIA#{p['fecha']}", "sk": f"{t:012d}-{pid}", "pedido": pid, "ttl": t + 180 * 86400})
    feed("pedido", f"{v['nombre']} armó el pedido de {clienta}: {util.pesos_txt(total)} "
                   f"(su comisión al cobrarse: {util.pesos_txt(comision)}, {pct:g}%).", vendedora=v["codigo"], pedido=pid)
    aviso = None
    if metodo == "push":
        try:
            cobrar(pid, "push", tel, "vendedora")
        except HttpError as e:  # el pedido queda listo para reintentar o mandar por enlace
            aviso = e.mensaje + " El pedido quedó guardado: reintenta o mándale el enlace."
    return util.db().get(f"PED#{pid}", "P"), aviso


def _cobro_vigente(p, metodo):
    for cid in reversed(p.get("cobros") or []):
        c = cobros.refrescar(cid)
        if c and c["metodo"] == metodo and c["estado"] == "pendiente":
            return c
    return None


def cobrar(pid, metodo, telefono=None, quien="clienta"):
    """Crea (o reutiliza) el cobro CoDi del pedido. push: al celular; qr: para pagar desde otra pantalla."""
    p = pedido(pid)
    if not p:
        raise HttpError(404, "No encontramos ese pedido.")
    if not configurada():
        raise HttpError(503, "La empresa todavía no tiene configurada su API key de pey: no se puede cobrar.")
    refrescar_pedido(p)
    p = pedido(pid)
    if p["estado"] == "pagado":
        raise HttpError(409, "Este pedido ya está pagado.")
    if p["estado"] == "cancelado":
        raise HttpError(409, "Este pedido se canceló. Pide a tu vendedora uno nuevo.")
    if metodo not in ("push", "qr"):
        raise ValueError("Elige pagar con una solicitud a tu celular o con QR.")
    vigente = _cobro_vigente(p, metodo)
    tel = ""
    if metodo == "push":
        tel = util.celular_10(telefono) if telefono not in (None, "") else p.get("tel", "")
        if len(tel) != 10:
            raise ValueError("Escribe un celular de 10 dígitos (el de la app del banco).")
        if vigente and vigente.get("telefono") == tel:
            return vigente
        if not util.freno(f"TEL#{tel}", *FRENO_TEL):
            raise HttpError(429, "Ya mandamos varias solicitudes a ese celular. Revisa la app del banco o paga con QR.")
    elif vigente:
        return vigente
    concepto = _ascii(f"{empresa()} pedido {pid}")[:40]
    try:
        c = cobros.crear(ref=f"pedido-{pid}", monto=p["total"], concepto=concepto, metodo=metodo, telefono=tel,
                         vigencia=VIGENCIA_S, tipo="pedido", meta={"pedido": pid, "vendedora": p["vendedora"]},
                         datos={"pedido": pid, "vendedora": p["vendedora"]})
    except pey.PeyError as e:
        log.warning("pey rechazo el cobro del pedido %s: %s (%s)", pid, e, e.request_id)
        if e.status == 429:
            raise HttpError(503, "El servicio de pagos está saturado. Intenta en unos segundos.") from None
        if e.status and 400 <= e.status < 500:
            raise HttpError(400, "El banco no aceptó la solicitud. Revisa el número o paga con QR.") from None
        raise HttpError(502, "No pudimos contactar al servicio de pagos. Inténtalo de nuevo.") from None
    for _ in range(20):  # version optimista: las condiciones con lista significan "uno de", no igualdad
        actual = pedido(pid)
        cv = int(actual.get("cv", 0))
        if util.db().actualizar_si(f"PED#{pid}", "P", {"cobros": (actual.get("cobros") or []) + [c["id"]], "cv": cv + 1},
                                   {"cv": cv}) is not None:
            break
    if metodo == "push":
        api = {"metodo": "POST", "ruta": "/codi/pn", "cuerpo": {"amount": p["total"], "phoneNumber": "••••••" + tel[-4:],
               "concept": concepto, "numRef": c["numRef"], "expiration": VIGENCIA_S,
               "metadata": {"cobroId": c["id"], "pedido": pid, "vendedora": p["vendedora"]}},
               "respuesta": {"transactionId": c.get("transactionId"), "codiId": c.get("codiId")}}
        texto = f"Solicitud de cobro CoDi por {util.pesos_txt(p['total'])} al celular ••{tel[-4:]} de {p['clienta']} (pedido de {p['vendedoraNombre']})"
    else:
        api = {"metodo": "POST", "ruta": "/codi/qr", "cuerpo": {"amount": p["total"], "concept": concepto, "numRef": c["numRef"],
               "expiration": VIGENCIA_S, "generateImage": True, "metadata": {"cobroId": c["id"], "pedido": pid}},
               "respuesta": {"id": c.get("codiQrId")}}
        texto = f"QR CoDi por {util.pesos_txt(p['total'])} para {p['clienta']} (pedido de {p['vendedoraNombre']})"
    feed("cobro", texto, api=api, vendedora=p["vendedora"], pedido=pid, monto=p["total"], quien=quien)
    return c


def refrescar_pedido(p):
    """Consulta a pey los cobros pendientes del pedido (respaldo del webhook)."""
    if p and p["estado"] == "por_cobrar":
        for cid in p.get("cobros") or []:
            cobros.refrescar(cid)
    return pedido(p["id"]) if p else None


def cancelar_pedido(codigo, pid):
    p = pedido(pid)
    if not p or p["vendedora"] != codigo:
        raise HttpError(404, "No encontramos ese pedido.")
    if util.db().actualizar_si(f"PED#{pid}", "P", {"estado": "cancelado", "cancelado": util.ahora()}, {"estado": "por_cobrar"}) is None:
        raise HttpError(409, "Ese pedido ya está pagado." if pedido(pid)["estado"] == "pagado" else "Ese pedido ya no se puede cancelar.")
    # Los cobros NO se cancelan en el nucleo: una solicitud push ya enviada no se puede retirar y, si la clienta la
    # paga, el pago debe registrarse (el pedido revive como pagado y la comision se gana).
    feed("cancelado", f"{p['vendedoraNombre']} canceló el pedido de {p['clienta']} ({util.pesos_txt(p['total'])}).",
         vendedora=codigo, pedido=pid)
    return pedido(pid)


@cobros.al_pagar
def _al_pagar(c):
    if c.get("tipo") != "pedido":
        return
    pid = (c.get("datos") or {}).get("pedido")
    p = pedido(pid)
    if not p:
        alerta("sin_pedido", f"Llegó un pago de {util.pesos_txt(c['monto'])} sin pedido (clave {c.get('rastreo') or '-'}).",
               monto=c["monto"])
        return
    t = util.ahora()
    via = {"webhook": {"metodo": "WEBHOOK", "ruta": "POST /webhooks/pey",
                       "evento": "codi.pn.payment_received" if c["metodo"] == "push" else "codi.qr.payment_received",
                       "nota": "Firma Standard Webhooks verificada; webhook-id deduplicado."},
           "consulta": {"metodo": "GET", "ruta": f"/transaction/{c.get('transactionId') or '{id}'}" if c["metodo"] == "push"
                        else f"/transaction/codi/qr/{c.get('codiQrId') or '{id}'}", "respuesta": {"status": "PAID"},
                        "nota": "Consulta de respaldo con la API key."}}.get(c.get("confirmadoPor"))
    cambios = {"estado": "pagado", "pagadoEn": int(c.get("pagado") or t), "rastreo": c.get("rastreo") or "",
               "cobroPagado": c["id"], "metodoPago": c["metodo"], "confirmadoPor": c.get("confirmadoPor") or "",
               "tiempoPago": max(0, int(c.get("pagado") or t) - int(p["creado"]))}
    # Un pedido cancelado tambien se acepta: el dinero ya llego y la comision se gano.
    r = util.db().actualizar_si(f"PED#{pid}", "P", cambios, {"estado": ["por_cobrar", "cancelado"]})
    if r is None:
        # Segundo pago del mismo pedido (p. ej. pago el push y tambien el QR): no se cobra comision dos veces.
        if util.db().put_si_no_existe({"pk": f"DUP#{c['id']}", "sk": "X", "ttl": t + 30 * 86400}):
            alerta("duplicado", f"Pago repetido de {util.pesos_txt(c['monto'])} del pedido de {p['clienta']} "
                                f"(vendedora {p['vendedoraNombre']}, clave {c.get('rastreo') or '-'}). Devuélvelo.",
                   monto=c["monto"], pedido=pid, vendedora=p["vendedora"])
            feed("duplicado", f"Pago repetido de {util.pesos_txt(c['monto'])} en el pedido de {p['clienta']}: "
                              "no genera otra comisión; quedó por devolver.", api=via, vendedora=p["vendedora"], pedido=pid)
        return
    cent = util.a_centavos(p["comision"])
    if util.db().put_si_no_existe({"pk": f"MOV#{p['vendedora']}", "sk": f"{t:012d}-c-{pid}", "tipo": "comision", "pedido": pid,
                                   "monto": p["comision"], "clienta": p["clienta"], "total": p["total"], "ts": t}):
        _sumar_saldo(p["vendedora"], "ganada", cent)
    feed("pago", f"{p['clienta']} pagó {util.pesos_txt(p['total'])}: el dinero llegó a la cuenta de {empresa()} "
                 f"y {p['vendedoraNombre']} ganó {util.pesos_txt(p['comision'])} de comisión "
                 f"(clave {c.get('rastreo') or '-'}, {cambios['tiempoPago']} s).",
         api=via, vendedora=p["vendedora"], pedido=pid, monto=p["total"], comision=p["comision"])


def pago_repetido(c, transaction_id, monto, rastreo=None):
    """Un QR CoDi se puede pagar dos veces mientras no vence: el segundo pago no da otra comision."""
    p = pedido((c.get("datos") or {}).get("pedido"))
    if not util.db().put_si_no_existe({"pk": f"DUP#{transaction_id}", "sk": "X", "ttl": util.ahora() + 30 * 86400}):
        return False
    alerta("duplicado", f"Pago repetido de {util.pesos_txt(monto)} del pedido de {p['clienta'] if p else '?'} "
                        f"(clave {rastreo or '-'}): el pedido ya estaba pagado. Devuélvelo.",
           monto=monto, pedido=p["id"] if p else None, vendedora=p["vendedora"] if p else None)
    feed("duplicado", f"Pago repetido de {util.pesos_txt(monto)}: no genera otra comisión; quedó por devolver.",
         vendedora=p["vendedora"] if p else None, monto=monto)
    return True


# ----------------------------------------------------------------------------- cortes (pago de comisiones)

def registrar_corte(codigo, referencia):
    v = exigir_vendedora(codigo)
    referencia = _limpio(referencia, 40)
    if len(referencia) < 3:
        raise ValueError("Escribe la referencia del pago (p. ej. la clave de rastreo del SPEI).")
    s = saldo(v["codigo"])
    cent = util.a_centavos(s["porPagar"])
    if cent <= 0:
        raise HttpError(409, "Esta vendedora no tiene comisiones por pagar.")
    t = util.ahora()
    pk = f"SALDO#{v['codigo']}"
    reg = util.db().get(pk, "S")
    pagada = int(reg.get("pagada", 0))
    if util.db().actualizar_si(pk, "S", {"pagada": pagada + cent}, {"pagada": pagada}) is None:
        raise HttpError(409, "El saldo cambió mientras registrabas el pago. Vuelve a intentarlo.")
    util.db().put({"pk": f"MOV#{v['codigo']}", "sk": f"{t:012d}-p-{secrets.token_hex(3)}", "tipo": "corte", "monto": cent / 100,
                   "referencia": referencia, "ts": t})
    feed("corte", f"{empresa()} pagó {util.pesos_txt(cent / 100)} de comisiones a {v['nombre']} (ref. {referencia}).",
         vendedora=v["codigo"], monto=cent / 100)
    return saldo(v["codigo"])


# ----------------------------------------------------------------------------- vistas

def _cobro_publico(cid):
    c = cobros.obtener(cid)
    return cobros.publico(c) if c else None


def pedido_publico(p, para="clienta"):
    if not p:
        return None
    activos = []
    for cid in p.get("cobros") or []:
        c = _cobro_publico(cid)
        if c and c["estado"] == "pendiente" and c["vence"] > util.ahora():
            if para != "clienta":  # la imagen del QR solo la necesita la pagina de pago
                c = {k: v for k, v in c.items() if k not in ("qrImagen", "qrString")}
            activos.append(c)
    salida = {"id": p["id"], "vendedora": p["vendedoraNombre"], "clienta": p["clienta"], "renglones": p["renglones"],
              "total": p["total"], "estado": p["estado"], "creado": p["creado"], "pagadoEn": p.get("pagadoEn"),
              "rastreo": p.get("rastreo"), "tiempoPago": p.get("tiempoPago"), "metodoPago": p.get("metodoPago"),
              "tel4": (p.get("tel") or "")[-4:], "cobrosActivos": activos, "empresa": empresa(), "ahora": util.ahora()}
    if para == "vendedora":
        salida.update({"comision": p["comision"], "comisionPct": p["comisionPct"], "llave": p["llave"],
                       "confirmadoPor": p.get("confirmadoPor")})
    return salida


def vista_vendedora(codigo):
    v = exigir_vendedora(codigo)
    filas = util.db().consultar(f"VPED#{v['codigo']}")[-40:]
    ps = [p for p in (pedido(f["pedido"]) for f in reversed(filas)) if p]
    for p in ps:
        if p["estado"] == "por_cobrar" and util.ahora() - p["creado"] < 3600:
            refrescar_pedido(p)
    ps = [pedido(p["id"]) for p in ps]
    hoy = util.hoy()
    pagados_hoy = [p for p in ps if p["estado"] == "pagado" and util.fecha_de(p.get("pagadoEn") or 0) == hoy]
    movs = list(reversed(util.db().consultar(f"MOV#{v['codigo']}")[-20:]))
    return {"vendedora": {"codigo": v["codigo"], "nombre": v["nombre"], "comision": v["comision"]},
            "saldo": saldo(v["codigo"]), "empresa": empresa(), "campana": campana(),
            "hoy": {"cobrado": round(sum(p["total"] for p in pagados_hoy), 2),
                    "comision": round(sum(p["comision"] for p in pagados_hoy), 2), "pedidos": len(pagados_hoy)},
            "pedidos": [pedido_publico(p, "vendedora") for p in ps],
            "movimientos": [{k: x[k] for k in ("tipo", "monto", "ts", "pedido", "clienta", "referencia", "total") if k in x} for x in movs],
            "ahora": util.ahora()}


def resumen_empresa(fecha=None):
    fecha = fecha or util.hoy()
    ps = [p for p in (pedido(f["pedido"]) for f in util.db().consultar(f"DIA#{fecha}")) if p]
    pagados = [p for p in ps if p["estado"] == "pagado"]
    por_v = []
    for v in vendedoras():
        mios = [p for p in pagados if p["vendedora"] == v["codigo"]]
        por_v.append({"codigo": v["codigo"], "nombre": v["nombre"], "comision": v["comision"], "pedidos": len(mios),
                      "cobrado": round(sum(p["total"] for p in mios), 2),
                      "comisionHoy": round(sum(p["comision"] for p in mios), 2), "saldo": saldo(v["codigo"])})
    tiempos = [p["tiempoPago"] for p in pagados if p.get("tiempoPago") is not None]
    cobrado = round(sum(p["total"] for p in pagados), 2)
    comisiones = round(sum(p["comision"] for p in pagados), 2)
    return {"fecha": fecha, "empresa": empresa(), "campana": campana(), "peyConfigurado": configurada(),
            "cobrado": cobrado, "comisiones": comisiones, "neto": round(cobrado - comisiones, 2), "pagos": len(pagados),
            "porCobrar": sum(1 for p in ps if p["estado"] == "por_cobrar"),
            "porPagarComisiones": round(sum(x["saldo"]["porPagar"] for x in por_v), 2),
            "tiempoPromedio": round(sum(tiempos) / len(tiempos)) if tiempos else None,
            "vendedoras": por_v,
            "pedidos": [{**pedido_publico(p, "empresa"), "vendedoraCodigo": p["vendedora"], "comision": p["comision"]}
                        for p in sorted(ps, key=lambda x: -x["creado"])[:40]],
            "alertas": [a for a in alertas() if a["estado"] == "abierta"][:20], "feed": eventos(30), "ahora": util.ahora()}
