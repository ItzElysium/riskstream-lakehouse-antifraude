// ============================================================================
//  RISKSTREAM | INFRAESTRUCTURA COMO CODIGO (Azure Bicep)
// ----------------------------------------------------------------------------
//  Despliega el lakehouse completo en Azure optimizado para una suscripcion
//  Azure for Students (USD 100 de credito por 12 meses, sin tarjeta).
//
//  FILOSOFIA DE COSTO
//    Todo recurso con cargo fijo por hora esta detras de un interruptor y viene
//    APAGADO por defecto. Solo se activa el dia de la demostracion. Los recursos
//    siempre encendidos (almacenamiento y Key Vault) cuestan centavos al mes.
//
//    Encendido por defecto : ADLS Gen2, Key Vault, Databricks (compute bajo demanda)
//    Apagado  por defecto : Event Hubs, Azure SQL, Data Factory
//
//  Despliegue:  az deployment group create -g <rg> -f main.bicep -p @parameters.json
// ============================================================================

targetScope = 'resourceGroup'

// ----------------------------------------------------------------- parametros
@description('Prefijo corto y unico, solo minusculas y numeros. Ej: rskuni01')
@minLength(4)
@maxLength(11)
param prefijo string

@description('Region. eastus2 es la mas economica; brazilsouth tiene menor latencia desde Peru pero cuesta mas.')
@allowed(['eastus2', 'eastus', 'westus2', 'brazilsouth', 'centralus'])
param ubicacion string = 'eastus2'

@description('Correo institucional para las alertas de presupuesto.')
param correoAlertas string

@description('Tope de gasto en USD que dispara las alertas de presupuesto.')
param topePresupuestoUSD int = 60

@description('Objeto AAD del usuario que administrara el Key Vault (az ad signed-in-user show --query id -o tsv).')
param objectIdAdmin string

@description('Desplegar Event Hubs para la demo de streaming. Costo aprox. USD 11/mes: activar solo el dia de la demo.')
param desplegarEventHubs bool = false

@description('Desplegar Azure SQL serverless como capa de servicio. Power BI puede leer Parquet directo del lake sin costo: activar solo si se requiere SQL.')
param desplegarAzureSql bool = false

@description('Desplegar Azure Data Factory. Databricks Workflows orquesta sin costo adicional: activar solo si se exige ADF.')
param desplegarDataFactory bool = false

@secure()
@description('Contrasena del administrador de Azure SQL. Solo se usa si desplegarAzureSql es true.')
param sqlAdminPassword string = ''

param etiquetas object = {
  proyecto: 'riskstream'
  origen: 'tfp-peid-uni'
  entorno: 'academico'
  finops: 'apagar-cuando-no-se-use'
}

// ------------------------------------------------------------------- nombres
var sufijo = uniqueString(resourceGroup().id)
var nombreStorage = toLower('${prefijo}lake${substring(sufijo, 0, 4)}')
var nombreKeyVault = '${prefijo}-kv-${substring(sufijo, 0, 4)}'
var nombreDatabricks = '${prefijo}-dbw'
var nombreRgAdministrado = '${resourceGroup().name}-dbw-managed'
var nombreEventHubNs = '${prefijo}-ehns-${substring(sufijo, 0, 4)}'
var nombreSqlServer = '${prefijo}-sql-${substring(sufijo, 0, 4)}'
var nombreAdf = '${prefijo}-adf-${substring(sufijo, 0, 4)}'
var contenedores = ['bronze', 'silver', 'gold', 'checkpoints', 'scripts']

// ============================================================================
//  1. ADLS Gen2 — el corazon del lakehouse
//     isHnsEnabled habilita el espacio de nombres jerarquico: sin el, es Blob
//     Storage plano y no soporta operaciones de directorio ni ACL POSIX, que es
//     lo que distingue a Data Lake Storage Gen2 de un contenedor de blobs.
// ============================================================================
resource lake 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: nombreStorage
  location: ubicacion
  tags: etiquetas
  sku: {
    name: 'Standard_LRS' // LRS y no GRS: la replica geografica duplica el costo y no aporta a un trabajo academico
  }
  kind: 'StorageV2'
  properties: {
    isHnsEnabled: true
    accessTier: 'Hot'
    minimumTlsVersion: 'TLS1_2'
    allowBlobPublicAccess: false
    supportsHttpsTrafficOnly: true
    networkAcls: {
      defaultAction: 'Allow' // en produccion: Deny + private endpoint. Aqui encarece y complica el acceso desde Databricks
      bypass: 'AzureServices'
    }
    encryption: {
      services: {
        blob: { enabled: true, keyType: 'Account' }
        file: { enabled: true, keyType: 'Account' }
      }
      keySource: 'Microsoft.Storage'
    }
  }
}

resource servicioBlob 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: lake
  name: 'default'
  properties: {
    deleteRetentionPolicy: { enabled: true, days: 7 }
    isVersioningEnabled: false // el versionado multiplica el almacenamiento; Delta Lake ya da time travel
  }
}

