#!/usr/bin/env bash
# =============================================================================
#  RISKSTREAM | 03 - CREACION DEL WORKFLOW EN DATABRICKS
#  Uso: ./03_crear_job.sh <prefijo> [correo-alertas]
# =============================================================================
set -euo pipefail
PREFIJO="${1:-}"; CORREO="${2:-}"
DIR="$(cd "$(dirname "$0")" && pwd)"
SALIDAS="${DIR}/salidas_despliegue.json"
[[ -z "$PREFIJO" ]] && { echo "Uso: $0 <prefijo> [correo]"; exit 1; }

export DATABRICKS_HOST=$(jq -r '.databricksWorkspaceUrl.value' "$SALIDAS")
export DATABRICKS_TOKEN="${DATABRICKS_TOKEN:-$(az account get-access-token \
  --resource 2ff814a6-3304-4ab8-85cb-cd0e6f879c1d --query accessToken -o tsv)}"

JOB="${DIR}/../databricks/job_riskstream.json"
TMP=$(mktemp)
if [[ -n "$CORREO" ]]; then
  sed "s/REEMPLAZAR@uni.edu.pe/${CORREO}/" "$JOB" > "$TMP"
else
  cp "$JOB" "$TMP"
fi

echo "Creando el workflow riskstream_lakehouse_batch ..."
JOB_ID=$(databricks jobs create --json @"$TMP" --output json | jq -r '.job_id')
rm -f "$TMP"

cat <<EOF

==============================================================
 WORKFLOW CREADO  ·  job_id = ${JOB_ID}
==============================================================
  Ejecutar ahora:
    databricks jobs run-now --job-id ${JOB_ID}

  Seguir la ejecucion:
    ${DATABRICKS_HOST}/#job/${JOB_ID}

  NOTA SOBRE COSTO
    El workflow viene con la programacion en PAUSA. Se ejecuta a
    demanda. Activar el horario diario solo si se necesita, porque
    cada ejecucion consume credito (aprox. USD 0.20 por corrida
    completa con VM spot y nodo unico).
==============================================================
EOF
