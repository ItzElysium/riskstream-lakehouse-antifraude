# RiskStream en Azure — Guía de implementación

**Contexto:** despliegue del lakehouse antifraude sobre una suscripción **Azure for Students**
(USD 100 de crédito por 12 meses, renovable mientras se mantenga la condición de estudiante,
sin tarjeta de crédito).

---

## 1. La restricción que define todo el diseño

El crédito es de USD 100 y **Azure no corta el gasto cuando se agota el presupuesto: solo envía
alertas**. Si un clúster queda encendido un fin de semana, el crédito se va y la suscripción se
deshabilita. Por eso la arquitectura en la nube no es una traducción literal de la versión local:
cada componente se eligió por el par *capacidad / costo por hora ociosa*.

**Regla de diseño aplicada:** todo recurso con cargo fijo por hora está detrás de un interruptor
y viene **apagado por defecto**. Solo se enciende el día de la demostración.

### Servicios descartados y por qué

| Servicio | Por qué se descartó | Qué se usa en su lugar |
|---|---|---|
| **Microsoft Purview** | El Data Map se factura por unidad de capacidad y hora de forma continua, esté o no en uso (del orden de USD 250/mes con una sola unidad). Consumiría el crédito completo en menos de dos semanas | Catálogo propio en tablas Delta (`gov.catalogo_activos`, `gov.linaje`) + Unity Catalog, ya incluido en el tier Premium del workspace |
| **Synapse dedicated SQL pool** | El nivel más bajo (DW100c) cuesta del orden de USD 1.20/hora aunque no se consulte | Databricks SQL sobre Delta, o Power BI leyendo Parquet directo del lake |
| **Azure SQL provisionado** | Cargo continuo por vCore | Azure SQL **serverless** con pausa automática, y solo si se exige SQL (viene desactivado) |
| **Event Hubs Standard** | ~USD 22/mes por unidad de rendimiento | Event Hubs **Basic** (~USD 11/mes) y solo el día de la demo de streaming |
| **Databricks Standard** | Microsoft bloqueó la creación de workspaces Standard el 01/04/2026 y migra los existentes a Premium el 01/10/2026 | **Premium** es la única opción. No es un problema: aporta Unity Catalog, control de acceso por rol y logs de auditoría, que son justamente los controles del marco de gobierno |

---

## 2. Arquitectura en Azure

```
   ORIGEN LOCAL                        AZURE                              CONSUMO
 ┌──────────────────┐        ┌─────────────────────────────┐        ┌──────────────────┐
 │ generar_fuentes  │        │  ADLS Gen2 (HNS habilitado) │        │  Power BI        │
 │ 6 fuentes, 307MB │───────▶│   bronze/ silver/ gold/     │───────▶│  Desktop / Web   │
 │ az storage       │  carga │   checkpoints/ scripts/     │ Parquet│  (import mode)   │
 └──────────────────┘        └──────────────┬──────────────┘        └──────────────────┘
                                             │ abfss://
                             ┌───────────────▼──────────────┐
                             │  Azure Databricks (Premium)  │
                             │  job cluster efímero,        │
                             │  nodo único, VM spot,        │
                             │  autoterminación 15 min      │
                             │                              │
                             │  nb01 bronze→silver + calidad│
                             │  nb02 silver→gold + SCD2     │
                             │  nb03 feature store (Spark)  │
                             │  nb04 gobierno + KPIs        │
                             └───────────────┬──────────────┘
                                             │ secretos
                             ┌───────────────▼──────────────┐
                             │  Key Vault: sal de           │
                             │  tokenización de PII         │
                             └──────────────────────────────┘

  OPCIONALES (apagados por defecto)
   Event Hubs Basic → demo de streaming    Azure SQL serverless → capa SQL
   Data Factory → orquestación visual      (Databricks Workflows ya orquesta sin costo)
```

### Equivalencias entre la versión local y la de Azure

