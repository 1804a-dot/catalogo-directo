"""Utilidades de Carga Lista: tiempo, almacen, celulares, frenos y textos."""

import secrets
import time
from datetime import datetime, timedelta, timezone

from peycore import almacen, config

ZONA = timezone(timedelta(hours=-6))  # Ciudad de Mexico (sin horario de verano desde 2022)


def ahora():
    return int(time.time())


def db():
    return almacen.obtener()


def nuevo_id(n=5):
    return secrets.token_hex(n)


def fecha_de(ts):
    return datetime.fromtimestamp(int(ts), ZONA).strftime("%Y-%m-%d")


def hoy():
    return fecha_de(ahora())


def hora_txt(ts):
    return datetime.fromtimestamp(int(ts), ZONA).strftime("%H:%M")


def solo_digitos(texto):
    return "".join(ch for ch in str(texto or "") if ch in "0123456789")


def celular_10(valor):
    """Los 10 digitos del celular. Quita la lada +52 o +52 1; cualquier otro largo se deja igual para que la
    validacion lo rechace (nunca se recorta a "los ultimos 10": seria otro numero)."""
    d = solo_digitos(valor)
    if len(d) == 12 and d.startswith("52"):
        return d[2:]
    if len(d) == 13 and d.startswith("521"):
        return d[3:]
    return d


def pesos_txt(monto):
    return f"${float(monto):,.2f}"


def a_centavos(monto):
    return int(round(float(monto) * 100))


def freno(clave, limite, ventana_s):
    """Ventana fija con escritura condicional. True si todavia hay cupo (y lo consume)."""
    t = ahora()
    bloque = t - t % ventana_s
    pk = f"FRENO#{clave}"
    if db().put_si_no_existe({"pk": pk, "sk": str(bloque), "n": 1, "ttl": bloque + ventana_s + 60}):
        return True
    for _ in range(5):
        reg = db().get(pk, str(bloque)) or {"n": 0}
        n = int(reg.get("n", 0))
        if n >= limite:
            return False
        if db().actualizar_si(pk, str(bloque), {"n": n + 1}, {"n": n}) is not None:
            return True
    return False


def param(nombre):
    """Valor local (variable NOMBRE) o, en AWS, el parametro SSM cuyo nombre viene en NOMBRE_PARAM."""
    valor = config.get(nombre)
    if valor:
        return valor
    ruta = config.get(nombre + "_PARAM")
    return config._desde_ssm(ruta) if ruta else ""


def secreto_servidor():
    """Secreto para firmar enlaces (controlador de la bomba). Se genera una vez y se guarda en la tabla."""
    s = param("SECRETO_SERVIDOR")
    if s:
        return s
    reg = db().get("CONFIG", "SECRETO")
    if not reg:
        db().put_si_no_existe({"pk": "CONFIG", "sk": "SECRETO", "valor": secrets.token_urlsafe(32)})
        reg = db().get("CONFIG", "SECRETO")
    return reg["valor"]