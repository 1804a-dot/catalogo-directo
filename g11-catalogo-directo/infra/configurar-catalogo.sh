#!/usr/bin/env bash
# Guarda en SSM Parameter Store (SecureString) las claves de Catalogo Directo. Lo ejecuta una PERSONA en AWS CloudShell:
# lo que se escribe no se ve, no queda en el historial ni en el repo.
#
#   bash infra/configurar-catalogo.sh
#
#   1. API key de pey (la de la EMPRESA: ahi llega el dinero). Enter = no cambiarla.
#   2. Secreto del webhook (al registrar https://<tu-url>/webhooks/pey en el portal). Enter = no cambiarlo.
#   3. PIN del panel de la empresa (4 a 8 digitos). Enter = no cambiarlo (sigue el PIN de prueba si PRUEBA_JURADO=1).
# La Lambda toma los valores nuevos en menos de un minuto (no hace falta redesplegar).
set -euo pipefail
P=g11-catalogo-directo
read -r -s -p "API key de pey (Enter = sin cambio): " KEY; echo
read -r -s -p "Secreto del webhook (Enter = sin cambio): " WH; echo
read -r -s -p "PIN del panel, 4 a 8 digitos (Enter = sin cambio): " PIN; echo
if [ -n "$KEY" ]; then aws ssm put-parameter --name "/$P/pey-api-key" --type SecureString --value "$KEY" --overwrite >/dev/null; echo "OK /$P/pey-api-key"; fi
if [ -n "$WH" ]; then aws ssm put-parameter --name "/$P/pey-webhook-secret" --type SecureString --value "$WH" --overwrite >/dev/null; echo "OK /$P/pey-webhook-secret"; fi
if [ -n "$PIN" ]; then
  if [[ ! "$PIN" =~ ^[0-9]{4,8}$ ]]; then echo "El PIN debe tener de 4 a 8 digitos. No se guardo."; exit 1; fi
  aws ssm put-parameter --name "/$P/pin-empresa" --type SecureString --value "$PIN" --overwrite >/dev/null; echo "OK /$P/pin-empresa"
fi
unset KEY WH PIN
echo "Listo. En menos de un minuto la empresa cobra con tu API key (revisa /api/salud: peyConfigurado=true)."