| Componente local | Equivalente en Azure | Qué cambia en el código |
|---|---|---|
| Parquet en disco | ADLS Gen2 con espacio de nombres jerárquico | Rutas `abfss://contenedor@cuenta.dfs.core.windows.net` |
| Tablas DuckDB | Tablas **Delta Lake** | `MERGE INTO` para el SCD2, `OPTIMIZE ... ZORDER`, time travel |
| `ASOF JOIN` de DuckDB | Unión de rango con `hint("range_join", 30)` | Spark no tiene ASOF; sin la sugerencia la unión degenera en *nested loop* |
| Sal en constante del código | Ámbito de secretos sobre Key Vault | `dbutils.secrets.get("riskstream", "sal_pii")` |
| Spark local `local[*]` | Job cluster de Databricks | Mismo DAG; cambia el paralelismo |
| DAG de Airflow | Databricks Workflows | Sin costo adicional de orquestación |
| Cuarentena en DuckDB | Delta particionado por lote | Permite auditar y reprocesar un lote específico |

---

## 3. Modelo de costos

Precios de referencia para `eastus2` en modalidad pago por uso. **Verificar siempre en la
calculadora oficial antes de desplegar: las tarifas cambian.**

### Costo de una ejecución completa del pipeline

| Concepto | Cálculo | Costo |
|---|---|---|
| DBU (Jobs Compute, Premium) | 0.75 DBU × USD 0.30/DBU-h × 0.42 h | ≈ USD 0.09 |
| VM `Standard_DS3_v2` spot | ≈ USD 0.07/h × 0.42 h | ≈ USD 0.03 |
| Lectura/escritura ADLS Gen2 | ~50 000 operaciones | ≈ USD 0.01 |
| **Total por corrida completa** | ~25 min de clúster | **≈ USD 0.13** |

### Costo mensual según patrón de uso

| Escenario | Detalle | Costo mensual |
|---|---|---|
| **Mínimo (recomendado)** | Almacenamiento siempre encendido + 8 ejecuciones manuales | **≈ USD 3** |
| **Desarrollo activo** | + clúster interactivo 2 h/día durante 10 días | ≈ USD 12 |
| **Con streaming (día de demo)** | + Event Hubs Basic prorrateado 3 días | ≈ USD 4 adicionales |
| **Con Azure SQL serverless** | 0.5 vCore, 2 h/día efectivas | ≈ USD 16 adicionales |
| **Escenario de descuido** | Clúster interactivo olvidado un fin de semana | **≈ USD 35 en 48 h** |

**Conclusión operativa:** con el patrón mínimo el crédito de USD 100 alcanza para más de dos años.
El único riesgo real es el clúster olvidado, y contra eso actúan tres controles que ya están en el
código: política de clúster con autoterminación obligatoria, uso de VM spot y alerta de presupuesto
por pronóstico (avisa *antes* de gastar, no después).

### Costos de almacenamiento (siempre encendidos)

| Recurso | Volumen | Costo mensual |
|---|---|---|
| ADLS Gen2 caliente | ~500 MB (bronze + silver + gold) | ≈ USD 0.01 |
| Key Vault | 3 secretos, pocas operaciones | ≈ USD 0.01 |
| Workspace de Databricks | Sin clúster encendido | **USD 0.00** |

La política de ciclo de vida del Bicep mueve `bronze/` a nivel frío a los 30 días y a archivo a los
120, y purga los checkpoints a los 14 días. Implementa la retención declarada en el marco de
gobierno y además contiene el costo de forma automática.

---

## 4. Despliegue paso a paso

### 4.1 Requisitos previos

```bash
# Azure CLI
curl -sL https://aka.ms/InstallAzureCLIDeb | sudo bash     # Debian/Ubuntu
# macOS: brew install azure-cli   |   Windows: winget install Microsoft.AzureCLI

# Databricks CLI y utilidades
pip install databricks-cli
sudo apt-get install -y jq            # macOS: brew install jq

az login
az account show --query name -o tsv   # confirmar "Azure for Students"
```

### 4.2 Verificar la cuota de núcleos

Este es el punto donde más despliegues fallan, y el error que devuelve Databricks **no menciona la
cuota**: el clúster simplemente nunca arranca.

```bash
az vm list-usage --location eastus2 \
  --query "[?contains(localName,'Standard DSv2 Family')].{limite:limit,uso:currentValue}" -o table
```

