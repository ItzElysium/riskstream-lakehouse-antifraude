#!/usr/bin/env bash
# =============================================================================
#  RISKSTREAM | 02 - CARGA DE LA CAPA BRONZE Y CONFIGURACION DE DATABRICKS
# -----------------------------------------------------------------------------
#  Sube el resultado del generador local a ADLS Gen2, guarda la sal de
#  tokenizacion en Key Vault y deja Databricks listo: secretos, politica de
#  cluster con limite de costo, y notebooks importados.
#
#  Requisitos: az CLI, Databricks CLI v0.2+ (pip install databricks-cli), jq
#  Uso: ./02_cargar_datos.sh <prefijo>
# =============================================================================
set -euo pipefail

PREFIJO="${1:-}"
RG="rg-riskstream-${PREFIJO}"
DIR="$(cd "$(dirname "$0")" && pwd)"
RAIZ="$(cd "$DIR/../.." && pwd)"
SALIDAS="${DIR}/salidas_despliegue.json"

[[ -z "$PREFIJO" ]] && { echo "Uso: $0 <prefijo>"; exit 1; }
[[ -f "$SALIDAS" ]] || { echo "Falta salidas_despliegue.json. Ejecutar 01_desplegar_infra.sh primero."; exit 1; }

STORAGE=$(jq -r '.storageAccountName.value' "$SALIDAS")
KV=$(jq -r '.keyVaultName.value' "$SALIDAS")
DBW_URL=$(jq -r '.databricksWorkspaceUrl.value' "$SALIDAS")

echo "=============================================================="
echo " RISKSTREAM · Carga de datos y configuracion de Databricks"
echo "=============================================================="

# ------------------------------------------------- 1. generar datos si faltan
if [[ ! -d "${RAIZ}/02_datalake/bronze/transacciones" ]]; then
  echo -e "\n[1/6] Capa bronze no encontrada: generando localmente (2 min) ..."
  (cd "${RAIZ}/01_generacion" && python3 generar_fuentes.py --tx 2000000)
else
  echo -e "\n[1/6] Capa bronze local encontrada."
fi

# ------------------------------------------------- 2. sal de tokenizacion
echo -e "\n[2/6] Generando y guardando la sal de tokenizacion en Key Vault ..."
# La sal nunca se versiona en el repositorio ni viaja al lake: si se filtra junto
# con los tokens, la seudonimizacion se revierte y vuelve a ser dato personal.
SAL=$(openssl rand -base64 32)
az keyvault secret set --vault-name "$KV" --name "sal-tokenizacion-pii" \
  --value "$SAL" --only-show-errors -o none
echo "      Secreto 'sal-tokenizacion-pii' creado. Rotacion sugerida: trimestral."

# ------------------------------------------------- 3. carga a ADLS Gen2
echo -e "\n[3/6] Cargando la capa bronze a ADLS Gen2 (puede tardar segun la conexion) ..."
CLAVE=$(az storage account keys list -g "$RG" -n "$STORAGE" --query "[0].value" -o tsv)

az storage blob upload-batch \
  --account-name "$STORAGE" --account-key "$CLAVE" \
  --destination bronze \
  --source "${RAIZ}/02_datalake/bronze" \
  --overwrite --only-show-errors -o none

TAM=$(az storage blob list --account-name "$STORAGE" --account-key "$CLAVE" \
      -c bronze --query "length(@)" -o tsv)
echo "      ${TAM} objetos cargados en el contenedor bronze."

# ------------------------------------------------- 4. autenticacion Databricks
echo -e "\n[4/6] Configurando la CLI de Databricks ..."
export DATABRICKS_HOST="$DBW_URL"
export DATABRICKS_TOKEN="${DATABRICKS_TOKEN:-}"
if [[ -z "$DATABRICKS_TOKEN" ]]; then
  echo "      Generando token AAD para Databricks ..."
  DATABRICKS_TOKEN=$(az account get-access-token \
    --resource 2ff814a6-3304-4ab8-85cb-cd0e6f879c1d --query accessToken -o tsv)
  export DATABRICKS_TOKEN
fi

# ------------------------------------------------- 5. secretos en Databricks
echo -e "\n[5/6] Creando ambito de secretos en Databricks ..."
databricks secrets create-scope riskstream 2>/dev/null || echo "      El ambito ya existe."
databricks secrets put-secret riskstream storage_account --string-value "$STORAGE"
databricks secrets put-secret riskstream storage_key     --string-value "$CLAVE"
databricks secrets put-secret riskstream sal_pii         --string-value "$SAL"
echo "      Secretos cargados: storage_account, storage_key, sal_pii"
echo "      Nota: en produccion se usaria el Access Connector con identidad"
echo "      administrada y Unity Catalog; la clave de cuenta se usa aqui porque"
echo "      las suscripciones academicas suelen carecer de permiso para asignar roles."

# ------------------------------------------------- 6. notebooks y politica
echo -e "\n[6/6] Importando notebooks y creando la politica de cluster ..."
databricks workspace mkdirs /Shared/riskstream 2>/dev/null || true
for nb in "${DIR}/../databricks/notebooks"/*.py; do
  NOMBRE=$(basename "$nb" .py)
  databricks workspace import "$nb" "/Shared/riskstream/${NOMBRE}" \
    --language PYTHON --format SOURCE --overwrite
  echo "      importado: ${NOMBRE}"
done

# Politica de cluster: el control de costo mas eficaz de todo el proyecto.
# Fija tipo de maquina, nodo unico y autoterminacion; impide crear por error un
# cluster de 8 nodos que consuma el credito completo en una tarde.
databricks cluster-policies create --json @"${DIR}/../databricks/politica_cluster_estudiante.json" \
  2>/dev/null || echo "      La politica ya existe."

cat <<EOF

==============================================================
 CONFIGURACION COMPLETADA
==============================================================
  Lake      : abfss://bronze@${STORAGE}.dfs.core.windows.net/
  Databricks: ${DBW_URL}
  Notebooks : /Shared/riskstream/

  SIGUIENTE PASO:
    ./03_crear_job.sh ${PREFIJO}     # crea el workflow orquestado
  o bien abrir el workspace y ejecutar los notebooks en orden.
==============================================================
EOF
