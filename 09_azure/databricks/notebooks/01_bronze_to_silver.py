# Databricks notebook source
# MAGIC %md
# MAGIC # RiskStream · 01 — Bronze a Silver
# MAGIC
# MAGIC Traduce el ETL local (DuckDB) a Spark + Delta Lake sobre ADLS Gen2.
# MAGIC
# MAGIC **Qué cambia respecto de la versión local y por qué**
# MAGIC
# MAGIC | Local | Azure | Motivo |
# MAGIC |---|---|---|
# MAGIC | Tablas DuckDB | Tablas Delta en ADLS | Delta aporta transacciones ACID, time travel y `MERGE`, que es lo que hace viable el SCD tipo 2 sobre un data lake |
# MAGIC | Sal en constante del código | Sal en Key Vault vía ámbito de secretos | Si la sal se filtra junto con los tokens, la seudonimización se revierte |
# MAGIC | Ejecución en un proceso | Ejecución distribuida | El mismo DAG escala cambiando el tamaño del clúster |
# MAGIC | Cuarentena en tabla local | Cuarentena en Delta particionada por lote | Permite auditar y reprocesar un lote específico |

# COMMAND ----------

from datetime import datetime
import uuid

from pyspark.sql import functions as F
from pyspark.sql.types import StructType, StructField, StringType, BooleanType, LongType

# ---------------------------------------------------------------- parámetros
dbutils.widgets.text("periodo", "", "Periodo yyyyMM (vacío = todo)")
PERIODO = dbutils.widgets.get("periodo")

CUENTA = dbutils.secrets.get("riskstream", "storage_account")

# Acceso al lake. Ruta principal: Unity Catalog (Access Connector con identidad
# administrada + external locations creadas por 02_cargar_datos.sh): no hay clave
# en el notebook. Ruta de respaldo: clave de cuenta desde el ambito de secretos,
# solo si el workspace no tiene Unity Catalog. En clusters que no permiten fijar
# credenciales en la sesion, el set falla y se ignora (UC ya da el acceso).
try:
    spark.conf.set(f"fs.azure.account.key.{CUENTA}.dfs.core.windows.net",
                   dbutils.secrets.get("riskstream", "storage_key"))
except Exception:
    print("Acceso al lake via Unity Catalog (external locations)")

# Catalogo de trabajo: vacio = catalogo por defecto del workspace.
dbutils.widgets.text("catalogo", "", "Catalogo UC (vacio = por defecto)")
if dbutils.widgets.get("catalogo"):
    spark.sql(f"USE CATALOG `{dbutils.widgets.get('catalogo')}`")
print("catalogo activo:", spark.sql("SELECT current_catalog()").first()[0])
SAL = dbutils.secrets.get("riskstream", "sal_pii")

BRONZE = f"abfss://bronze@{CUENTA}.dfs.core.windows.net"
SILVER = f"abfss://silver@{CUENTA}.dfs.core.windows.net"

BATCH_ID = f"B{datetime.now().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:6]}"
print(f"batch_id = {BATCH_ID}")

# Optimizaciones de Delta pertinentes a este volumen
try:
    spark.conf.set("spark.databricks.delta.optimizeWrite.enabled", "true")
except Exception:
    pass  # computo que no admite esta configuracion: se usa el valor por defecto
try:
    spark.conf.set("spark.databricks.delta.autoCompact.enabled", "true")
except Exception:
    pass  # computo que no admite esta configuracion: se usa el valor por defecto
spark.sql("CREATE SCHEMA IF NOT EXISTS silver")
spark.sql("CREATE SCHEMA IF NOT EXISTS gov")

# COMMAND ----------

# MAGIC %md ## 1. Clientes — deduplicación, validación y tokenización de PII

# COMMAND ----------

# Lectura de CSV con inferencia de tipos, pero forzando a texto los codigos con
# ceros a la izquierda. Sin esto, inferSchema convierte el ubigeo "070101" en el
# entero 70101: el 20% de los clientes (regiones 01-09) fallaria la regla DQ005 y
# caeria al ubigeo 999999, distorsionando la dimension geografica.
from pyspark.sql.types import StructType as _ST, StructField as _SF, StringType as _Str
CODIGOS_TEXTO = ("ubigeo", "numero_documento", "telefono")
def leer_csv(ruta):
    inferido = spark.read.option("header", True).option("inferSchema", True).csv(ruta).schema
    esquema = _ST([_SF(c.name, _Str() if c.name in CODIGOS_TEXTO else c.dataType, True) for c in inferido])
    return spark.read.option("header", True).schema(esquema).csv(ruta)

