"""Mini enrutador para AWS Lambda detras de API Gateway (HTTP API, payload v2).

El mismo objeto App sirve en Lambda (App.handler) y en local (devserver.py convierte cada
peticion HTTP a un evento v2). Tambien sirve archivos estaticos empaquetados con la funcion,
asi cada proyecto vive en una sola URL de API Gateway.

Eventos programados (EventBridge) llegan como {"tarea": "<nombre>"} y ejecutan App.tareas[nombre].
"""

import base64
import json
import logging
import mimetypes
import re
import traceback
from pathlib import Path
from urllib.parse import parse_qs

log = logging.getLogger("peycore")
logging.getLogger().setLevel(logging.INFO)

TIPOS = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
    ".json": "application/json; charset=utf-8",
    ".webmanifest": "application/manifest+json",
}


class HttpError(Exception):
    def __init__(self, status, mensaje, **extra):
        super().__init__(mensaje)
        self.status = status
        self.mensaje = mensaje
        self.extra = extra


class Peticion:
    def __init__(self, evento):
        ctx = (evento.get("requestContext") or {}).get("http") or {}
        self.metodo = (ctx.get("method") or evento.get("httpMethod") or "GET").upper()
        self.ruta = evento.get("rawPath") or evento.get("path") or "/"
        self.headers = {k.lower(): v for k, v in (evento.get("headers") or {}).items()}
        # API Gateway HTTP API (payload v2) entrega las cookies aparte, no en el header.
        if evento.get("cookies") and "cookie" not in self.headers:
            self.headers["cookie"] = "; ".join(evento["cookies"])
        qs = evento.get("rawQueryString") or ""
        self.query = {k: v[-1] for k, v in parse_qs(qs, keep_blank_values=True).items()}
        cuerpo = evento.get("body") or ""
        if evento.get("isBase64Encoded") and cuerpo:
            cuerpo = base64.b64decode(cuerpo).decode("utf-8", "replace")
        self.cuerpo = cuerpo
        self.params = {}
        self.ip = ctx.get("sourceIp", "")
        self.origen = self._origen(evento)

    def _origen(self, evento):
        host = self.headers.get("x-forwarded-host") or self.headers.get("host") or (evento.get("requestContext") or {}).get("domainName", "")
        proto = self.headers.get("x-forwarded-proto", "https")
        return f"{proto}://{host}" if host else ""

    def json(self):
        if not self.cuerpo:
            return {}
        try:
            datos = json.loads(self.cuerpo)
        except ValueError:
            raise HttpError(400, "El cuerpo no es JSON valido.") from None
        if not isinstance(datos, dict):
            raise HttpError(400, "Se esperaba un objeto JSON.")
        return datos


def respuesta(status=200, cuerpo=None, headers=None, tipo="application/json; charset=utf-8"):
    h = {"Content-Type": tipo, "Cache-Control": "no-store"}
    h.update(headers or {})
    if cuerpo is None:
        texto = ""
    elif isinstance(cuerpo, (dict, list)):
        texto = json.dumps(cuerpo, ensure_ascii=False)
    else:
        texto = str(cuerpo)
    return {"statusCode": status, "headers": h, "body": texto}


def redirigir(url, status=302):
    return {"statusCode": status, "headers": {"Location": url, "Cache-Control": "no-store"}, "body": ""}


