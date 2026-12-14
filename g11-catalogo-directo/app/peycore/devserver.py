"""Servidor local: corre una App de peycore sin AWS, convirtiendo cada peticion a un evento v2.

Uso desde un proyecto:
    from peycore.devserver import servir
    servir(app, puerto=8001)

Tambien ejecuta las tareas programadas (como haria EventBridge) cada `cada_s` segundos.
"""

import base64
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit


def _evento(handler, cuerpo):
    partes = urlsplit(handler.path)
    return {
        "version": "2.0",
        "rawPath": partes.path,
        "rawQueryString": partes.query,
        "headers": {k: v for k, v in handler.headers.items()},
        "body": cuerpo,
        "isBase64Encoded": False,
        "requestContext": {
            "http": {"method": handler.command, "path": partes.path, "sourceIp": handler.client_address[0]},
            "domainName": handler.headers.get("host", "localhost"),
        },
    }


def servir(app, puerto=8000, cada_s=4, host="127.0.0.1"):
    class Manejador(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def _atender(self):
            largo = int(self.headers.get("content-length") or 0)
            cuerpo = self.rfile.read(largo).decode("utf-8", "replace") if largo else ""
            ev = _evento(self, cuerpo)
            ev["headers"].setdefault("x-forwarded-proto", "http")
            r = app.handler(ev)
            datos = r.get("body") or ""
            datos = base64.b64decode(datos) if r.get("isBase64Encoded") else datos.encode("utf-8")
            self.send_response(r.get("statusCode", 200))
            for k, v in (r.get("headers") or {}).items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(datos)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(datos)

        do_GET = do_POST = do_OPTIONS = do_HEAD = do_PUT = do_DELETE = _atender

        def log_message(self, fmt, *args):
            if "/api/" in self.path and self.command != "GET":
                print(f"[http] {self.command} {self.path} -> {args[1] if len(args) > 1 else ''}")

    def ciclo():
        while True:
            time.sleep(cada_s)
            for nombre, fn in app.tareas.items():
                try:
                    fn()
                except Exception as e:  # nunca tumbar el servidor local
                    print(f"[tarea {nombre}] {e}")

    if app.tareas:
        threading.Thread(target=ciclo, daemon=True).start()
    srv = ThreadingHTTPServer((host, puerto), Manejador)
    print(f"Listo en http://localhost:{puerto}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


def invocar(app, metodo, ruta, cuerpo=None, headers=None):
    """Llama a la App sin red (pruebas). Devuelve (status, json|texto)."""
    partes = urlsplit(ruta)
    ev = {
        "rawPath": partes.path,
        "rawQueryString": partes.query,
        "headers": {"host": "localhost", **(headers or {})},
        "body": json.dumps(cuerpo) if isinstance(cuerpo, (dict, list)) else (cuerpo or ""),
        "requestContext": {"http": {"method": metodo, "sourceIp": "127.0.0.1"}},
    }
    r = app.handler(ev)
    try:
        return r["statusCode"], json.loads(r["body"]) if r.get("body") else None
    except ValueError:
        return r["statusCode"], r["body"]