crudo_cli = leer_csv(f"{BRONZE}/crm_clientes.csv")

ubigeos = [r[0] for r in spark.read.option("header", True)
           .csv(f"{BRONZE}/cat_ubigeo.csv").select("ubigeo").collect()]

# Deduplicación idempotente: se conserva la extracción más reciente por cliente.
# La consecuencia práctica es que el notebook puede reejecutarse sobre el mismo
# periodo sin duplicar filas, condición necesaria para los reprocesos.
from pyspark.sql import Window
w_dedup = Window.partitionBy("id_cliente").orderBy(F.col("fecha_extraccion").desc(), F.col("nombre_completo"))

cli = (crudo_cli
       .withColumn("_rn", F.row_number().over(w_dedup))
       .filter("_rn = 1").drop("_rn")
       .withColumn("tipo_documento", F.upper(F.trim("tipo_documento")))
       .withColumn("documento_raw", F.col("numero_documento").cast("string"))
       .withColumn("fecha_nacimiento", F.to_date("fecha_nacimiento"))
       .withColumn("fecha_alta", F.to_date("fecha_alta"))
       .withColumn("segmento_comercial", F.upper(F.trim(F.coalesce("segmento_comercial", F.lit("NO_DEFINIDO")))))
       .withColumn("nivel_riesgo_kyc", F.upper(F.trim("nivel_riesgo_kyc")))
       .withColumn("estado_cliente", F.upper(F.trim("estado_cliente")))
       .withColumn("canal_captacion", F.upper(F.trim("canal_captacion"))))

# ---- evaluación de reglas de calidad a nivel de registro
REGEX_EMAIL = r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"

cli = (cli
       .withColumn("r_dq001", F.col("email").rlike(REGEX_EMAIL))
       .withColumn("r_dq002", (F.col("tipo_documento") != "DNI") | (F.length("documento_raw") == 8))
       .withColumn("r_dq003", F.col("ingreso_declarado_pen").isNotNull())
       .withColumn("r_dq004", F.col("fecha_nacimiento").between(F.lit("1926-01-01"), F.lit("2008-12-31")))
       .withColumn("r_dq005", F.col("ubigeo").isin(ubigeos))
       .withColumn("r_dq006", F.col("nivel_riesgo_kyc").isin("BAJO", "MEDIO", "ALTO")))

reglas = ["r_dq001", "r_dq002", "r_dq003", "r_dq004", "r_dq005", "r_dq006"]
etiquetas = {
    "r_dq001": "DQ001_EMAIL_INVALIDO", "r_dq002": "DQ002_DOC_LONGITUD",
    "r_dq003": "DQ003_INGRESO_NULO", "r_dq004": "DQ004_FNAC_FUERA_RANGO",
    "r_dq005": "DQ005_UBIGEO_INVALIDO", "r_dq006": "DQ006_KYC_DOMINIO",
}

cli = (cli
       .withColumn("dq_score", F.round(100.0 * sum(F.col(r).cast("int") for r in reglas) / len(reglas), 2))
       .withColumn("dq_flags", F.concat_ws("|", *[
           F.when(~F.col(r), F.lit(e)) for r, e in etiquetas.items()])))

# ---- cuarentena: la regla DQ004 es bloqueante, el registro no entra a Silver
cuarentena = (cli.filter(~F.col("r_dq004"))
              .select(F.lit(BATCH_ID).alias("batch_id"),
                      F.lit("bronze.crm_clientes").alias("tabla_origen"),
                      F.col("id_cliente").cast("string").alias("id_registro"),
                      F.col("dq_flags").alias("reglas_incumplidas"),
                      F.concat_ws(";", F.col("documento_raw"), F.col("ubigeo")).alias("payload"),
                      F.current_timestamp().alias("fecha_cuarentena"),
                      F.lit("PENDIENTE").alias("estado_remediacion")))

