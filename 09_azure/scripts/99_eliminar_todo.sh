#!/usr/bin/env bash
# =============================================================================
#  RISKSTREAM | 99 - ELIMINACION COMPLETA
# -----------------------------------------------------------------------------
#  Azure NO corta el gasto al agotarse el presupuesto: solo envia alertas. Este
#  script es la unica garantia real de que el credito deja de consumirse.
#  Ejecutarlo al terminar la sustentacion.
#
#  Uso: ./99_eliminar_todo.sh <prefijo>
# =============================================================================
set -euo pipefail
PREFIJO="${1:-}"
RG="rg-riskstream-${PREFIJO}"
RG_DBW="${RG}-dbw-managed"
[[ -z "$PREFIJO" ]] && { echo "Uso: $0 <prefijo>"; exit 1; }

echo "Se eliminaran de forma PERMANENTE:"
echo "  - Grupo de recursos: ${RG}"
echo "  - Grupo administrado de Databricks: ${RG_DBW}"
echo "  - Todos los datos del lakehouse (bronze, silver, gold)"
echo
read -rp "Escribir ELIMINAR para confirmar: " R
[[ "$R" == "ELIMINAR" ]] || { echo "Cancelado."; exit 1; }

echo -e "\nRespaldando la capa Gold antes de eliminar (opcional pero recomendable) ..."
read -rp "¿Descargar la publicacion de Power BI a ./respaldo_gold? (s/N) " B
if [[ "$B" =~ ^[sS]$ ]]; then
  STORAGE=$(az storage account list -g "$RG" --query "[0].name" -o tsv)
  CLAVE=$(az storage account keys list -g "$RG" -n "$STORAGE" --query "[0].value" -o tsv)
  mkdir -p ./respaldo_gold
  az storage blob download-batch --account-name "$STORAGE" --account-key "$CLAVE" \
    -s gold --pattern "publicacion_powerbi/*" -d ./respaldo_gold --only-show-errors
  echo "Respaldo en ./respaldo_gold"
fi

echo -e "\nEliminando ${RG} ..."
az group delete -n "$RG" --yes --no-wait
echo "Eliminando ${RG_DBW} (si persiste) ..."
az group delete -n "$RG_DBW" --yes --no-wait 2>/dev/null || true

echo -e "\nEliminacion en curso. Verificar en unos minutos con:"
echo "  az group list -o table"
echo "  az consumption usage list --top 5 -o table   # confirmar que el gasto se detuvo"
