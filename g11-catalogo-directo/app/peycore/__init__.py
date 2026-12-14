"""peycore: piezas comunes para cobrar con CoDi a traves de la API de pey.

Se copia (vendoriza) dentro de cada proyecto para que cada entregable sea independiente.
Solo usa la biblioteca estandar de Python; boto3 se importa unicamente si el almacen es DynamoDB
(en AWS Lambda ya viene instalado).
"""

from . import config, pey, firma, almacen, cobros, http  # noqa: F401

__all__ = ["config", "pey", "firma", "almacen", "cobros", "http"]
__version__ = "1.0.0"
