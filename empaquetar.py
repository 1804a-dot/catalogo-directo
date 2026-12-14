"""Arma un ZIP para subir a AWS CloudShell (rutas con "/", sin secretos ni basura).

    python empaquetar.py s1.zip s1-directo-shopify [g1-al-corriente ...]

Incluye desplegar.sh, configurar-claves.sh y de cada proyecto: app/, infra/, simulador/ y shopify/
(si existen). Excluye __pycache__, cdk.out, data, node_modules, .paquete-demo, .env* y salidas.json.
En CloudShell: Acciones > Cargar archivo, y luego
    mkdir -p ~/proyectos && cd ~/proyectos && unzip -oq ~/s1.zip && bash desplegar.sh s1-directo-shopify
"""

import sys
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
EXCLUIR_DIRS = {"__pycache__", "cdk.out", "data", "node_modules", ".venv", "dist-tmp", ".paquete-demo"}
EXCLUIR_ARCH = {"salidas.json"}

salida = Path(sys.argv[1])
with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as z:
    for extra in ("desplegar.sh", "configurar-claves.sh"):
        z.write(RAIZ / extra, extra)
    for carpeta in sys.argv[2:]:
        for sub in ("app", "infra", "simulador", "shopify"):
            base = RAIZ / carpeta / sub
            if not base.exists():
                continue
            for f in base.rglob("*"):
                rel = f.relative_to(RAIZ)
                if f.is_dir() or any(p in EXCLUIR_DIRS for p in rel.parts) or f.name in EXCLUIR_ARCH or f.name.startswith(".env"):
                    continue
                z.write(f, rel.as_posix())
print(salida, salida.stat().st_size, "bytes")
