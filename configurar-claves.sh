#!/usr/bin/env bash
# Guarda la API key de pey (y opcionalmente el secreto del webhook) en SSM Parameter Store
# como SecureString para los proyectos indicados. Lo ejecuta una PERSONA en AWS CloudShell:
# la clave se escribe con el teclado y no queda en el historial ni en el repo.
#
# Uso:  bash configurar-claves.sh s1-directo s3-drop w3-cita w5-cotiza g1-al-corriente g3-mesa
# (son los nombres de "proyecto" de cada pila, no los de las carpetas)
#
# Nota: las reglas del hackatón piden una credencial por proyecto. Para desarrollar se puede
# usar la misma; para entregar, crea una API key por proyecto en el portal de pey y corre este
# script una vez por proyecto con su propia clave.
set -euo pipefail
read -r -s -p "API key de pey: " KEY; echo
read -r -s -p "Secreto del webhook (Enter para omitir): " WH; echo
for p in "$@"; do
  aws ssm put-parameter --name "/$p/pey-api-key" --type SecureString --value "$KEY" --overwrite >/dev/null
  echo "OK /$p/pey-api-key"
  if [ -n "$WH" ]; then
    aws ssm put-parameter --name "/$p/pey-webhook-secret" --type SecureString --value "$WH" --overwrite >/dev/null
    echo "OK /$p/pey-webhook-secret"
  fi
done
echo "Listo. Las Lambdas leen la clave al arrancar (puede tardar unos minutos en tomarla una instancia ya caliente)."