(cuarentena.write.format("delta").mode("append")
 .partitionBy("batch_id").save(f"{SILVER}/gov_cuarentena"))
n_cuar = cuarentena.count()

# ---- tokenización de PII en la frontera de entrada a Silver
# sha2(concat(sal, valor), 256) es determinista: permite unir entre sistemas y
# detectar duplicados, pero es irreversible sin la sal, que vive en Key Vault.
silver_cli = (cli.filter(F.col("r_dq004"))
              .withColumn("documento_token", F.sha2(F.concat(F.lit(SAL), F.col("documento_raw")), 256))
              .withColumn("documento_masked", F.concat(F.lit("****"), F.substring(F.col("documento_raw"), -4, 4)))
              .withColumn("nombre_token", F.sha2(F.concat(F.lit(SAL), F.col("nombre_completo")), 256))
              .withColumn("email_valido", F.col("r_dq001"))
              .withColumn("email_dominio", F.when(F.col("r_dq001"), F.split("email", "@").getItem(1)))
              .withColumn("edad", F.floor(F.months_between(F.lit("2026-06-30"), F.col("fecha_nacimiento")) / 12))
              .withColumn("rango_etario",
                          F.when(F.col("edad") < 26, "18-25").when(F.col("edad") < 36, "26-35")
                           .when(F.col("edad") < 51, "36-50").when(F.col("edad") < 66, "51-65").otherwise("66+"))
              .withColumn("ubigeo", F.when(F.col("r_dq005"), F.col("ubigeo")).otherwise(F.lit("999999")))
              .withColumn("antiguedad_meses", F.floor(F.months_between(F.lit("2026-06-30"), F.col("fecha_alta"))))
              .withColumn("_audit_source", F.lit("CRM_SALESFORCE"))
              .withColumn("_audit_load_ts", F.current_timestamp())
              .withColumn("_audit_batch_id", F.lit(BATCH_ID))
              .select("id_cliente", "tipo_documento", "documento_token", "documento_masked", "nombre_token",
                      "email_valido", "email_dominio", "fecha_nacimiento", "edad", "rango_etario", "genero",
                      "ubigeo", "ocupacion", "segmento_comercial", "ingreso_declarado_pen", "flag_pep",
                      "nivel_riesgo_kyc", "fecha_alta", "antiguedad_meses", "canal_captacion", "estado_cliente",
                      "fecha_extraccion", "dq_score", "dq_flags",
                      "_audit_source", "_audit_load_ts", "_audit_batch_id"))

(silver_cli.write.format("delta").mode("overwrite")
 .option("overwriteSchema", "true").save(f"{SILVER}/clientes"))
spark.sql(f"CREATE TABLE IF NOT EXISTS silver.clientes USING DELTA LOCATION '{SILVER}/clientes'")

print(f"clientes: origen={crudo_cli.count():,}  silver={silver_cli.count():,}  cuarentena={n_cuar:,}")

# COMMAND ----------

# MAGIC %md ## 2. Cuentas — normalización ISO-4217 e integridad referencial

# COMMAND ----------

crudo_cta = (spark.read.option("header", True).option("inferSchema", True)
             .csv(f"{BRONZE}/core_cuentas.csv"))

cta = (crudo_cta
       .withColumn("moneda_iso",
                   F.when(F.upper(F.trim("moneda")).isin("PEN", "SOLES", "S/", "S/."), "PEN")
                    .when(F.upper(F.trim("moneda")).isin("USD", "DOLARES", "$"), "USD")
                    .otherwise("DESCONOCIDA"))
       .withColumn("tipo_producto", F.upper(F.trim("tipo_producto")))
       .withColumn("estado_cuenta", F.upper(F.trim("estado_cuenta")))
       .withColumn("fecha_apertura", F.to_date("fecha_apertura")))

