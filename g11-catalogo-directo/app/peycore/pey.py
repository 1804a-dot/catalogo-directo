"""Cliente minimo de la API de pey (https://docs.pey.mx). Solo biblioteca estandar.

Endpoints usados:
  POST /codi/pn            solicitud de pago push al celular (la principal)
  POST /codi/qr            QR CoDi (respaldo)
  POST /payment-link/create link de pago alojado (CoDi + tarjeta)
  GET  /transaction/{id}   estado de una transaccion (push)
  GET  /transaction/codi/qr/{id}  transacciones de un QR
  GET  /payment-link/{id}  estado de un link
"""

import json
import urllib.error
import urllib.request

from . import config

BASE = "https://api.pey.mx"
TIMEOUT = 15


class PeyError(Exception):
    def __init__(self, mensaje, status=None, tipo=None, request_id=None):
        super().__init__(mensaje)
        self.status = status
        self.tipo = tipo
        self.request_id = request_id


def _solicitud(metodo, ruta, cuerpo=None):
    clave = config.pey_api_key()
    if not clave:
        raise PeyError("Sin PEY_API_KEY: modo demo", status=0, tipo="DEMO")
    datos = json.dumps(cuerpo).encode("utf-8") if cuerpo is not None else None
    req = urllib.request.Request(
        BASE + ruta,
        data=datos,
        method=metodo,
        headers={
            "Authorization": f"Bearer {clave}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "peycore/1.0",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            texto = r.read().decode("utf-8")
            return json.loads(texto) if texto else {}
    except urllib.error.HTTPError as e:
        texto = e.read().decode("utf-8", "replace")
        try:
            err = json.loads(texto).get("error", {})
        except ValueError:
            err = {}
        raise PeyError(
            err.get("message") or f"pey respondio {e.code}",
            status=e.code,
            tipo=err.get("type"),
            request_id=err.get("requestId"),
        ) from None
    except urllib.error.URLError as e:
        raise PeyError(f"No se pudo contactar a pey: {e.reason}", status=503, tipo="RED") from None


def _metadata(meta):
    # pey solo acepta escalares; regresan siempre como string. Maximo 50 pares.
    salida = {}
    for k, v in list((meta or {}).items())[:50]:
        if v is None:
            continue
        salida[str(k)[:40]] = str(v)[:500]
    return salida


def _base(monto, concepto, num_ref, vigencia, metadata):
    cuerpo = {
        "amount": round(float(monto), 2),
        "concept": (concepto or "Pago")[:40],
        "numRef": str(num_ref)[:7] if num_ref else "0",
        "metadata": _metadata(metadata),
    }
    if vigencia:
        cuerpo["expiration"] = max(int(vigencia), 360)
    cuenta = config.get("PEY_BANK_ACCOUNT_ID")
    if cuenta:
        cuerpo["bankAccountId"] = cuenta
    return cuerpo


def crear_push(monto, telefono, concepto, num_ref=None, vigencia=360, metadata=None):
    """Devuelve {'transactionId', 'codiId'}. telefono: 10 digitos."""
    cuerpo = _base(monto, concepto, num_ref, vigencia, metadata)
    cuerpo["phoneNumber"] = telefono
    return _solicitud("POST", "/codi/pn", cuerpo)


def crear_qr(monto, concepto, num_ref=None, vigencia=0, metadata=None, imagen=True):
    """Devuelve {'id' (IDC), 'qrString', 'qrImage' (PNG base64 o None)}. vigencia 0 = sin vencimiento."""
    cuerpo = _base(monto, concepto, num_ref, None, metadata)
    cuerpo["expiration"] = 0 if not vigencia else max(int(vigencia), 360)
    if imagen:
        cuerpo["generateImage"] = True
    return _solicitud("POST", "/codi/qr", cuerpo)


def crear_link(monto, success_url, back_url, referencia=None, metadata=None, propina=False):
    cuerpo = {
        "amount": round(float(monto), 2),
        "successUrl": success_url,
        "backUrl": back_url,
        "hasTip": bool(propina),
        "metadata": _metadata(metadata),
    }
    if referencia:
        cuerpo["clientReferenceId"] = str(referencia)[:255]
    return _solicitud("POST", "/payment-link/create", cuerpo)


def transaccion(transaction_id):
    return _solicitud("GET", f"/transaction/{transaction_id}")


def transacciones_qr(qr_id):
    return _solicitud("GET", f"/transaction/codi/qr/{qr_id}")


def link(link_id):
    return _solicitud("GET", f"/payment-link/{link_id}")
