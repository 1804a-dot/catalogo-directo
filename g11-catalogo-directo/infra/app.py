#!/usr/bin/env python3
"""CDK de Catalogo Directo (g11-catalogo-directo): API Gateway HTTP + una Lambda Python 3.13 + DynamoDB (tabla unica)
+ tarea programada {"tarea": "sondear"} cada minuto. La base es pila_base.py (copia sin cambios del nucleo).

No hay modo demo con pagos simulados: sin la API key de pey en SSM la empresa no cobra (lo dice en pantalla).
"""

import os
from pathlib import Path

import aws_cdk as cdk
from aws_cdk import aws_iam as iam

from pila_base import PilaProyecto

PROYECTO = "g11-catalogo-directo"
PARAMETROS = {
    "PIN_EMPRESA_PARAM": f"/{PROYECTO}/pin-empresa",   # PIN del panel de la empresa (infra/configurar-catalogo.sh)
}

app = cdk.App()
pila = PilaProyecto(
    app,
    "G11CatalogoDirecto",
    proyecto=PROYECTO,
    codigo=Path(__file__).resolve().parent.parent / "app",
    variables={
        "EMPRESA_NOMBRE": "Catálogo Primavera",
        "CAMPANA": "Campaña 26 · Diciembre",
        "COMISION_DEFECTO": "25",
        # Hackaton: producto de prueba de $1, vendedoras de ejemplo, PIN de prueba visible y bitacora publica en /demo.
        "PRUEBA_JURADO": os.environ.get("G11_PRUEBA_JURADO", "1"),
        **PARAMETROS,
    },
)
pila.funcion.add_to_role_policy(
    iam.PolicyStatement(
        actions=["ssm:GetParameter"],
        resources=[f"arn:aws:ssm:{pila.region}:{pila.account}:parameter{p}" for p in PARAMETROS.values()],
    )
)
cdk.CfnOutput(pila, "ParametroPinEmpresa", value=PARAMETROS["PIN_EMPRESA_PARAM"])
app.synth()
