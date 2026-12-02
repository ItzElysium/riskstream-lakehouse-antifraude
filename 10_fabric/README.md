# RiskStream en Microsoft Fabric

Misma solución antifraude y AML, migrada de **Azure Databricks** a **Microsoft Fabric**: OneLake, Lakehouse con esquemas, notebooks de Spark, pipeline de Data Factory y Power BI en modo **Direct Lake**.

El objetivo de esta migración es mostrar que la lógica de ingeniería (calidad, SCD2, feature store sin *data leakage*, tokenización de PII) es portable. Lo que cambia es la plataforma: almacenamiento, orquestación, seguridad y consumo.

---

## Arquitectura en Fabric

```
                         Workspace de Fabric: ws-riskstream
 ┌────────────────────────────────────────────────────────────────────────────────┐
 │  Pipeline de Data Factory: pl_riskstream_batch                                 │
 │   [00 generar bronze] → [01 bronze→silver] → [02 silver→gold] → [03 features] → [04 gobierno] │
 │                              │ quality gate: si falla, el pipeline se detiene  │
 │                                                                                │
 │  Lakehouse lh_riskstream (OneLake, esquemas habilitados)                       │
 │   Files/bronze/          CSV · Parquet particionado · JSONL                    │
 │   Tables/silver/         clientes, cuentas, transacciones, eventos, aml, disputas │
 │   Tables/gold/           modelo estrella Kimball + SCD2 + feature_store_tx      │
 │   Tables/gov/            resultados_calidad, cuarentena, catalogo_activos, linaje │
 │   Tables/pbi/            conjuntos publicados para negocio                      │
 │        │                                                                       │
 │        ├── SQL analytics endpoint  (T-SQL de solo lectura sobre las tablas)    │
 │        └── Modelo semántico Direct Lake → Informe de Power BI                  │
 └────────────────────────────────────────────────────────────────────────────────┘
```

## Databricks vs. Fabric: qué cambió y por qué

| Aspecto | Azure Databricks (versión original) | Microsoft Fabric (esta versión) | Comentario |
|---|---|---|---|
| Almacenamiento | ADLS Gen2 con contenedores bronze/silver/gold | **OneLake**, un solo Lakehouse con esquemas | Sin cuentas de almacenamiento, sin claves y sin *external locations* que configurar |
| Catálogo | Unity Catalog + `CREATE TABLE … LOCATION` | Registro automático de toda tabla Delta en `Tables/<esquema>/` | Menos código de infraestructura en los notebooks |
| Infraestructura | Bicep + Key Vault + Access Connector + roles | Workspace + capacidad (F SKU) | En Fabric no hay IaC de red ni de almacenamiento para este caso |
| Cómputo | Job cluster efímero de nodo único (spot) | Spark *starter pool* de la capacidad | Arranque en segundos; se paga la capacidad, no la VM |
| Parámetros | `dbutils.widgets` | Celda de **parámetros** del notebook | El pipeline la sobrescribe en cada ejecución |
| Secretos | Ámbito de secretos respaldado por Key Vault | `notebookutils.credentials.getSecret(<Key Vault>, …)` | Misma bóveda, distinta API |
| Orquestación | Databricks Workflows (JSON del job) | Pipeline de **Data Factory** | Dependencias "al completar correctamente" y reintentos por actividad |
| Formato | Delta + Z-ORDER | Delta + Z-ORDER + **V-Order** | V-Order optimiza la lectura de Power BI en Direct Lake |
| Consumo BI | CSV publicado en ADLS + Power Query | Modelo semántico **Direct Lake** | Power BI lee las tablas Delta sin importar ni duplicar datos |
| SQL | Databricks SQL Warehouse (costo por hora) | **SQL analytics endpoint** incluido | Consultas T-SQL sobre gold sin cómputo adicional |
| Gobierno | Catálogo y linaje propios en Delta | Lo mismo + linaje nativo del workspace | Fabric muestra el linaje pipeline → Lakehouse → modelo → informe |

Los notebooks se convirtieron con [`tools/convertir_a_fabric.py`](tools/convertir_a_fabric.py). El script toma los notebooks de Databricks y aplica estos cambios de forma reproducible, sin editar a mano.

---

## Guía de implementación paso a paso

