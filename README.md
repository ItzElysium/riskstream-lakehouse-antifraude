# RiskStream — Lakehouse antifraude y AML en Azure Databricks

**Lakehouse analítico para detectar fraude transaccional y monitorear lavado de activos (AML) en una fintech de pagos peruana.**

![Azure](https://img.shields.io/badge/Azure-ADLS%20Gen2%20·%20Key%20Vault%20·%20Bicep-0078D4?logo=microsoftazure&logoColor=white)
![Databricks](https://img.shields.io/badge/Azure%20Databricks-Unity%20Catalog%20·%20Workflows-FF3621?logo=databricks&logoColor=white)
![Delta Lake](https://img.shields.io/badge/Delta%20Lake-Medallion-00ADD4)
![PySpark](https://img.shields.io/badge/PySpark-3.5-E25A1C?logo=apachespark&logoColor=white)
![Airflow](https://img.shields.io/badge/Airflow-DAG-017CEE?logo=apacheairflow&logoColor=white)
![Power BI](https://img.shields.io/badge/Power%20BI-Tablero-F2C811?logo=powerbi&logoColor=black)
![Microsoft Fabric](https://img.shields.io/badge/Microsoft%20Fabric-OneLake%20·%20Direct%20Lake-117865?logo=microsoftfabric&logoColor=white)
![DuckDB](https://img.shields.io/badge/DuckDB-DWH%20local-FFF000?logo=duckdb&logoColor=black)

Trabajo de Fin de Programa del **II Programa de Especialización en Ingeniería de Datos — Universidad Nacional de Ingeniería (UNI), 2026**.
Implementado de punta a punta en **Microsoft Azure** (ADLS Gen2 · Azure Databricks · Unity Catalog · Delta Lake · Power BI).

![Tablero de riesgo en Power BI](powerbi/tablero_riskstream.png)

---

## 1. El problema

Una fintech peruana con **60 mil clientes** y **2 millones de transacciones** en 18 meses:

- pierde **S/ 1.76 MM por fraude** (53.5 bps del monto transado), detectado en promedio **38 días después**, vía chargeback;
- gasta **S/ 1.86 MM** investigando alertas AML, de las cuales el **77.8 % son falsos positivos**;
- tiene la información repartida en **6 sistemas** con formatos, calidad y granularidad distintos.

**Objetivo de negocio:** reducir la pérdida por fraude y el costo de investigación AML sin aumentar la fricción sobre el cliente legítimo.
**Objetivo de ingeniería de datos:** un lakehouse que unifique las 6 fuentes, garantice calidad y trazabilidad (Ley 29733 de Protección de Datos Personales y Res. SBS 2660-2015) e industrialice una *feature store* que alimente el análisis batch y el scoring casi en tiempo real.

---

## 2. Arquitectura

![Arquitectura implementada en Azure](docs/figuras/fig_arquitectura_azure_implementada.png)

```
   FUENTES OPERACIONALES                 LAKEHOUSE (Medallion)                    CONSUMO
 ┌──────────────────────────────┐   ┌──────────────────────────────────┐   ┌──────────────────┐
 │ CRM Salesforce      CSV +CDC │──▶│ BRONZE  crudo, inmutable         │   │ Power BI         │
 │ Core bancario T24   CSV      │──▶│   │  ETL 01 · quality gate        │   │ tablero riesgo   │
 │ Switch transaccional PARQUET │──▶│ SILVER  conformado, PII tokenizada│──▶│ Motor decisión   │
 │ App móvil (eventos) JSONL    │──▶│   │  ETL 02 · Kimball + SCD2      │   │ APROBAR/OTP/     │
 │ AML legado          CSV      │──▶│ GOLD    modelo estrella           │   │ BLOQUEAR         │
 │ Disputas/chargebacks CSV     │──▶│         + feature store (Spark)   │   │ Modelos ML       │
 └──────────────────────────────┘   │ GOV     catálogo · reglas ·       │   │ Reportes UIF/SBS │
 Kafka tx.raw.v1 ──Structured──────▶│         linaje · cuarentena       │   └──────────────────┘
          Streaming (5 min + watermark)└──────────────────────────────────┘
```

**Patrón Lambda.** La rama batch (Spark, nocturna) calcula features históricas. La rama streaming (Structured Streaming) puntúa con un objetivo de latencia < 3 s p95, usando ventanas con *watermark* y un *join stream–static* contra el perfil histórico. Ambas comparten la misma lógica de score, lo que evita diferencias entre entrenamiento y producción.

### En Azure (despliegue real)

| Componente | Servicio | Detalle |
|---|---|---|
| Infraestructura como código | **Bicep** + Azure CLI | Storage, Key Vault, Databricks Premium y roles en un solo despliegue |
| Data Lake | **ADLS Gen2** (HNS) | Contenedores `bronze/ silver/ gold/ checkpoints/` |
| Gobierno y seguridad | **Unity Catalog** + **Key Vault** | Credencial de almacenamiento, *external locations* y la sal de tokenización como *secret* |
| Procesamiento | **Azure Databricks** (Delta Lake) | 4 notebooks orquestados en un **Workflow** con un único *job cluster* efímero |
| FinOps | Política de clúster | Nodo único, instancias *spot* con *fallback* y auto-terminación: todo cabe en el crédito de Azure for Students |
| Consumo | **Power BI** | Power Query (`fnLeer.m`) leyendo la capa Gold desde ADLS Gen2 |

![Workflow de Databricks completado](docs/evidencias/07_e07_pipeline_ok.png)

### También en Microsoft Fabric

La misma solución está migrada a **Microsoft Fabric**: OneLake, Lakehouse con esquemas, pipeline de Data Factory y Power BI en **Direct Lake**. La carpeta [`10_fabric/`](10_fabric) incluye los notebooks convertidos, la guía paso a paso y una tabla comparativa **Databricks vs. Fabric** con lo que cambió y por qué.

---

## 3. Resultados

| Métrica | Valor |
|---|---|
| Transacciones procesadas | **1,992,937** (S/ 328.3 MM) |
| Fraude confirmado | 12,393 casos · pérdida S/ 1,757,233 · 53.53 bps |
| Score de riesgo (baseline explicable) | Con fricción en el 3.0 % de las transacciones captura el 11.9 % del fraude · **lift 3.9×** |
| Alertas AML | 25,000 · 77.8 % falsos positivos · S/ 330,820 desperdiciados |
| Historización SCD2 | 7,011 versiones históricas sobre 59,771 clientes |
| Calidad de datos | Conformidad promedio **99.15 %** · 16 reglas DAMA · 1 en FAIL |
| Cuarentena | 229 registros retenidos por fecha de nacimiento fuera de rango |
| Red de mulas detectada | 85 dispositivos compartidos por más de 3 clientes |
| Tiempo del pipeline local | ~3.5 min (generación 2 min + ETL 40 s + Spark 137 s) |

**Ahorro anualizado estimado (escenario conservador): S/ 187,653.** Supone interceptar el 60 % de la pérdida marcada como ALTO/CRÍTICO y reducir 35 % el costo de falsos positivos AML.

![Resultados](docs/figuras/fig10_resultados.png)

---

## 4. Decisiones técnicas clave

- **ASOF JOIN temporal contra la SCD Tipo 2.** Cada transacción se asocia a la versión del cliente vigente *ese día*, no a la actual. Evita el sesgo retrospectivo que inflaría cualquier modelo entrenado sobre la tabla de hechos. ([figura](docs/figuras/fig05_scd2.png))
- **Prevención de fuga de información (*data leakage*) en la feature store.** Las 24 features usan `rangeBetween(..., -1)` y excluyen la fila actual. Es el error más común en feature stores de fraude y la razón por la que un modelo con AUC 0.95 en desarrollo cae a 0.60 en producción. ([figura](docs/figuras/fig06_ventanas_features.png))
- **Tokenización en la frontera Bronze → Silver.** El documento completo nunca sale de Bronze. La capa analítica trabaja con un token SHA-256 con sal (permite *joins*, no permite reidentificar sin la sal, que vive en Key Vault) y con el ingreso agregado en bandas. ([figura](docs/figuras/fig07_gobierno_pii.png))
- **Quality gate bloqueante.** Si una regla crítica falla, el workflow se detiene antes de promover a Gold. Un DWH que carga datos malos rápido es peor que uno que carga datos buenos tarde. ([figura](docs/figuras/fig04_flujo_calidad.png))
- **Carga incremental con *look-back* de 31 días.** Procesa un mes por iteración leyendo los 31 días previos, para que las ventanas de 30 días estén completas. La memoria queda acotada: el mismo código corre en una laptop y en un clúster.
- **Linaje de extremo a extremo** y Delta *time travel* para auditoría. ([figura](docs/figuras/fig11_linaje.png))

---

## 5. Gobierno de datos

- **16 reglas de calidad** sobre las 6 dimensiones DAMA (validez, completitud, unicidad, consistencia, exactitud, integridad): [`06_gobierno/reglas_calidad.json`](06_gobierno/reglas_calidad.json)
- **Catálogo de datos** con clasificación, PII, base legal y retención: [`06_gobierno/catalogo_datos.csv`](06_gobierno/catalogo_datos.csv)
- **Marco de gobierno** con matriz RACI, políticas, ciclo de vida y ética algorítmica (Art. 22 de la Ley 29733): [`06_gobierno/marco_gobierno_datos.md`](06_gobierno/marco_gobierno_datos.md)

---

## 6. Estructura del repositorio

```
riskstream-lakehouse-antifraude/
├── 01_generacion/       generar_fuentes.py — genera las 6 fuentes sintéticas con defectos y fraude inyectados
├── 02_datalake/
│   └── bronze_muestra/  muestra de 100 filas por fuente (el dataset completo se regenera)
├── 03_modelo/           ddl_lakehouse.sql — DDL de los esquemas bronze/silver/gold/gov
├── 04_etl/              ETL 01 bronze→silver · ETL 02 silver→gold (Kimball + SCD2) · carga de feature store
├── 05_bigdata/          spark_feature_store.py (24 features) · spark_streaming_scoring.py
├── 06_gobierno/         reglas de calidad · catálogo · marco de gobierno
├── 07_analitica/        9 consultas de negocio + KPIs + salidas CSV para Power BI
├── 08_orquestacion/     dag_riskstream.py — DAG de Apache Airflow
├── 09_azure/
│   ├── infra/           main.bicep — infraestructura como código
│   ├── scripts/         despliegue, carga, creación del job y eliminación total
│   ├── databricks/      4 notebooks + definición del Workflow + política de clúster
│   └── DEPLOY_AZURE.md  guía de despliegue y decisiones de costo
├── 10_fabric/           versión Microsoft Fabric: notebooks, pipeline, Direct Lake y guía
├── powerbi/             fnLeer.m (Power Query) + tablero exportado
└── docs/
    ├── TFP_RiskStream_UNI_2026.pdf     monografía completa
    ├── Manual_Implementacion_Azure.pdf manual paso a paso
    ├── Presentacion_RiskStream.pdf     presentación
    ├── figuras/                        diagramas de arquitectura, modelo, calidad, linaje
    └── evidencias/                     capturas de la ejecución en Azure
```

---

## 7. Cómo ejecutarlo

### Opción A — Local (sin costo)

```bash
pip install duckdb pyarrow pandas numpy pyspark==3.5.3

cd 01_generacion   && python3 generar_fuentes.py --tx 2000000   # ~2 min, genera ~300 MB en 02_datalake/bronze
cd ../04_etl       && python3 etl_01_bronze_to_silver.py        # ~20 s
                      python3 etl_02_silver_to_gold.py          # ~19 s
cd ../05_bigdata   && python3 spark_feature_store.py            # ~137 s
cd ../04_etl       && python3 etl_04_carga_feature_store.py     # ~5 s
cd ../06_gobierno  && python3 catalogo_datos.py
cd ../07_analitica && python3 kpis_negocio.py                   # KPIs + CSV para Power BI
```

Demo de streaming sin clúster Kafka:

```bash
cd 05_bigdata && python3 spark_streaming_scoring.py --modo archivo --lotes 3
```

> La sal de tokenización se lee de la variable de entorno `RISKSTREAM_SALT`. Si no existe, se usa un valor de demostración, válido solo para datos sintéticos.

### Opción B — Azure (Azure for Students)

Desde Azure Cloud Shell, siguiendo [`09_azure/DEPLOY_AZURE.md`](09_azure/DEPLOY_AZURE.md):

```bash
./01_desplegar_infra.sh <prefijo> <correo>   # Bicep: ADLS Gen2, Key Vault, Databricks Premium (3–6 min)
./02_cargar_datos.sh    <prefijo>            # sube bronze, configura Unity Catalog, secretos y notebooks
./03_crear_job.sh       <prefijo> <correo>   # crea el Workflow de 4 tareas
./99_eliminar_todo.sh   <prefijo>            # elimina todo al terminar para no consumir crédito
```

---

## 8. Limitaciones y siguientes pasos

- Los datos son **sintéticos**, con patrones de fraude inyectados de forma controlada. Reproducen la estructura y la dificultad del problema real, pero no reemplazan datos de producción.
- El score es un **baseline de reglas ponderadas**, elegido por ser explicable y auditable. El siguiente paso natural es un modelo de *gradient boosting* sobre la misma feature store, que debería superar el lift de 3.9×.
- Kafka se demuestra en modo archivo por restricciones del entorno; el código de producción ya está escrito y solo cambia la fuente del `readStream`.

---

## Autor

**Roy Tomas Coronado** — Data Engineer · 10+ años en banca y telecom (SQL, PySpark, Databricks, Azure, Data Quality)
[LinkedIn](https://www.linkedin.com/in/roy-tomas-coronado-526892327/)

> Todos los datos del repositorio son sintéticos. No contiene información de clientes reales ni de ninguna entidad financiera.
