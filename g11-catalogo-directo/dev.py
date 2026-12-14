"""Servidor local de Catalogo Directo (puerto 8311).

    python dev.py --simulador   cobros SIMULADOS para probar la interfaz sin dinero (PIN del panel: 2580)
    python dev.py --real        usa PEY_API_KEY del .env de ESTA carpeta (cobros reales: los ejecuta una persona)

Opciones: --puerto 8311 · --datos <archivo.json>
"""

import os
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI / "app"))

from peycore import config  # noqa: E402


def main():
    real = "--real" in sys.argv
    simulador = "--simulador" in sys.argv
    if real == simulador:
        sys.exit("Elige uno: python dev.py --simulador  (sin dinero)  o  python dev.py --real  (con tu API key en .env)")
    puerto = int(os.environ.get("PORT", "8311"))
    if "--puerto" in sys.argv:
        puerto = int(sys.argv[sys.argv.index("--puerto") + 1])
    if "--datos" in sys.argv:
        os.environ["DATA_FILE"] = sys.argv[sys.argv.index("--datos") + 1]
    if real:
        config.cargar_env(AQUI / ".env")
        os.environ.pop("SIMULADOR_LOCAL", None)
    else:
        for var in ("PEY_API_KEY", "PEY_API_KEY_PARAM", "PEY_WEBHOOK_SECRET", "PEY_WEBHOOK_SECRET_PARAM", "TABLE_NAME",
                    "PIN_EMPRESA_PARAM"):
            os.environ.pop(var, None)
        os.environ["SIMULADOR_LOCAL"] = "1"
        os.environ.setdefault("PRUEBA_JURADO", "1")
    nombre = "datos-real.json" if real else "datos-simulador.json"
    os.environ.setdefault("DATA_FILE", str(Path(tempfile.gettempdir()) / "g11-catalogo-directo" / nombre))

    from handler import app  # noqa: E402
    from peycore.devserver import servir  # noqa: E402

    print("Catálogo Directo en modo", "REAL (API de pey)" if real else "SIMULADOR LOCAL (sin dinero)")
    print(f"  Datos:     {os.environ['DATA_FILE']}")
    print(f"  Demo:      http://127.0.0.1:{puerto}/demo")
    print(f"  Empresa:   http://127.0.0.1:{puerto}/empresa" + ("   (PIN de prueba: 2580)" if simulador else ""))
    servir(app, puerto=puerto, cada_s=10)


if __name__ == "__main__":
    main()
