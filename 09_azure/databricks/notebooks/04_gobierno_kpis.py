# Databricks notebook source
# MAGIC %md
# MAGIC # RiskStream · 04 — Gobierno, KPIs y publicación
# MAGIC
# MAGIC Cierra el ciclo: materializa el catálogo de activos y el linaje como tablas Delta
# MAGIC consultables, calcula los KPIs de negocio y publica el conjunto para Power BI.
# MAGIC
# MAGIC **Por qué no se usa Microsoft Purview.** Purview Data Map se factura por unidad de
# MAGIC capacidad y hora de forma continua (del orden de USD 250 al mes con una sola unidad),
# MAGIC esté o no en uso. Consumiría el crédito estudiantil completo en menos de dos semanas
# MAGIC sin aportar nada que este catálogo no cubra para el alcance del trabajo. La decisión
# MAGIC correcta con un presupuesto de USD 100 es un catálogo propio en Delta más Unity
# MAGIC Catalog, que ya viene incluido en el tier Premium del workspace.

# COMMAND ----------

from pyspark.sql import functions as F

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

GOLD = f"abfss://gold@{CUENTA}.dfs.core.windows.net"
SILVER = f"abfss://silver@{CUENTA}.dfs.core.windows.net"
PUBLIC = f"{GOLD}/publicacion_powerbi"

spark.sql("CREATE SCHEMA IF NOT EXISTS gov")

# COMMAND ----------

# MAGIC %md ## 1. Catálogo de activos de información

# COMMAND ----------

CATALOGO = [
    ("BR-CLI-001", "BRONZE", "crm_clientes", "numero_documento", "Documento de identidad del titular",
     "RESTRINGIDO", True, "Art. 14.5 - ejecucion de relacion contractual", "CIFRADO_EN_REPOSO",
     "Gerencia de Riesgos", "Steward Clientes", "CRM_SALESFORCE", "ALTA", 120),
    ("BR-CLI-005", "BRONZE", "crm_clientes", "ingreso_declarado_pen", "Ingreso mensual declarado en onboarding",
     "RESTRINGIDO", True, "Art. 14.5 + Res. SBS 2660-2015", "AGREGACION_EN_BANDAS",
     "Oficial de Cumplimiento", "Steward Clientes", "CRM_SALESFORCE", "ALTA", 120),
    ("BR-CLI-006", "BRONZE", "crm_clientes", "flag_pep", "Marca de Persona Expuesta Politicamente",
     "RESTRINGIDO", True, "Res. SBS 2660-2015 Art. 32", "CONTROL_DE_ACCESO",
     "Oficial de Cumplimiento", "Steward Cumplimiento", "CRM_SALESFORCE", "ALTA", 120),
    ("BR-TX-002", "BRONZE", "transacciones", "latitud/longitud", "Geolocalizacion del punto de operacion",
     "CONFIDENCIAL", True, "Art. 5 - consentimiento explicito", "REDONDEO_3_DECIMALES",
     "Gerencia de Riesgos", "Steward Transaccional", "SWITCH", "MEDIA", 24),
    ("BR-EV-001", "BRONZE", "eventos_dispositivo", "device_id", "Identificador unico del dispositivo movil",
     "CONFIDENCIAL", True, "Art. 14.6 - interes legitimo (prevencion de fraude)", "TOKENIZACION",
     "Gerencia de Seguridad", "Steward Canales", "APP_MOBILE", "ALTA", 24),
    ("SI-CLI-001", "SILVER", "silver.clientes", "documento_token", "Token SHA-256 con sal en Key Vault",
     "INTERNO", False, "Dato seudonimizado - Art. 2.17", "TOKENIZACION",
     "Gerencia de Riesgos", "Data Engineer", "silver", "ALTA", 120),
    ("SI-CLI-002", "SILVER", "silver.clientes", "documento_masked", "Ultimos 4 digitos para verificacion",
     "CONFIDENCIAL", True, "Art. 14.5 - minimizacion", "MASKING",
     "Gerencia de Operaciones", "Steward Clientes", "silver", "MEDIA", 120),
    ("SI-TX-001", "SILVER", "silver.transacciones", "monto_pen", "Importe conformado a soles con TC SBS",
     "RESTRINGIDO", False, "Secreto bancario - Ley 26702 Art. 140", "CONTROL_DE_ACCESO",
     "Gerencia de Operaciones", "Steward Transaccional", "silver", "ALTA", 120),
    ("GO-DIM-002", "GOLD", "gold.dim_cliente", "banda_ingreso", "Ingreso agrupado en bandas",
     "INTERNO", False, "Art. 2.17 - disociacion por agregacion", "AGREGACION_EN_BANDAS",
     "Oficial de Cumplimiento", "Steward Clientes", "gold", "MEDIA", 120),
    ("GO-FAC-002", "GOLD", "gold.fact_transaccion", "score_riesgo", "Score 0-1 de riesgo de fraude",
     "RESTRINGIDO", False, "Art. 22 - decision automatizada revisable", "CONTROL_DE_ACCESO",
     "Gerencia de Riesgos", "Steward Fraude", "gold", "ALTA", 60),
    ("GO-FS-002", "GOLD", "gold.feature_store_tx", "f_n_clientes_x_disposit", "Titulares por dispositivo",
     "INTERNO", False, "Art. 14.6 - interes legitimo", "NINGUNA",
     "Gerencia de Seguridad", "Data Scientist", "gold", "ALTA", 24),
]