resource contenedoresLake 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = [for c in contenedores: {
  parent: servicioBlob
  name: c
  properties: { publicAccess: 'None' }
}]

// Politica de ciclo de vida: implementa la retencion declarada en el marco de
// gobierno y ademas contiene el costo de almacenamiento de forma automatica.
resource politicaCicloVida 'Microsoft.Storage/storageAccounts/managementPolicies@2023-05-01' = {
  parent: lake
  name: 'default'
  properties: {
    policy: {
      rules: [
        {
          name: 'bronze-a-frio-30d'
          enabled: true
          type: 'Lifecycle'
          definition: {
            filters: { blobTypes: ['blockBlob'], prefixMatch: ['bronze/'] }
            actions: {
              baseBlob: {
                tierToCool: { daysAfterModificationGreaterThan: 30 }
                tierToArchive: { daysAfterModificationGreaterThan: 120 }
              }
            }
          }
        }
        {
          name: 'checkpoints-purga-14d'
          enabled: true
          type: 'Lifecycle'
          definition: {
            filters: { blobTypes: ['blockBlob'], prefixMatch: ['checkpoints/'] }
            actions: { baseBlob: { delete: { daysAfterModificationGreaterThan: 14 } } }
          }
        }
      ]
    }
  }
}

// ============================================================================
//  2. Key Vault — custodia la sal de tokenizacion de PII
//     La sal NO puede vivir en el codigo ni en el lake: si se filtra junto con
//     los tokens, la seudonimizacion se revierte y vuelve a ser dato personal.
// ============================================================================
resource keyVault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: nombreKeyVault
  location: ubicacion
  tags: etiquetas
  properties: {
    sku: { family: 'A', name: 'standard' }
    tenantId: subscription().tenantId
    enableRbacAuthorization: false
    enableSoftDelete: true
    softDeleteRetentionInDays: 7
    enablePurgeProtection: null
    accessPolicies: [
      {
        tenantId: subscription().tenantId
        objectId: objectIdAdmin
        permissions: {
          secrets: ['get', 'list', 'set', 'delete']
          keys: ['get', 'list', 'create']
        }
      }
    ]
  }
}

// ============================================================================
//  3. Azure Databricks — el motor de procesamiento distribuido
//     Nota: el tier Standard fue retirado en Azure (no se crean workspaces
//     nuevos desde el 01/04/2026), por lo que Premium es la unica opcion.
//     Premium incluye Unity Catalog, control de acceso por rol y logs de
//     auditoria, que son justamente los controles que exige el marco de gobierno.
//
//     El workspace en si NO tiene costo. El costo aparece solo cuando arranca
//     un cluster, y se factura por segundo.
// ============================================================================
resource databricks 'Microsoft.Databricks/workspaces@2024-05-01' = {
  name: nombreDatabricks
  location: ubicacion
  tags: etiquetas
  sku: { name: 'premium' }
  properties: {
    managedResourceGroupId: subscriptionResourceId('Microsoft.Resources/resourceGroups', nombreRgAdministrado)
    parameters: {
      enableNoPublicIp: { value: false } // true exige VNet injection: mas seguro, pero consume cuota de red y complica el laboratorio
    }
  }
}

// Access Connector: identidad administrada para que Databricks lea el lake sin
// claves. Es el mecanismo recomendado; el script de despliegue tambien deja
// configurada la ruta alternativa por clave de cuenta para entornos sin permisos
// de asignacion de roles (comun en suscripciones academicas restringidas).
resource accessConnector 'Microsoft.Databricks/accessConnectors@2024-05-01' = {
  name: '${prefijo}-dbw-connector'
  location: ubicacion
  tags: etiquetas
  identity: { type: 'SystemAssigned' }
  properties: {}
}

var rolStorageBlobDataContributor = subscriptionResourceId(
  'Microsoft.Authorization/roleDefinitions', 'ba92f5b4-2d11-453d-a403-e96b0029c9fe')