class App:
    def __init__(self, estaticos=None, cors=None, indice="index.html"):
        self.rutas = []
        self.tareas = {}
        self.estaticos = Path(estaticos) if estaticos else None
        self.cors = cors  # p. ej. "*" para extensiones de Shopify / bloques de WordPress
        self.indice = indice
        self.paginas = {}  # ruta regex -> archivo html (para rutas tipo /pagar/<id>)

    def ruta(self, metodo, patron):
        rx = re.compile("^" + re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", patron) + "$")

        def deco(fn):
            self.rutas.append((metodo.upper(), rx, fn))
            return fn

        return deco

    def get(self, patron):
        return self.ruta("GET", patron)

    def post(self, patron):
        return self.ruta("POST", patron)

    def tarea(self, nombre):
        def deco(fn):
            self.tareas[nombre] = fn
            return fn

        return deco

    def pagina(self, patron, archivo):
        """Sirve un HTML estatico para rutas dinamicas, p. ej. pagina('/pagar/{id}', 'pagar.html')."""
        rx = re.compile("^" + re.sub(r"\{(\w+)\}", r"[^/]+", patron) + "$")
        self.paginas[rx] = archivo

    # ----- despacho -----
    def _cors(self, r):
        if self.cors:
            r.setdefault("headers", {}).update({
                "Access-Control-Allow-Origin": self.cors,
                "Access-Control-Allow-Headers": "content-type, authorization, x-shop-domain, x-session",
                "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
            })
        return r

    def _estatico(self, ruta):
        if not self.estaticos:
            return None
        for rx, archivo in self.paginas.items():
            if rx.match(ruta):
                ruta = "/" + archivo
                break
        nombre = self.indice if ruta in ("", "/") else ruta.lstrip("/")
        f = (self.estaticos / nombre).resolve()
        base = self.estaticos.resolve()
        if base not in f.parents and f != base:
            return None
        if f.is_dir():
            f = f / "index.html"
        if not f.is_file():
            return None
        tipo = TIPOS.get(f.suffix) or mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        if tipo.startswith(("text/", "application/json", "image/svg", "application/manifest")):
            return respuesta(200, f.read_text(encoding="utf-8"), {"Cache-Control": "no-cache"}, tipo)
        return {
            "statusCode": 200,
            "headers": {"Content-Type": tipo, "Cache-Control": "public, max-age=3600"},
            "body": base64.b64encode(f.read_bytes()).decode("ascii"),
            "isBase64Encoded": True,
        }

    def despachar(self, evento):
        req = Peticion(evento)
        if req.metodo == "OPTIONS":
            return self._cors(respuesta(204))
        try:
            for metodo, rx, fn in self.rutas:
                m = rx.match(req.ruta)
                if m and metodo == req.metodo:
                    req.params = m.groupdict()
                    r = fn(req)
                    if isinstance(r, tuple):
                        r = respuesta(r[0], r[1])
                    elif not (isinstance(r, dict) and "statusCode" in r):
                        r = respuesta(200, r)
                    return self._cors(r)
            if req.metodo == "GET":
                r = self._estatico(req.ruta)
                if r:
                    return self._cors(r)
            return self._cors(respuesta(404, {"error": "No encontrado"}))
        except HttpError as e:
            return self._cors(respuesta(e.status, {"error": e.mensaje, **e.extra}))
        except ValueError as e:
            return self._cors(respuesta(400, {"error": str(e)}))
        except PermissionError as e:
            return self._cors(respuesta(403, {"error": str(e)}))
        except Exception as e:
            from .pey import PeyError

            if isinstance(e, PeyError):
                log.warning("pey: %s tipo=%s requestId=%s", e, e.tipo, e.request_id)
                st = e.status if e.status and 400 <= e.status < 500 else 502
                return self._cors(respuesta(st, {"error": f"pey: {e}", "tipo": e.tipo, "requestId": e.request_id}))
            log.error("error no controlado en %s %s\n%s", req.metodo, req.ruta, traceback.format_exc())
            return self._cors(respuesta(500, {"error": "Error interno"}))

    def handler(self, evento, contexto=None):
        """Punto de entrada de AWS Lambda."""
        if isinstance(evento, dict) and evento.get("tarea"):
            fn = self.tareas.get(evento["tarea"])
            if not fn:
                return {"ok": False, "error": "tarea desconocida"}
            return {"ok": True, "resultado": fn()}
        return self.despachar(evento)