esquema_cat = ("id_activo string, capa string, tabla string, campo string, descripcion_negocio string, "
               "clasificacion string, contiene_pii boolean, base_legal string, tecnica_proteccion string, "
               "data_owner string, data_steward string, sistema_origen string, criticidad string, "
               "retencion_meses int")

cat = spark.createDataFrame(CATALOGO, esquema_cat).withColumn("_actualizado", F.current_timestamp())
cat.write.format("delta").mode("overwrite").option("overwriteSchema", True).save(f"{GOLD}/gov_catalogo")
spark.sql(f"CREATE TABLE IF NOT EXISTS gov.catalogo_activos USING DELTA LOCATION '{GOLD}/gov_catalogo'")

display(cat.groupBy("clasificacion")
        .agg(F.count("*").alias("activos"), F.sum(F.col("contiene_pii").cast("int")).alias("con_pii")))

# COMMAND ----------

# MAGIC %md ## 2. Linaje extremo a extremo

# COMMAND ----------

LINAJE = [
    ("L01", "CRM_SALESFORCE.crm_clientes", "silver.clientes", "DEDUP+TOKENIZACION+DQ", "nb_01", "BRONZE", "SILVER"),
    ("L02", "CORE_T24.core_cuentas", "silver.cuentas", "NORMALIZACION_ISO+FK_CHECK", "nb_01", "BRONZE", "SILVER"),
    ("L03", "SWITCH.transacciones", "silver.transacciones", "DEDUP+CONVERSION_FX", "nb_01", "BRONZE", "SILVER"),
    ("L04", "APP.eventos_app_jsonl", "silver.eventos_dispositivo", "FLATTEN_JSON+SCHEMA_DRIFT", "nb_01", "BRONZE", "SILVER"),
    ("L05", "silver.clientes + crm_clientes_cdc", "gold.dim_cliente", "SCD_TIPO_2_DELTA_MERGE", "nb_02", "SILVER", "GOLD"),
    ("L06", "silver.transacciones", "gold.fact_transaccion", "RANGE_JOIN_TEMPORAL", "nb_02", "SILVER", "GOLD"),
    ("L07", "silver.disputas", "gold.fact_transaccion.flag_fraude_confirmado", "ENRIQUECIMIENTO_ETIQUETA", "nb_02", "SILVER", "GOLD"),
    ("L08", "gold.fact_transaccion", "gold.agg_cliente_mes", "AGREGACION", "nb_02", "GOLD", "GOLD"),
    ("L09", "silver.transacciones + eventos", "gold.feature_store_tx", "WINDOW_FUNCTIONS_SPARK", "nb_03", "SILVER", "GOLD"),
    ("L10", "gold.feature_store_tx", "gold.fact_transaccion.score_riesgo", "SCORING_MERGE", "nb_03", "GOLD", "GOLD"),
]
lin = spark.createDataFrame(LINAJE, "id_linaje string, activo_origen string, activo_destino string, "
                                    "tipo_transformacion string, proceso string, capa_origen string, capa_destino string")