resource asignacionRolLake 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: lake
  name: guid(lake.id, accessConnector.id, rolStorageBlobDataContributor)
  properties: {
    roleDefinitionId: rolStorageBlobDataContributor
    principalId: accessConnector.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

// ============================================================================
//  4. Event Hubs (OPCIONAL) — equivalente gestionado de Kafka
//     El SKU Basic es compatible con el protocolo Kafka a nivel de AMQP pero
//     NO expone el endpoint Kafka: para Structured Streaming con el conector
//     Kafka se requiere Standard. Se usa Basic con el conector nativo de
//     Event Hubs, que es lo que cabe en el credito.
// ============================================================================
resource eventHubNs 'Microsoft.EventHub/namespaces@2024-01-01' = if (desplegarEventHubs) {
  name: nombreEventHubNs
  location: ubicacion
  tags: etiquetas
  sku: { name: 'Basic', tier: 'Basic', capacity: 1 }
  properties: { isAutoInflateEnabled: false, zoneRedundant: false }
}

resource eventHubTx 'Microsoft.EventHub/namespaces/eventhubs@2024-01-01' = if (desplegarEventHubs) {
  parent: eventHubNs
  name: 'tx-raw-v1'
  properties: {
    partitionCount: 2
    messageRetentionInDays: 1 // Basic solo admite 1 dia
  }
}

// ============================================================================
//  5. Azure SQL serverless (OPCIONAL) — capa de servicio para Power BI
//     Alternativa recomendada por costo: Power BI lee el Parquet de la capa Gold
//     directamente desde ADLS Gen2, con costo practicamente nulo.
//     Si se despliega, la pausa automatica a los 60 minutos evita el cargo
//     continuo: en pausa solo se paga el almacenamiento.
// ============================================================================
resource sqlServer 'Microsoft.Sql/servers@2023-08-01-preview' = if (desplegarAzureSql) {
  name: nombreSqlServer
  location: ubicacion
  tags: etiquetas
  properties: {
    administratorLogin: 'riskadmin'
    administratorLoginPassword: sqlAdminPassword
    minimalTlsVersion: '1.2'
    publicNetworkAccess: 'Enabled'
  }
}

resource sqlFirewallAzure 'Microsoft.Sql/servers/firewallRules@2023-08-01-preview' = if (desplegarAzureSql) {
  parent: sqlServer
  name: 'PermitirServiciosAzure'
  properties: { startIpAddress: '0.0.0.0', endIpAddress: '0.0.0.0' }
}

resource sqlDb 'Microsoft.Sql/servers/databases@2023-08-01-preview' = if (desplegarAzureSql) {
  parent: sqlServer
  name: 'riskstream_dwh'
  location: ubicacion
  tags: etiquetas
  sku: { name: 'GP_S_Gen5', tier: 'GeneralPurpose', family: 'Gen5', capacity: 1 }
  properties: {
    autoPauseDelay: 60          // pausa a los 60 min de inactividad
    minCapacity: json('0.5')    // escala hasta 0.5 vCore: el minimo facturable
    maxSizeBytes: 34359738368   // 32 GB
    zoneRedundant: false
    requestedBackupStorageRedundancy: 'Local'
  }
}

// ============================================================================
//  6. Azure Data Factory (OPCIONAL) — orquestacion visual
//     Databricks Workflows orquesta el mismo DAG sin costo adicional. ADF se
//     incluye solo por si la evaluacion exige una herramienta ETL grafica.
// ============================================================================
resource adf 'Microsoft.DataFactory/factories@2018-06-01' = if (desplegarDataFactory) {
  name: nombreAdf
  location: ubicacion
  tags: etiquetas
  identity: { type: 'SystemAssigned' }
  properties: {}
}

// ============================================================================
//  7. Presupuesto y alertas — el control que evita quedarse sin credito
//     Azure no corta el gasto automaticamente al llegar al tope: solo notifica.
//     Por eso el script de teardown es parte del entregable, no un extra.
// ============================================================================
resource presupuesto 'Microsoft.Consumption/budgets@2023-05-01' = {
  name: '${prefijo}-presupuesto'
  properties: {
    category: 'Cost'
    amount: topePresupuestoUSD
    timeGrain: 'Monthly'
    timePeriod: {
      startDate: '2026-09-01'
      endDate: '2027-09-01'
    }
    filter: {
      dimensions: {
        name: 'ResourceGroupName'
        operator: 'In'
        values: [resourceGroup().name]
      }
    }
    notifications: {
      alerta50: {
        enabled: true
        operator: 'GreaterThan'
        threshold: 50
        contactEmails: [correoAlertas]
        thresholdType: 'Actual'
      }
      alerta80: {
        enabled: true
        operator: 'GreaterThan'
        threshold: 80
        contactEmails: [correoAlertas]
        thresholdType: 'Actual'
      }
      alertaPronostico100: {
        enabled: true
        operator: 'GreaterThan'
        threshold: 100
        contactEmails: [correoAlertas]
        thresholdType: 'Forecasted' // avisa ANTES de gastarlo, no despues
      }
    }
  }
}

// ------------------------------------------------------------------- salidas
output storageAccountName string = lake.name
output storageDfsEndpoint string = 'abfss://<contenedor>@${lake.name}.dfs.core.windows.net/'
output keyVaultName string = keyVault.name
output keyVaultUri string = keyVault.properties.vaultUri
output databricksWorkspaceUrl string = 'https://${databricks.properties.workspaceUrl}'
output databricksWorkspaceId string = databricks.id
output accessConnectorId string = accessConnector.id
output accessConnectorPrincipalId string = accessConnector.identity.principalId
output eventHubNamespace string = desplegarEventHubs ? eventHubNs.name : 'no-desplegado'
output sqlServerFqdn string = desplegarAzureSql ? sqlServer.properties.fullyQualifiedDomainName : 'no-desplegado'
output dataFactoryName string = desplegarDataFactory ? adf.name : 'no-desplegado'
