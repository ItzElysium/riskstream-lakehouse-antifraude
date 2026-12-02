#!/usr/bin/env bash
# =============================================================================
#  RISKSTREAM | 01 - DESPLIEGUE DE LA INFRAESTRUCTURA EN AZURE
# -----------------------------------------------------------------------------
#  Requisitos previos:
#    - Azure CLI  (az --version >= 2.60)
#    - Suscripcion Azure for Students activa
#    - Sesion iniciada:  az login
#
#  Uso:  ./01_desplegar_infra.sh <prefijo> <correo-institucional>
#  Ej.:  ./01_desplegar_infra.sh rskuni01 alumno@uni.edu.pe
# =============================================================================
set -euo pipefail

PREFIJO="${1:-}"
CORREO="${2:-}"
UBICACION="${UBICACION:-eastus2}"
RG="rg-riskstream-${PREFIJO}"

if [[ -z "$PREFIJO" || -z "$CORREO" ]]; then
  echo "Uso: $0 <prefijo> <correo-institucional>"; exit 1
fi

echo "=============================================================="
echo " RISKSTREAM · Despliegue en Azure"
echo " prefijo=${PREFIJO}  region=${UBICACION}  grupo=${RG}"
echo "=============================================================="

# ---------------------------------------------------------------- 1. contexto
echo -e "\n[1/6] Verificando suscripcion ..."
SUB_NOMBRE=$(az account show --query name -o tsv)
SUB_ID=$(az account show --query id -o tsv)
echo "      Suscripcion: ${SUB_NOMBRE} (${SUB_ID})"

if [[ "$SUB_NOMBRE" != *"Student"* && "$SUB_NOMBRE" != *"Azure for Students"* ]]; then
  echo "      AVISO: la suscripcion activa no parece ser Azure for Students."
  read -rp "      ¿Continuar de todos modos? (s/N) " R
  [[ "$R" =~ ^[sS]$ ]] || exit 1
fi

# --------------------------------------------------- 2. cuota de nucleos (vCPU)
# Databricks arranca maquinas virtuales. Si la cuota regional de la suscripcion
# academica es menor a 4 nucleos de la familia DSv2, el cluster nunca arranca y
# el error que devuelve Databricks no menciona la cuota. Se valida antes.
echo -e "\n[2/6] Verificando cuota de nucleos en ${UBICACION} ..."
CUOTA=$(az vm list-usage --location "$UBICACION" \
        --query "[?contains(localName,'Standard DSv2 Family')].{limite:limit,uso:currentValue}" -o tsv 2>/dev/null || echo "")
if [[ -n "$CUOTA" ]]; then
  echo "      Familia DSv2 (limite / en uso): ${CUOTA}"
  LIMITE=$(echo "$CUOTA" | awk '{print $1}')
  if [[ -n "$LIMITE" && "$LIMITE" -lt 4 ]]; then
    echo "      ATENCION: cuota insuficiente (<4 nucleos). Solicitar aumento en"
    echo "      Portal → Suscripcion → Uso + cuotas, o cambiar de region."
  fi
else
  echo "      No se pudo leer la cuota; continuar y verificar al crear el cluster."
fi

# --------------------------------------------------- 3. grupo de recursos
echo -e "\n[3/6] Creando grupo de recursos ..."
az group create -n "$RG" -l "$UBICACION" \
  --tags proyecto=riskstream origen=tfp-peid-uni finops=apagar-cuando-no-se-use \
  -o none
echo "      OK: ${RG}"

# --------------------------------------------------- 4. identidad del usuario
OBJECT_ID=$(az ad signed-in-user show --query id -o tsv)
echo -e "\n[4/6] Object ID del usuario: ${OBJECT_ID}"

# --------------------------------------------------- 5. despliegue Bicep
echo -e "\n[5/6] Desplegando plantilla Bicep (3 a 6 minutos) ..."
az deployment group create \
  -g "$RG" \
  -n "riskstream-$(date +%Y%m%d%H%M)" \
  -f "$(dirname "$0")/../infra/main.bicep" \
  -p prefijo="$PREFIJO" \
     ubicacion="$UBICACION" \
     correoAlertas="$CORREO" \
     objectIdAdmin="$OBJECT_ID" \
     desplegarEventHubs=false \
     desplegarAzureSql=false \
     desplegarDataFactory=false \
  -o none

# --------------------------------------------------- 6. salidas
echo -e "\n[6/6] Recuperando salidas del despliegue ..."
DEPLOY=$(az deployment group list -g "$RG" --query "[0].name" -o tsv)
az deployment group show -g "$RG" -n "$DEPLOY" --query properties.outputs > "$(dirname "$0")/salidas_despliegue.json"

STORAGE=$(jq -r '.storageAccountName.value' "$(dirname "$0")/salidas_despliegue.json")
DBW_URL=$(jq -r '.databricksWorkspaceUrl.value' "$(dirname "$0")/salidas_despliegue.json")
KV=$(jq -r '.keyVaultName.value' "$(dirname "$0")/salidas_despliegue.json")

cat <<EOF

==============================================================
 DESPLIEGUE COMPLETADO
==============================================================
  Grupo de recursos : ${RG}
  Data Lake         : ${STORAGE}
  Key Vault         : ${KV}
  Databricks        : ${DBW_URL}

  Salidas guardadas en: scripts/salidas_despliegue.json

  SIGUIENTE PASO:
    ./02_cargar_datos.sh ${PREFIJO}

  RECORDATORIO DE COSTO:
    El workspace de Databricks no cobra nada mientras no haya un
    cluster encendido. El almacenamiento cuesta centavos al mes.
    Al terminar el proyecto ejecutar: ./99_eliminar_todo.sh ${PREFIJO}
==============================================================
EOF
