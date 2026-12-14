#!/usr/bin/env bash
# Despliega uno o varios proyectos con AWS CDK desde AWS CloudShell (us-east-2).
# Uso:  bash desplegar.sh g1-al-corriente g3-mesa ...
# Requisitos (una sola vez en CloudShell):
#   python3 -m venv ~/venv && ~/venv/bin/pip install "aws-cdk-lib>=2.170,<3" "constructs>=10,<11"
#   npm install -g aws-cdk@2.1149.0 && cdk bootstrap
set -euo pipefail
export JSII_RUNTIME_PACKAGE_CACHE=disabled
export AWS_REGION="${AWS_REGION:-us-east-2}"
export CDK_DEFAULT_REGION="$AWS_REGION"
export CDK_DEFAULT_ACCOUNT="$(aws sts get-caller-identity --query Account --output text)"
RAIZ="$(cd "$(dirname "$0")" && pwd)"

for p in "$@"; do
  echo "==> Desplegando $p"
  cd "$RAIZ/$p/infra"
  cdk deploy --all --require-approval never \
    --app "$HOME/venv/bin/python app.py" \
    --outputs-file "$RAIZ/$p/infra/salidas.json" 2>&1 | tail -25
  echo "==> Salidas de $p:"; cat "$RAIZ/$p/infra/salidas.json"; echo
done