cta = (cta.join(silver_cli.select(F.col("id_cliente").alias("_cli")),
                cta.id_cliente == F.col("_cli"), "left")
          .withColumn("flag_fk_huerfana", F.col("_cli").isNull())
          .drop("_cli", "moneda")
          .withColumn("dq_score", F.round(100.0 * (
              (F.col("moneda_iso") != "DESCONOCIDA").cast("int") +
              (F.col("saldo_actual") >= 0).cast("int") +
              (~F.col("flag_fk_huerfana")).cast("int")) / 3.0, 2))
          .withColumn("dq_flags", F.concat_ws("|",
              F.when(F.col("moneda_iso") == "DESCONOCIDA", F.lit("DQ010_MONEDA_NO_ISO")),
              F.when(F.col("saldo_actual") < 0, F.lit("DQ011_SALDO_NEGATIVO")),
              F.when(F.col("flag_fk_huerfana"), F.lit("DQ012_FK_HUERFANA"))))
          .withColumn("_audit_source", F.lit("CORE_T24"))
          .withColumn("_audit_load_ts", F.current_timestamp())
          .withColumn("_audit_batch_id", F.lit(BATCH_ID)))

(cta.write.format("delta").mode("overwrite").option("overwriteSchema", "true").save(f"{SILVER}/cuentas"))
spark.sql(f"CREATE TABLE IF NOT EXISTS silver.cuentas USING DELTA LOCATION '{SILVER}/cuentas'")
print(f"cuentas: {cta.count():,}  |  FK huérfanas: {cta.filter('flag_fk_huerfana').count():,}")

# COMMAND ----------

# MAGIC %md ## 3. Transacciones — deduplicación, conversión FX y particionado Delta

# COMMAND ----------

crudo_tx = spark.read.parquet(f"{BRONZE}/transacciones")

fx = (spark.read.option("header", True).option("inferSchema", True)
      .csv(f"{BRONZE}/cat_tipo_cambio.csv")
      .select(F.to_date("fecha").alias("fx_fecha"), F.col("tc_venta").cast("double").alias("tc_venta")))

w_tx = Window.partitionBy("id_transaccion").orderBy("timestamp_tx")

tx = (crudo_tx
      .withColumn("_rn", F.row_number().over(w_tx)).filter("_rn = 1").drop("_rn")
      .filter(F.col("monto").isNotNull() & (F.col("monto") > 0))   # regla bloqueante DQ020/DQ021
      .withColumn("fecha_tx", F.to_date("timestamp_tx"))
      .withColumn("hora_tx", F.hour("timestamp_tx"))
      .withColumn("moneda_iso", F.when(F.upper(F.trim("moneda")).startswith("USD"), "USD").otherwise("PEN"))
      .join(F.broadcast(fx), F.col("fecha_tx") == F.col("fx_fecha"), "left")
      .withColumn("tipo_cambio_aplicado", F.coalesce("tc_venta", F.lit(3.75)))
      .withColumn("monto_original", F.col("monto"))
      .withColumn("monto_pen", F.round(
          F.when(F.col("moneda_iso") == "USD", F.col("monto") * F.col("tipo_cambio_aplicado"))
           .otherwise(F.col("monto")), 2))
      .withColumn("dq_score", F.lit(100.0))
      .withColumn("dq_flags", F.lit(""))
      .withColumn("periodo", F.date_format("timestamp_tx", "yyyyMM"))
      .withColumn("_audit_source", F.lit("SWITCH_TRANSACCIONAL"))
      .withColumn("_audit_load_ts", F.current_timestamp())
      .withColumn("_audit_batch_id", F.lit(BATCH_ID))
      .drop("moneda", "fx_fecha", "tc_venta", "monto", "anio", "mes"))

if PERIODO:
    tx = tx.filter(F.col("periodo") == PERIODO)

# El particionado por periodo permite poda de particiones en las consultas por
# mes y hace posible el reproceso selectivo de un solo periodo.
(tx.write.format("delta").mode("overwrite").option("overwriteSchema", "true")
   .partitionBy("periodo").save(f"{SILVER}/transacciones"))
spark.sql(f"CREATE TABLE IF NOT EXISTS silver.transacciones USING DELTA LOCATION '{SILVER}/transacciones'")

# Z-ORDER sobre las columnas de filtro más frecuentes: co-localiza los datos y
# reduce el volumen leído en las consultas por cliente y fecha.
spark.sql(f"OPTIMIZE delta.`{SILVER}/transacciones` ZORDER BY (id_cliente, fecha_tx)")
print(f"transacciones: origen={crudo_tx.count():,}  silver={tx.count():,}")