Se necesitan al menos **4 núcleos** de la familia DSv2. Si el límite es menor:
Portal → Suscripción → *Uso + cuotas* → filtrar por *Compute* → solicitar aumento. En suscripciones
académicas suele aprobarse en minutos. Alternativa: cambiar de región.

### 4.3 Ejecutar el despliegue

```bash
cd 09_azure/scripts

./01_desplegar_infra.sh rskuni01 tucorreo@uni.edu.pe   # 3-6 min
./02_cargar_datos.sh    rskuni01                        # 5-15 min según conexión
./03_crear_job.sh       rskuni01 tucorreo@uni.edu.pe

# ejecutar el pipeline
databricks jobs run-now --job-id <JOB_ID>
```

**Qué hace cada script**

| Script | Acciones |
|---|---|
| `01_desplegar_infra.sh` | Valida la suscripción y la cuota, crea el grupo de recursos, despliega el Bicep (lake, Key Vault, Databricks, Access Connector, presupuesto con 3 alertas) y guarda las salidas |
| `02_cargar_datos.sh` | Genera la capa bronze si falta, crea la sal de tokenización en Key Vault, sube bronze a ADLS, configura el ámbito de secretos de Databricks, importa los 4 notebooks y crea la política de clúster |
| `03_crear_job.sh` | Crea el workflow con las 4 tareas encadenadas sobre un único clúster efímero |
| `99_eliminar_todo.sh` | Respalda la capa de publicación y elimina todo. **Ejecutarlo al terminar la sustentación** |

### 4.4 Conectar Power BI

**Opción recomendada (costo prácticamente nulo):** Power BI Desktop → *Obtener datos* →
*Azure Data Lake Storage Gen2* → URL `https://<cuenta>.dfs.core.windows.net/gold/publicacion_powerbi`
→ modo *Import*. Los cinco conjuntos publicados por el notebook 04 ya vienen agregados y pesan pocos MB.

**Opción con conexión viva:** conector *Azure Databricks*, que requiere un SQL Warehouse encendido
(desde ~USD 0.22/hora en el tamaño mínimo). Solo tiene sentido si se necesita DirectQuery.

---

## 5. Controles de costo implementados

| Control | Dónde está | Qué evita |
|---|---|---|
| Política de clúster con nodo único | `politica_cluster_estudiante.json` | Crear por error un clúster multinodo |
| Autoterminación 10–30 min, obligatoria | Misma política | El clúster olvidado encendido |
| VM spot con reserva de respaldo | Misma política y el job | Reduce el costo de cómputo entre 60% y 80% |
| Un solo clúster efímero para las 4 tareas | `job_riskstream.json` | Pagar 4 arranques de clúster en vez de uno |
| Programación en PAUSA por defecto | `job_riskstream.json` | Ejecuciones nocturnas no deseadas |
| Alerta de presupuesto por **pronóstico** | `main.bicep` | Avisa antes de gastar, no después |
| Recursos costosos apagados por defecto | Parámetros del Bicep | Event Hubs, SQL y ADF solo si se activan |
| Ciclo de vida del almacenamiento | `main.bicep` | Crecimiento indefinido del lake |
| Script de eliminación total | `99_eliminar_todo.sh` | El único corte real del gasto |

**Verificar el gasto en cualquier momento:**

```bash
az consumption usage list --start-date 2026-09-01 --end-date 2026-09-30 \
  --query "[].{recurso:instanceName, costo:pretaxCost}" -o table
```

---

## 6. Decisiones de seguridad y sus concesiones

Este es un entorno académico y algunas decisiones se apartan de lo que se haría en producción.
Conviene declararlo antes de que lo pregunte el jurado.

| Decisión tomada | Lo correcto en producción | Por qué se hizo así |
|---|---|---|
| Acceso al lake con clave de cuenta en un ámbito de secretos | Access Connector con identidad administrada + Unity Catalog | Las suscripciones académicas suelen carecer del permiso `Microsoft.Authorization/roleAssignments/write`. El Bicep **sí crea** el Access Connector y la asignación de rol; si falla, la ruta por clave funciona igual |
| `publicNetworkAccess: Enabled` en el lake | Private Endpoint + `defaultAction: Deny` | Un Private Endpoint cuesta ~USD 7.30/mes por endpoint y exige VNet injection en Databricks, que consume cuota de red |
| `enableNoPublicIp: false` en Databricks | VNet injection con IP privada | Requiere una VNet dedicada y más cuota de la disponible |
| Sal de tokenización sin rotación automática | Rotación trimestral automatizada con Event Grid | El procedimiento está documentado en el marco de gobierno; automatizarlo excede el alcance |

