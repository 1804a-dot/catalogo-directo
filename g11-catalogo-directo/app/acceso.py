"""Acceso del panel de la empresa (PIN -> sesion firmada sin estado) y de cada vendedora (enlace con llave HMAC).

- PIN: variable PIN_EMPRESA (local) o parametro SSM (PIN_EMPRESA_PARAM). Si no hay PIN propio, en el simulador local y
  en la demo del jurado (PRUEBA_JURADO=1) se usa el PIN de prueba 2580, que la pantalla de entrada muestra. Una empresa
  real configura el suyo con infra/configurar-catalogo.sh y el de prueba deja de existir.
- Vendedora: /v/<codigo>?k=<llave>. La llave es un HMAC del codigo con el secreto del servidor; la da el panel.
"""

import base64
import hashlib
import hmac
import time

from peycore.http import HttpError

import catalogo
import util

DURACION_S = 12 * 3600
MAX_INTENTOS = 8
VENTANA_S = 600
PIN_PRUEBA = "2580"


def _pin_prueba_activo():
    return catalogo.simulador_local() or catalogo.prueba_jurado()


def pin_configurado():
    return util.param("PIN_EMPRESA") or (PIN_PRUEBA if _pin_prueba_activo() else "")


def pin_visible():
    return PIN_PRUEBA if _pin_prueba_activo() and not util.param("PIN_EMPRESA") else None


def _firma(clave, texto):
    mac = hmac.new(clave, texto.encode("utf-8"), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(mac).decode().rstrip("=")


def _clave_sesion(pin):
    return hashlib.sha256(("catalogo-sesion|" + pin + "|" + util.secreto_servidor()).encode("utf-8")).digest()


def emitir_token(pin, ahora=None):
    exp = int(ahora or time.time()) + DURACION_S
    return f"{exp}.{_firma(_clave_sesion(pin), str(exp))}"


def token_valido(token, ahora=None):
    pin = pin_configurado()
    if not pin or not isinstance(token, str) or "." not in token or len(token) > 200 or not token.isascii():
        return False
    exp, firma = token.split(".", 1)
    if not exp.isdigit() or len(exp) > 12 or int(exp) < (ahora or time.time()):
        return False
    return hmac.compare_digest(firma, _firma(_clave_sesion(pin), exp))


def iniciar_sesion(pin, ip=""):
    esperado = pin_configurado()
    if not esperado:
        raise HttpError(503, "El panel aún no tiene un PIN configurado (infra/configurar-catalogo.sh).")
    db = util.db()
    llave = f"INTENTOS#{ip or 'local'}"
    ahora = int(time.time())
    reg = db.get(llave, "N") or {"n": 0}
    vigente = int(reg.get("ttl") or 0) > ahora
    if vigente and int(reg.get("n", 0)) >= MAX_INTENTOS:
        minutos = max(1, -(-(int(reg.get("ttl") or 0) - ahora) // 60))
        raise HttpError(429, f"Demasiados intentos. Espera {minutos} min y vuelve a probar.")
    if not isinstance(pin, (str, int)) or isinstance(pin, bool) or not hmac.compare_digest(str(pin).encode(), esperado.encode()):
        n = (int(reg.get("n", 0)) if vigente else 0) + 1
        db.put({"pk": llave, "sk": "N", "n": n, "ttl": ahora + VENTANA_S})
        restan = MAX_INTENTOS - n
        if restan <= 0:
            raise HttpError(429, f"PIN incorrecto. Por seguridad, espera {max(1, VENTANA_S // 60)} min antes de volver a probar.")
        aviso = "" if restan > 3 else (" Te queda 1 intento." if restan == 1 else f" Te quedan {restan} intentos.")
        raise HttpError(401, "PIN incorrecto." + aviso)
    db.borrar(llave, "N")
    return emitir_token(esperado)


def _bearer(req):
    cab = req.headers.get("authorization", "")
    return cab[7:].strip() if cab.lower().startswith("bearer ") else ""


def exigir_empresa(req):
    if not token_valido(_bearer(req)):
        raise HttpError(401, "Inicia sesión en el panel para continuar.")


def exigir_vendedora(req, codigo):
    """Llave del enlace (header X-Llave o ?k=) o la sesion de la empresa."""
    v = catalogo.exigir_vendedora(codigo)
    k = req.headers.get("x-llave") or req.query.get("k") or ""
    if catalogo.llave_valida(v["codigo"], k) or token_valido(_bearer(req)):
        return v
    raise HttpError(401, "Este enlace no es válido. Pide a tu empresa tu enlace personal.")