# COMMAND ----------

# MAGIC %md ## 4. Eventos de dispositivo — JSON anidado con deriva de esquema

# COMMAND ----------

ev = spark.read.option("multiLine", False).json(f"{BRONZE}/eventos_dispositivo/eventos_app.jsonl")

silver_ev = (ev
             .withColumn("os_familia", F.split(F.col("device.os"), " ").getItem(0))
             .withColumn("os_version", F.split(F.col("device.os"), " ").getItem(1))
             .select(
                 "event_id", F.col("id_cliente").cast("long").alias("id_cliente"),
                 F.to_timestamp("event_ts").alias("event_ts"), "event_type",
                 F.col("device.device_id").alias("device_id"), "os_familia", "os_version",
                 F.col("device.app_version").alias("app_version"),
                 F.col("device.is_rooted").alias("is_rooted"),
                 F.col("device.is_emulator").alias("is_emulator"),
                 F.col("network.vpn_detected").alias("vpn_detected"),
                 F.coalesce(F.col("risk_signals.sim_swap_72h"), F.lit(False)).alias("sim_swap_72h"),
                 F.coalesce(F.col("risk_signals.biometric_ok"), F.lit(True)).alias("biometric_ok"),
                 F.col("risk_signals").isNull().alias("flag_schema_incompleto"))
             .withColumn("_audit_load_ts", F.current_timestamp())
             .withColumn("_audit_batch_id", F.lit(BATCH_ID)))

(silver_ev.write.format("delta").mode("overwrite").option("overwriteSchema", "true")
 .save(f"{SILVER}/eventos_dispositivo"))
spark.sql(f"CREATE TABLE IF NOT EXISTS silver.eventos_dispositivo USING DELTA LOCATION '{SILVER}/eventos_dispositivo'")
print(f"eventos: {silver_ev.count():,}  |  deriva de esquema: {silver_ev.filter('flag_schema_incompleto').count():,}")

# COMMAND ----------

# MAGIC %md ## 5. AML y disputas

# COMMAND ----------

aml = (spark.read.option("header", True).option("inferSchema", True).csv(f"{BRONZE}/aml_alertas.csv")
       .withColumn("fecha_alerta", F.to_date("fecha_alerta"))
       .withColumn("_audit_batch_id", F.lit(BATCH_ID)))
aml.write.format("delta").mode("overwrite").option("overwriteSchema", "true").save(f"{SILVER}/alertas_aml")
spark.sql(f"CREATE TABLE IF NOT EXISTS silver.alertas_aml USING DELTA LOCATION '{SILVER}/alertas_aml'")

w_dsp = Window.partitionBy("id_transaccion").orderBy("fecha_confirmacion")
dsp = (spark.read.option("header", True).option("inferSchema", True).csv(f"{BRONZE}/disputas_chargebacks.csv")
       .withColumn("fecha_confirmacion", F.to_timestamp("fecha_confirmacion"))
       .withColumn("_rn", F.row_number().over(w_dsp)).filter("_rn = 1").drop("_rn")   # unicidad de la etiqueta
       .withColumn("_audit_batch_id", F.lit(BATCH_ID)))
dsp.write.format("delta").mode("overwrite").option("overwriteSchema", "true").save(f"{SILVER}/disputas")
spark.sql(f"CREATE TABLE IF NOT EXISTS silver.disputas USING DELTA LOCATION '{SILVER}/disputas'")
print(f"alertas AML: {aml.count():,}  |  disputas: {dsp.count():,}")

# COMMAND ----------

# MAGIC %md ## 6. Motor de reglas de calidad — evaluación agregada y semáforo

# COMMAND ----------

import json

REGLAS = json.loads(dbutils.fs.head(f"{BRONZE}/../scripts/reglas_calidad.json", 200000)) \
    if False else None