### 0. Requisitos
- Cuenta de **trabajo o de estudios** de Microsoft (las cuentas personales tipo Gmail no sirven para Fabric).
- **Prueba gratuita de Fabric (60 días)**: entra a [app.fabric.microsoft.com](https://app.fabric.microsoft.com) → foto de perfil → **Start trial**. Si no aparece la opción, tu organización tiene las pruebas desactivadas.
- La prueba no se puede extender por cuenta propia. Al terminar, los notebooks y pipelines quedan inactivos y los datos se borran a los 7 días. Por eso conviene conectar **Git integration** (paso 7) desde el inicio.

### 1. Workspace y Lakehouse
1. **Workspaces → New workspace** → nombre `ws-riskstream` → en *Advanced*, elegir la capacidad **Trial**.
2. **New item → Lakehouse** → nombre `lh_riskstream` → activar **Lakehouse schemas**.

### 2. Importar los notebooks
1. En el workspace: **Import → Notebook → From this computer** → seleccionar los 5 archivos de [`notebooks/`](notebooks).
2. Abrir cada notebook → panel **Lakehouses** → **Add** → `lh_riskstream` (que quede como *default*).

### 3. Generar la capa Bronze
Ejecutar **`00_generar_bronze`**: descarga el generador desde este repositorio y escribe unos 300 MB en `Files/bronze` (alrededor de 3 minutos). Con `N_TX = 300000` se hace una prueba rápida.

### 4. Ejecutar el ETL a mano (primera vez)
Ejecutar en orden `01_bronze_to_silver` → `02_silver_to_gold` → `03_feature_store` → `04_gobierno_kpis`.
Al terminar, en el Lakehouse se ven los esquemas `silver`, `gold`, `gov` y `pbi` con sus tablas.

### 5. Orquestar con un pipeline de Data Factory
1. **New item → Data pipeline** → `pl_riskstream_batch`.
2. Agregar 4 actividades **Notebook** (01, 02, 03, 04) unidas con la flecha verde **On success**.
3. En la actividad 01, en *Base parameters*: `PERIODO` (String, vacío). En la 03: `MODO` = `incremental`, `LOOKBACK_DIAS` = `31`.
4. Configurar 1 reintento por actividad y un tiempo máximo de 1 hora.
5. **Run**. Si una regla bloqueante falla, el notebook 01 lanza una excepción y el pipeline **no promueve a Gold**: es el *quality gate*.
6. *(Opcional)* **Schedule**: ejecución diaria a la 01:00.

### 6. Power BI en Direct Lake
1. En el Lakehouse: **New semantic model** → nombre `sm_riskstream` → seleccionar las tablas `gold.fact_transaccion`, `gold.fact_alerta_aml`, `gold.dim_tiempo`, `gold.dim_hora`, `gold.dim_canal`, `gold.dim_geografia`, `gold.dim_cliente` y `gold.dim_dispositivo`.
2. Relaciones (muchos a uno, filtro simple):
   - `fact_transaccion[sk_fecha]` → `dim_tiempo[sk_fecha]`
   - `fact_transaccion[sk_hora]` → `dim_hora[sk_hora]`
   - `fact_transaccion[sk_canal]` → `dim_canal[sk_canal]`
   - `fact_transaccion[sk_geografia]` → `dim_geografia[sk_geografia]`
   - `fact_transaccion[sk_cliente]` → `dim_cliente[sk_cliente]`
   - `fact_transaccion[sk_dispositivo]` → `dim_dispositivo[sk_dispositivo]`
   - `fact_alerta_aml[sk_fecha]` → `dim_tiempo[sk_fecha]`
3. Crear las medidas de [`powerbi/medidas_direct_lake.dax`](powerbi/medidas_direct_lake.dax).
4. **New report**: tarjetas (Transacciones, Pérdida, % Falsos positivos AML, Lift), línea mensual de pérdida, matriz canal × franja horaria y mapa por departamento.

### 7. Git integration (que nada se pierda al terminar la prueba)
**Workspace settings → Git integration → GitHub** → este repositorio, rama `main`, carpeta `10_fabric/workspace`. Fabric versiona los notebooks, el pipeline, el modelo semántico y el informe como código.

### 8. Evidencias para el portafolio
Capturas sugeridas para `10_fabric/evidencias/`: el Lakehouse con los esquemas, el pipeline ejecutado en verde, la tabla `gov.resultados_calidad`, el modelo semántico con sus relaciones, el informe Direct Lake y la vista de **linaje** del workspace.

---

## Archivos

| Archivo | Qué hace |
|---|---|
| `notebooks/00_generar_bronze.ipynb` | Genera las 6 fuentes sintéticas en `Files/bronze` |
| `notebooks/01_bronze_to_silver.ipynb` | Ingesta, 16 reglas de calidad DAMA, cuarentena, tokenización de PII y *quality gate* |
| `notebooks/02_silver_to_gold.ipynb` | Dimensiones, SCD tipo 2 con `MERGE`, unión temporal, hechos y agregados |
| `notebooks/03_feature_store.ipynb` | 24 *features* con ventanas sin fuga de información futura, score y `MERGE` del score a los hechos |
| `notebooks/04_gobierno_kpis.ipynb` | Catálogo de activos, linaje, KPIs y publicación en `pbi` |
| `powerbi/medidas_direct_lake.dax` | Medidas DAX del modelo semántico |
| `tools/convertir_a_fabric.py` | Conversor reproducible Databricks → Fabric |
| `tools/fabric_local.py` | Ejecuta los notebooks de Fabric en local (PySpark + Delta) simulando `notebookutils` |

## Validación local

Antes de usar la capacidad de Fabric, los 4 notebooks se ejecutaron de punta a punta en local con PySpark 3.5 + Delta Lake 3.2 ([`tools/fabric_local.py`](tools/fabric_local.py)), sobre un dataset reducido (30 mil transacciones). Resultado: 6 tablas en `silver`, 13 en `gold`, 4 en `gov` y 5 en `pbi`; quality gate en PASS; feature store con lift de 5.7× en esa muestra.

```bash
pip install pyspark==3.5.3 delta-spark==3.2.0 pandas pyarrow
python 01_generacion/generar_fuentes.py --tx 30000 --clientes 3000 --eventos 8000 --out /tmp/onelake/lh_riskstream/Files/bronze
python -c "import sys; sys.path.insert(0,'10_fabric/tools'); import fabric_local as fl; [fl.ejecutar(f'10_fabric/notebooks/{n}.ipynb') for n in ['01_bronze_to_silver','02_silver_to_gold','03_feature_store','04_gobierno_kpis']]"
```
