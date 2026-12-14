"""Almacen de una sola tabla (pk, sk) con dos implementaciones:

- DynamoDB (AWS): se activa con TABLE_NAME. Usa escrituras condicionales para idempotencia.
- Local (archivo JSON): para correr en una computadora sin AWS. Mismas garantias dentro de un proceso.

Operaciones:
  get(pk, sk)                          -> dict | None
  put(item)                            -> None (sobrescribe)
  put_si_no_existe(item)               -> bool (False si ya existia)
  actualizar_si(pk, sk, cambios, cond) -> dict | None (None si la condicion no se cumple)
  consultar(pk, prefijo="")            -> list[dict] ordenada por sk
  borrar(pk, sk)                       -> None
Las condiciones son {atributo: valor} o {atributo: [valores permitidos]}; None = "no existe".
"""

import json
import os
import threading
import time
from decimal import Decimal
from pathlib import Path


def _a_dynamo(v):
    if isinstance(v, float):
        return Decimal(str(v))
    if isinstance(v, dict):
        return {k: _a_dynamo(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_a_dynamo(x) for x in v]
    return v


def _de_dynamo(v):
    if isinstance(v, Decimal):
        return int(v) if v == v.to_integral_value() else float(v)
    if isinstance(v, dict):
        return {k: _de_dynamo(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_de_dynamo(x) for x in v]
    return v


class AlmacenDynamo:
    def __init__(self, tabla):
        import boto3

        self.t = boto3.resource("dynamodb").Table(tabla)

    def get(self, pk, sk):
        r = self.t.get_item(Key={"pk": pk, "sk": sk}, ConsistentRead=True)
        return _de_dynamo(r["Item"]) if "Item" in r else None

    def put(self, item):
        self.t.put_item(Item=_a_dynamo(item))

    def put_si_no_existe(self, item):
        from botocore.exceptions import ClientError

        try:
            self.t.put_item(Item=_a_dynamo(item), ConditionExpression="attribute_not_exists(pk)")
            return True
        except ClientError as e:
            if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise

    def actualizar_si(self, pk, sk, cambios, cond=None):
        from botocore.exceptions import ClientError

        nombres, valores, sets, conds = {}, {}, [], ["attribute_exists(pk)"]
        for i, (k, v) in enumerate(cambios.items()):
            nombres[f"#c{i}"] = k
            valores[f":c{i}"] = _a_dynamo(v)
            sets.append(f"#c{i} = :c{i}")
        for i, (k, v) in enumerate((cond or {}).items()):
            nombres[f"#k{i}"] = k
            if v is None:
                conds.append(f"attribute_not_exists(#k{i})")
            elif isinstance(v, (list, tuple, set)):
                partes = []
                for j, x in enumerate(v):
                    valores[f":k{i}_{j}"] = _a_dynamo(x)
                    partes.append(f":k{i}_{j}")
                conds.append(f"#k{i} IN ({', '.join(partes)})")
            else:
                valores[f":k{i}"] = _a_dynamo(v)
                conds.append(f"#k{i} = :k{i}")
        try:
            r = self.t.update_item(
                Key={"pk": pk, "sk": sk},
                UpdateExpression="SET " + ", ".join(sets),
                ConditionExpression=" AND ".join(conds),
                ExpressionAttributeNames=nombres,
                ExpressionAttributeValues=valores,
                ReturnValues="ALL_NEW",
            )
            return _de_dynamo(r["Attributes"])
        except ClientError as e:
            if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return None
            raise

    def consultar(self, pk, prefijo=""):
        from boto3.dynamodb.conditions import Key

        expr = Key("pk").eq(pk)
        if prefijo:
            expr = expr & Key("sk").begins_with(prefijo)
        items, kwargs = [], {"KeyConditionExpression": expr, "ConsistentRead": True}
        while True:
            r = self.t.query(**kwargs)
            items.extend(_de_dynamo(x) for x in r.get("Items", []))
            if "LastEvaluatedKey" not in r:
                return items
            kwargs["ExclusiveStartKey"] = r["LastEvaluatedKey"]

    def borrar(self, pk, sk):
        self.t.delete_item(Key={"pk": pk, "sk": sk})


class AlmacenLocal:
    def __init__(self, archivo):
        self.archivo = Path(archivo)
        self.lock = threading.RLock()
        self.datos = {}
        if self.archivo.is_file():
            try:
                self.datos = json.loads(self.archivo.read_text(encoding="utf-8"))
            except ValueError:
                self.datos = {}

    def _guardar(self):
        self.archivo.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.archivo.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.datos, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.archivo)

    @staticmethod
    def _k(pk, sk):
        return f"{pk}␟{sk}"

    def _vivo(self, item):
        ttl = item.get("ttl")
        return not (isinstance(ttl, (int, float)) and ttl < time.time())

    def get(self, pk, sk):
        with self.lock:
            it = self.datos.get(self._k(pk, sk))
            return json.loads(json.dumps(it)) if it and self._vivo(it) else None

    def put(self, item):
        with self.lock:
            self.datos[self._k(item["pk"], item["sk"])] = json.loads(json.dumps(item))
            self._guardar()

    def put_si_no_existe(self, item):
        with self.lock:
            if self.get(item["pk"], item["sk"]) is not None:
                return False
            self.put(item)
            return True

    def actualizar_si(self, pk, sk, cambios, cond=None):
        with self.lock:
            it = self.get(pk, sk)
            if it is None:
                return None
            for k, v in (cond or {}).items():
                actual = it.get(k)
                if v is None:
                    if k in it:
                        return None
                elif isinstance(v, (list, tuple, set)):
                    if actual not in v:
                        return None
                elif actual != v:
                    return None
            it.update(json.loads(json.dumps(cambios)))
            self.put(it)
            return it

    def consultar(self, pk, prefijo=""):
        with self.lock:
            salida = [
                json.loads(json.dumps(v))
                for v in self.datos.values()
                if v["pk"] == pk and str(v["sk"]).startswith(prefijo) and self._vivo(v)
            ]
        return sorted(salida, key=lambda x: str(x["sk"]))

    def borrar(self, pk, sk):
        with self.lock:
            if self.datos.pop(self._k(pk, sk), None) is not None:
                self._guardar()


_instancia = None


def obtener():
    """Devuelve el almacen configurado (singleton por proceso)."""
    global _instancia
    if _instancia is None:
        tabla = os.environ.get("TABLE_NAME")
        if tabla:
            _instancia = AlmacenDynamo(tabla)
        else:
            _instancia = AlmacenLocal(os.environ.get("DATA_FILE", "data/datos.json"))
    return _instancia


def usar(almacen):
    """Inyecta un almacen (pruebas)."""
    global _instancia
    _instancia = almacen