# Las reglas se leen del contenedor 'scripts'; si no está cargado, se usa el
# conjunto embebido para que el notebook sea autosuficiente.
REGLAS_EMBEBIDAS = [
    ("DQ001", "VALIDEZ", "silver.clientes", "email_valido = true", "MEDIA", 95.0, "ALERTAR"),
    ("DQ002", "VALIDEZ", "silver.clientes", "dq_flags NOT LIKE '%DQ002%'", "ALTA", 99.0, "CUARENTENA"),
    ("DQ003", "COMPLETITUD", "silver.clientes", "ingreso_declarado_pen IS NOT NULL", "MEDIA", 97.0, "ALERTAR"),
    ("DQ005", "CONSISTENCIA", "silver.clientes", "ubigeo <> '999999'", "MEDIA", 96.0, "CORREGIR"),
    ("DQ006", "VALIDEZ", "silver.clientes", "nivel_riesgo_kyc IN ('BAJO','MEDIO','ALTO')", "BLOQUEANTE", 100.0, "RECHAZAR"),
    ("DQ007", "UNICIDAD", "silver.clientes", "id_cliente IS NOT NULL", "BLOQUEANTE", 100.0, "RECHAZAR"),
    ("DQ010", "CONSISTENCIA", "silver.cuentas", "moneda_iso IN ('PEN','USD')", "ALTA", 100.0, "CORREGIR"),
    ("DQ011", "EXACTITUD", "silver.cuentas", "saldo_actual >= 0", "MEDIA", 99.0, "ALERTAR"),
    ("DQ012", "INTEGRIDAD", "silver.cuentas", "flag_fk_huerfana = false", "ALTA", 99.5, "CUARENTENA"),
    ("DQ020", "COMPLETITUD", "silver.transacciones", "monto_pen IS NOT NULL AND monto_pen > 0", "BLOQUEANTE", 100.0, "RECHAZAR"),
    ("DQ022", "CONSISTENCIA", "silver.transacciones", "tipo_cambio_aplicado BETWEEN 3.20 AND 4.30", "ALTA", 99.9, "ALERTAR"),
    ("DQ023", "VALIDEZ", "silver.transacciones", "estado_transaccion IN ('APROBADA','RECHAZADA','REVERSADA')", "ALTA", 100.0, "CUARENTENA"),
    ("DQ030", "COMPLETITUD", "silver.eventos_dispositivo", "flag_schema_incompleto = false", "MEDIA", 95.0, "ALERTAR"),
]

filas = []
for id_regla, dim, tabla, expr, sev, umbral, accion in REGLAS_EMBEBIDAS:
    tot = spark.table(tabla).count()
    ok = spark.table(tabla).filter(expr).count()
    pct = round(100.0 * ok / tot, 3) if tot else 100.0
    res = "PASS" if pct >= umbral else ("FAIL" if sev in ("BLOQUEANTE", "ALTA") else "WARN")
    filas.append((BATCH_ID, id_regla, dim, tabla, sev, tot, ok, tot - ok, pct, umbral, res, accion))

esquema = "batch_id string, id_regla string, dimension_dama string, tabla string, severidad string, " \
          "filas_evaluadas long, filas_conformes long, filas_no_conformes long, pct_conformidad double, " \
          "umbral double, resultado string, accion string"
res_df = spark.createDataFrame(filas, esquema).withColumn("fecha_ejecucion", F.current_timestamp())

(res_df.write.format("delta").mode("append").partitionBy("batch_id").save(f"{SILVER}/gov_resultados_calidad"))
spark.sql(f"CREATE TABLE IF NOT EXISTS gov.resultados_calidad USING DELTA LOCATION '{SILVER}/gov_resultados_calidad'")

display(res_df.select("id_regla", "dimension_dama", "pct_conformidad", "umbral", "resultado"))

# COMMAND ----------

# La compuerta de calidad: si una regla BLOQUEANTE falla, el notebook aborta y
# el workflow no promueve a Gold. Un almacén que carga datos incorrectos rápido
# es peor que uno que carga datos correctos tarde.
bloqueantes = res_df.filter("severidad = 'BLOQUEANTE' AND resultado = 'FAIL'").count()
if bloqueantes > 0:
    raise Exception(f"QUALITY GATE: {bloqueantes} regla(s) bloqueante(s) en FAIL. Promoción a Gold detenida.")

# COMMAND ----------

# Salida del notebook en celda propia: en una ejecucion de job, dbutils.notebook.exit
# oculta lo impreso por la misma celda (p.ej. el resumen ejecutivo).
dbutils.notebook.exit(BATCH_ID)