La decisión que **no** se relajó: la PII sigue tokenizada en la frontera Bronze → Silver, y la sal
vive en Key Vault, nunca en el código ni en el lake. Es el control que protege al titular del dato,
y es innegociable independientemente del presupuesto.

---

## 7. Solución de problemas frecuentes

| Síntoma | Causa probable | Solución |
|---|---|---|
| El clúster queda en *Pending* y luego falla | Cuota de núcleos insuficiente | Verificar `az vm list-usage`; solicitar aumento o cambiar de región |
| `QuotaExceeded` al desplegar Databricks | Cuota regional agotada | Cambiar `ubicacion` a `eastus` o `centralus` |
| `AuthorizationFailed` en el rol del Access Connector | La suscripción no permite asignar roles | Es esperado: continuar, el script usa la ruta por clave de cuenta |
| `Operation returned an invalid status 'Forbidden'` al leer el lake | Secreto `storage_key` desactualizado | Reejecutar `02_cargar_datos.sh` |
| El notebook 02 tarda más de una hora | Falta la sugerencia `range_join` | Verificar que `.hint("range_join", 30)` esté presente en la unión con `dim_cliente` |
| `Job cluster` arranca en 8–10 min | Normal en la primera ejecución | Las siguientes arrancan en 3–5 min por caché de imagen |
| El crédito baja más rápido de lo previsto | Clúster interactivo encendido | `databricks clusters list`; terminar los que estén activos |
| El presupuesto no envía alertas | La fecha de inicio del Bicep es anterior a hoy | Ajustar `startDate` en el recurso `presupuesto` |

---

## 8. Qué demostrar el día de la sustentación

Un recorrido de cinco minutos que evidencia el trabajo real:

1. **Portal de Azure** → grupo de recursos con los componentes desplegados y el presupuesto con
   las tres alertas configuradas.
2. **Databricks → Workflows** → ejecutar el job y mostrar el grafo de las 4 tareas con sus
   dependencias, incluyendo cómo la compuerta de calidad aborta el pipeline si falla una regla
   bloqueante.
3. **Notebook 01** → la tabla de resultados de calidad con el semáforo por regla.
4. **Notebook 02** → consultar `gold.dim_cliente` filtrando un `id_cliente` con dos versiones,
   para mostrar el SCD tipo 2 funcionando sobre Delta.
5. **Delta time travel** → `DESCRIBE HISTORY gold.fact_transaccion` y una consulta
   `VERSION AS OF`, que es la prueba de auditabilidad que ningún data lake sin Delta puede ofrecer.
6. **Power BI** → el tablero leyendo la publicación desde el lake.

Terminar ejecutando `99_eliminar_todo.sh` frente al jurado es un buen cierre: demuestra que se
entiende que la disciplina de costos forma parte de la ingeniería, no es un detalle administrativo.

---

## 9. Estructura de los archivos

```
09_azure/
├── infra/
│   └── main.bicep                          IaC completo con interruptores de costo
├── scripts/
│   ├── 01_desplegar_infra.sh               despliegue + validación de cuota
│   ├── 02_cargar_datos.sh                  carga a ADLS + secretos + notebooks
│   ├── 03_crear_job.sh                     workflow de Databricks
│   └── 99_eliminar_todo.sh                 respaldo y eliminación total
├── databricks/
│   ├── notebooks/
│   │   ├── 01_bronze_to_silver.py          ingesta, calidad DAMA, tokenización PII
│   │   ├── 02_silver_to_gold.py            Kimball, SCD2 con MERGE, range join
│   │   ├── 03_feature_store.py             24 features, score, propagación al hecho
│   │   └── 04_gobierno_kpis.py             catálogo, linaje, KPIs, publicación
│   ├── politica_cluster_estudiante.json    control de costo por política
│   └── job_riskstream.json                 workflow de 4 tareas
└── DEPLOY_AZURE.md                         este documento
```
