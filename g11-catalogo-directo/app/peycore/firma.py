"""Verificacion de webhooks firmados con Standard Webhooks (https://www.standardwebhooks.com/).

Firma = base64(HMAC-SHA256(secreto, f"{webhook-id}.{webhook-timestamp}.{cuerpo_crudo}")).
El secreto viene como "whsec_<base64>". El header webhook-signature trae una o varias firmas
separadas por espacio, cada una como "v1,<base64>".
"""

import base64
import hashlib
import hmac
import time

TOLERANCIA_S = 300


def _clave(secreto):
    s = secreto[len("whsec_"):] if secreto.startswith("whsec_") else secreto
    return base64.b64decode(s)


def firmar(secreto, webhook_id, timestamp, cuerpo):
    """Genera el header webhook-signature (util para pruebas)."""
    mac = hmac.new(_clave(secreto), f"{webhook_id}.{timestamp}.{cuerpo}".encode("utf-8"), hashlib.sha256)
    return "v1," + base64.b64encode(mac.digest()).decode("ascii")


def verificar(secreto, headers, cuerpo, ahora=None):
    """True si la firma es valida y reciente. headers: dict con claves en minusculas."""
    if not secreto:
        return False
    wid = headers.get("webhook-id")
    ts = headers.get("webhook-timestamp")
    firmas = headers.get("webhook-signature")
    if not wid or not ts or not firmas:
        return False
    try:
        ts_num = int(ts)
    except ValueError:
        return False
    ahora = time.time() if ahora is None else ahora
    if abs(ahora - ts_num) > TOLERANCIA_S:
        return False
    esperada = firmar(secreto, wid, ts, cuerpo).split(",", 1)[1]
    for f in firmas.split(" "):
        partes = f.split(",", 1)
        if len(partes) == 2 and partes[0] == "v1" and hmac.compare_digest(partes[1], esperada):
            return True
    return False