lin.write.format("delta").mode("overwrite").option("overwriteSchema", True).save(f"{GOLD}/gov_linaje")
spark.sql(f"CREATE TABLE IF NOT EXISTS gov.linaje USING DELTA LOCATION '{GOLD}/gov_linaje'")

# COMMAND ----------

# MAGIC %md ## 3. KPIs de negocio

# COMMAND ----------

fact = spark.read.format("delta").load(f"{GOLD}/fact_transaccion")
aml = spark.read.format("delta").load(f"{GOLD}/fact_alerta_aml")
tiempo = spark.read.format("delta").load(f"{GOLD}/dim_tiempo")
canal = spark.read.format("delta").load(f"{GOLD}/dim_canal")
hora = spark.read.format("delta").load(f"{GOLD}/dim_hora")
geo = spark.read.format("delta").load(f"{GOLD}/dim_geografia")

# Q01 · evolución mensual de la pérdida
q01 = (fact.join(F.broadcast(tiempo.select("sk_fecha", "periodo_yyyymm")), "sk_fecha")
       .groupBy("periodo_yyyymm")
       .agg(F.count("*").alias("n_transacciones"),
            F.round(F.sum("monto_pen"), 2).alias("monto_transado_pen"),
            F.sum(F.col("flag_fraude_confirmado").cast("int")).alias("n_fraudes"),
            F.round(F.sum("monto_perdida_pen"), 2).alias("perdida_pen"),
            F.round(F.avg("dias_deteccion"), 1).alias("dias_deteccion_prom"))
       .withColumn("bps_perdida", F.round(10000 * F.col("perdida_pen") / F.col("monto_transado_pen"), 2))
       .orderBy("periodo_yyyymm"))

# Q02 · matriz de riesgo canal × franja horaria
tasa_global = fact.agg(F.avg(F.col("flag_fraude_confirmado").cast("int"))).collect()[0][0]
q02 = (fact.join(F.broadcast(canal), "sk_canal").join(F.broadcast(hora), "sk_hora")
       .groupBy("canal", "tipo_canal", "franja_horaria")
       .agg(F.count("*").alias("n_tx"),
            F.avg(F.col("flag_fraude_confirmado").cast("int")).alias("tasa"),
            F.round(F.sum("monto_perdida_pen"), 2).alias("perdida_pen"))
       .filter("n_tx > 500")
       .withColumn("tasa_fraude_pct", F.round(100 * F.col("tasa"), 4))
       .withColumn("lift", F.round(F.col("tasa") / F.lit(tasa_global), 2))
       .drop("tasa").orderBy(F.desc("lift")))

# Q03 · eficiencia del motor AML
q03 = (aml.groupBy("regla_disparada")
       .agg(F.count("*").alias("n_alertas"),
            F.sum(F.col("flag_ros_reportado").cast("int")).alias("n_ros"),
            F.round(100 * F.avg(F.col("flag_falso_positivo").cast("int")), 2).alias("tasa_fp_pct"),
            F.round(F.sum("costo_investigacion_pen"), 2).alias("costo_total_pen"),
            F.round(F.avg("dias_resolucion"), 1).alias("dias_resolucion_prom"))
       .withColumn("costo_por_ros_pen", F.round(F.col("costo_total_pen") / F.col("n_ros"), 2))
       .orderBy(F.desc("costo_por_ros_pen")))

