"""Configuracion por variables de entorno.

Local: se leen de un archivo .env (el del proyecto o, si no existe, el de la raiz del repo).
AWS: la API key de pey NO va en variables de entorno en texto plano; se guarda en SSM Parameter
Store (SecureString) y la Lambda la lee al arrancar con el nombre de PEY_API_KEY_PARAM.
"""

import os
from pathlib import Path

_cache = {}


def cargar_env(*rutas):
    """Carga pares CLAVE=valor de los archivos indicados sin pisar variables ya definidas."""
    for ruta in rutas:
        p = Path(ruta)
        if not p.is_file():
            continue
        for linea in p.read_text(encoding="utf-8").splitlines():
            linea = linea.strip()
            if not linea or linea.startswith("#") or "=" not in linea:
                continue
            clave, valor = linea.split("=", 1)
            clave = clave.strip()
            valor = valor.strip().strip('"').strip("'")
            if clave and clave not in os.environ:
                os.environ[clave] = valor


def get(nombre, defecto=""):
    return os.environ.get(nombre, defecto)


def _desde_ssm(nombre_param):
    if nombre_param in _cache:
        return _cache[nombre_param]
    try:
        import boto3  # disponible en Lambda

        valor = boto3.client("ssm").get_parameter(Name=nombre_param, WithDecryption=True)["Parameter"]["Value"]
    except Exception:  # parametro inexistente o sin permiso: se trabaja en modo demo
        valor = ""
    _cache[nombre_param] = valor
    return valor


def pey_api_key():
    clave = os.environ.get("PEY_API_KEY", "")
    if clave:
        return clave
    param = os.environ.get("PEY_API_KEY_PARAM", "")
    return _desde_ssm(param) if param else ""


def pey_webhook_secret():
    secreto = os.environ.get("PEY_WEBHOOK_SECRET", "")
    if secreto:
        return secreto
    param = os.environ.get("PEY_WEBHOOK_SECRET_PARAM", "")
    return _desde_ssm(param) if param else ""


def modo():
    """'real' si hay API key de pey; 'demo' si no (los cobros se simulan y se marcan como tales)."""
    return "real" if pey_api_key() else "demo"


def negocio():
    return os.environ.get("NEGOCIO", "Mi negocio")