# Q06 · redes de mulas
dev = spark.read.format("delta").load(f"{GOLD}/dim_dispositivo")
q06 = (fact.join(dev.filter("flag_dispositivo_compartido"), "sk_dispositivo")
       .groupBy("device_id", "n_clientes_asociados")
       .agg(F.count("*").alias("n_tx"), F.round(F.sum("monto_pen"), 2).alias("monto_total_pen"),
            F.sum(F.col("flag_fraude_confirmado").cast("int")).alias("n_fraudes"))
       .withColumn("tasa_fraude_pct", F.round(100 * F.col("n_fraudes") / F.col("n_tx"), 3))
       .orderBy(F.desc("n_fraudes")).limit(20))

# Q07 · concentración geográfica
q07 = (fact.join(F.broadcast(geo), "sk_geografia")
       .groupBy("departamento", "macrorregion")
       .agg(F.count("*").alias("n_tx"), F.countDistinct("sk_cliente").alias("n_clientes"),
            F.round(F.sum("monto_pen"), 2).alias("monto_pen"),
            F.round(100 * F.avg(F.col("flag_fraude_confirmado").cast("int")), 4).alias("tasa_fraude_pct"))
       .orderBy(F.desc("tasa_fraude_pct")))

for nombre, df in [("q01_evolucion_mensual", q01), ("q02_matriz_canal_hora", q02),
                   ("q03_eficiencia_aml", q03), ("q06_redes_mulas", q06),
                   ("q07_geografia", q07)]:
    df.write.format("delta").mode("overwrite").option("overwriteSchema", True).save(f"{PUBLIC}/{nombre}")
    # Copia en CSV (un solo archivo por conjunto): Power BI la lee con el conector
    # ADLS Gen2 -> "Combinar archivos", sin necesitar un SQL Warehouse encendido.
    (df.coalesce(1).write.mode("overwrite").option("header", True)
       .csv(f"{PUBLIC}_csv/{nombre}"))
    print(f"publicado: {nombre}  (delta + csv)")

display(q01)

# COMMAND ----------

# MAGIC %md ## 4. Resumen ejecutivo

# COMMAND ----------

r = fact.agg(F.count("*").alias("n_tx"),
             F.round(F.sum("monto_pen") / 1e6, 1).alias("monto_mm"),
             F.sum(F.col("flag_fraude_confirmado").cast("int")).alias("n_fraude"),
             F.round(F.sum("monto_perdida_pen"), 0).alias("perdida")).collect()[0]

b = fact.filter("banda_riesgo IS NOT NULL")
rev = b.filter("banda_riesgo IN ('ALTO','CRITICO')")
a = aml.agg(F.round(F.sum("costo_investigacion_pen"), 0).alias("costo"),
            F.round(F.sum(F.when(F.col("flag_falso_positivo"), F.col("costo_investigacion_pen")).otherwise(0)), 0)
             .alias("costo_fp")).collect()[0]

perdida_interceptable = rev.agg(F.sum("monto_perdida_pen")).collect()[0][0] or 0
ahorro = (perdida_interceptable * 0.60 + a["costo_fp"] * 0.35) * (12.0 / 18.0)

print("=" * 66)
print(" RESUMEN EJECUTIVO · RiskStream en Azure")
print("=" * 66)
print(f"  Volumen procesado : {r['n_tx']:,} transacciones | S/ {r['monto_mm']:,.1f} MM")
print(f"  Fraude confirmado : {r['n_fraude']:,} casos | pérdida S/ {r['perdida']:,.0f}")
print(f"  Motor de scoring  : fricción en {100*rev.count()/b.count():.2f}% de las tx")
print(f"  Costo AML         : S/ {a['costo']:,.0f} (S/ {a['costo_fp']:,.0f} en falsos positivos)")
print(f"  Ahorro anualizado : S/ {ahorro:,.0f} (escenario conservador)")
print("=" * 66)

# COMMAND ----------

# Salida del notebook en celda propia: en una ejecucion de job, dbutils.notebook.exit
# oculta lo impreso por la misma celda (p.ej. el resumen ejecutivo).
dbutils.notebook.exit("OK")
