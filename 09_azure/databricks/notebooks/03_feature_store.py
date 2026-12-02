# Databricks notebook source
# MAGIC %md
# MAGIC # RiskStream · 03 — Feature store distribuida
# MAGIC
# MAGIC Mismo DAG de transformaciones que la versión local, con tres cambios propios de Azure:
# MAGIC
# MAGIC - Escribe en **Delta** particionado por periodo, no en Parquet suelto: habilita `MERGE`
# MAGIC   para el reproceso incremental y *time travel* para auditar qué features vio el modelo.
# MAGIC - **Z-ORDER** por `id_cliente`: la feature store se consulta casi siempre por cliente,
# MAGIC   y la co-localización reduce el volumen leído.
# MAGIC - El modo incremental existe por la misma razón que en local (memoria acotada) pero
# MAGIC   en el clúster también reduce el costo: menos DBU-segundo por ejecución.
# MAGIC
# MAGIC **Anti fuga de información futura:** todas las ventanas usan `rangeBetween(..., -1)`,
# MAGIC es decir excluyen la fila actual. Es la causa más común de que un modelo de fraude con
# MAGIC excelente desempeño en desarrollo se degrade al pasar a producción.

# COMMAND ----------

import time
from pyspark.sql import functions as F, Window

dbutils.widgets.dropdown("modo", "incremental", ["incremental", "full"], "Modo de carga")
dbutils.widgets.text("lookback_dias", "31", "Días de re-proceso")

MODO = dbutils.widgets.get("modo")
LOOKBACK = int(dbutils.widgets.get("lookback_dias"))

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

SILVER = f"abfss://silver@{CUENTA}.dfs.core.windows.net"
GOLD = f"abfss://gold@{CUENTA}.dfs.core.windows.net"
RUTA_FS = f"{GOLD}/feature_store_tx"

SEG_1H, SEG_24H, SEG_7D, SEG_30D = 3600, 86400, 604800, 2592000

COLUMNAS_SALIDA = [
    "id_transaccion", "id_cliente", "timestamp_tx", "fecha_tx",
    "f_tx_ult_1h", "f_tx_ult_24h", "f_tx_ult_7d", "f_monto_ult_24h_pen", "f_monto_ult_7d_pen",
    "f_monto_prom_30d", "f_monto_std_30d", "f_zscore_monto", "f_ratio_monto_vs_prom",
    "f_seg_desde_tx_previa", "f_km_desde_tx_previa", "f_velocidad_kmh", "f_flag_geo_imposible",
    "f_dispositivo_nuevo", "f_n_clientes_x_disposit", "f_sim_swap_72h", "f_rooted_o_emulador",
    "f_login_fallidos_24h", "f_contraparte_nueva", "f_n_contrapartes_30d",
    "score_riesgo", "banda_riesgo", "y_fraude",
]

# COMMAND ----------

def construir_features(tx, dev_agg, login_fail, dsp):
    w_ord = Window.partitionBy("id_cliente").orderBy("ts")
    w_1h = Window.partitionBy("id_cliente").orderBy("ts").rangeBetween(-SEG_1H, -1)
    w_24h = Window.partitionBy("id_cliente").orderBy("ts").rangeBetween(-SEG_24H, -1)
    w_7d = Window.partitionBy("id_cliente").orderBy("ts").rangeBetween(-SEG_7D, -1)
    w_30d = Window.partitionBy("id_cliente").orderBy("ts").rangeBetween(-SEG_30D, -1)

    df = (tx
          # ---------- VELOCIDAD
          .withColumn("f_tx_ult_1h", F.count("*").over(w_1h))
          .withColumn("f_tx_ult_24h", F.count("*").over(w_24h))
          .withColumn("f_tx_ult_7d", F.count("*").over(w_7d))
          .withColumn("f_monto_ult_24h_pen", F.coalesce(F.sum("monto_pen").over(w_24h), F.lit(0.0)))
          .withColumn("f_monto_ult_7d_pen", F.coalesce(F.sum("monto_pen").over(w_7d), F.lit(0.0)))
          # ---------- DESVIACIÓN respecto del propio historial del cliente
          .withColumn("f_monto_prom_30d", F.avg("monto_pen").over(w_30d))
          .withColumn("f_monto_std_30d", F.stddev("monto_pen").over(w_30d))
          .withColumn("f_zscore_monto",
                      F.when(F.col("f_monto_std_30d") > 0,
                             (F.col("monto_pen") - F.col("f_monto_prom_30d")) / F.col("f_monto_std_30d"))
                       .otherwise(F.lit(0.0)))
          .withColumn("f_ratio_monto_vs_prom",
                      F.when(F.col("f_monto_prom_30d") > 0,
                             F.col("monto_pen") / F.col("f_monto_prom_30d")).otherwise(F.lit(1.0)))
          # ---------- GEO-VELOCIDAD (haversine contra la operación anterior)
          .withColumn("lat_prev", F.lag("latitud").over(w_ord))
          .withColumn("lon_prev", F.lag("longitud").over(w_ord))
          .withColumn("ts_prev", F.lag("ts").over(w_ord))
          .withColumn("f_seg_desde_tx_previa", F.col("ts") - F.col("ts_prev"))
          .withColumn("f_km_desde_tx_previa",
                      F.when(F.col("lat_prev").isNull(), F.lit(0.0)).otherwise(
                          F.lit(6371.0) * F.acos(F.least(F.lit(1.0),
                              F.sin(F.radians("latitud")) * F.sin(F.radians("lat_prev")) +
                              F.cos(F.radians("latitud")) * F.cos(F.radians("lat_prev")) *
                              F.cos(F.radians("longitud") - F.radians("lon_prev"))))))
          .withColumn("f_velocidad_kmh",
                      F.when(F.col("f_seg_desde_tx_previa") > 60,
                             F.col("f_km_desde_tx_previa") / (F.col("f_seg_desde_tx_previa") / 3600.0))
                       .otherwise(F.lit(0.0)))
          .withColumn("f_flag_geo_imposible",
                      (F.col("f_velocidad_kmh") > 900) & (F.col("f_km_desde_tx_previa") > 100))
          # ---------- IDENTIDAD y RED
          .withColumn("dev_prev", F.collect_set("id_dispositivo").over(w_30d))
          .withColumn("f_dispositivo_nuevo",
                      F.when(F.col("dev_prev").isNull(), F.lit(True))
                       .otherwise(~F.array_contains(F.col("dev_prev"), F.col("id_dispositivo"))))
          .withColumn("cp_prev", F.collect_set("id_contraparte").over(w_30d))
          .withColumn("f_n_contrapartes_30d", F.coalesce(F.size("cp_prev"), F.lit(0)))
          .withColumn("f_contraparte_nueva",
                      F.when(F.col("id_contraparte").isNull(), F.lit(False))
                       .when(F.col("cp_prev").isNull(), F.lit(True))
                       .otherwise(~F.array_contains(F.col("cp_prev"), F.col("id_contraparte"))))
          .drop("dev_prev", "cp_prev", "lat_prev", "lon_prev", "ts_prev"))

    df = (df.join(F.broadcast(dev_agg), df.id_dispositivo == dev_agg.device_id, "left")
            .withColumn("f_rooted_o_emulador",
                        (F.coalesce(F.col("rooted"), F.lit(0)) + F.coalesce(F.col("emu"), F.lit(0))) > 0)
            .withColumn("f_sim_swap_72h", F.coalesce(F.col("simswap"), F.lit(0)) == 1)
            .withColumn("f_n_clientes_x_disposit", F.coalesce(F.col("n_cli_dev"), F.lit(1)))
            .drop("device_id", "rooted", "emu", "simswap", "n_cli_dev"))

    df = (df.withColumn("fecha_tx", F.to_date("timestamp_tx"))
            .join(F.broadcast(login_fail),
                  (F.col("id_cliente") == F.col("lf_id_cliente")) & (F.col("fecha_tx") == F.col("lf_fecha")), "left")
            .drop("lf_id_cliente", "lf_fecha")
            .withColumn("f_login_fallidos_24h", F.coalesce(F.col("f_login_fallidos_24h"), F.lit(0))))

    return (df.join(F.broadcast(dsp), "id_transaccion", "left")
              .withColumn("y_fraude", F.coalesce(F.col("y_fraude"), F.lit(False))))


def aplicar_score(df):
    """Score por reglas ponderadas: línea base explicable y mecanismo de contingencia
    cuando el servicio de inferencia no responde (continuidad operativa exigida por
    el área de cumplimiento, y explicabilidad exigida por el Art. 22 de la Ley 29733)."""
    score = (F.lit(0.0)
             + F.when(F.col("f_flag_geo_imposible"), 30).otherwise(0)
             + F.when(F.col("f_n_clientes_x_disposit") > 3, 25).otherwise(0)
             + F.when(F.col("f_sim_swap_72h"), 18).otherwise(0)
             + F.when(F.col("f_zscore_monto") > 4, 15).when(F.col("f_zscore_monto") > 2.5, 8).otherwise(0)
             + F.when(F.col("f_tx_ult_1h") >= 6, 12).when(F.col("f_tx_ult_1h") >= 3, 5).otherwise(0)
             + F.when(F.col("pais_operacion") != "PER", 14).otherwise(0)
             + F.when(F.hour("timestamp_tx").between(0, 5), 9).otherwise(0)
             + F.when(F.col("f_rooted_o_emulador"), 8).otherwise(0)
             + F.when(F.col("f_dispositivo_nuevo"), 6).otherwise(0)
             + F.when(F.col("f_login_fallidos_24h") >= 3, 6).otherwise(0)
             + F.when(F.col("f_contraparte_nueva"), 4).otherwise(0))
    return (df.withColumn("score_riesgo", F.least(F.lit(100.0), score) / 100.0)
              .withColumn("banda_riesgo",
                          F.when(F.col("score_riesgo") >= 0.50, "CRITICO")
                           .when(F.col("score_riesgo") >= 0.32, "ALTO")
                           .when(F.col("score_riesgo") >= 0.16, "MEDIO").otherwise("BAJO")))


def redondear(df):
    for c, d in [("f_monto_ult_24h_pen", 2), ("f_monto_ult_7d_pen", 2), ("f_monto_prom_30d", 2),
                 ("f_monto_std_30d", 2), ("f_zscore_monto", 4), ("f_ratio_monto_vs_prom", 4),
                 ("f_km_desde_tx_previa", 3), ("f_velocidad_kmh", 3), ("score_riesgo", 4)]:
        df = df.withColumn(c, F.round(F.col(c), d))
    return df

# COMMAND ----------

t0 = time.time()

tx_all = (spark.read.format("delta").load(f"{SILVER}/transacciones")
          .select("id_transaccion", "id_cliente", "timestamp_tx", "monto_pen", "canal",
                  "tipo_transaccion", "mcc", "pais_operacion", "latitud", "longitud",
                  "id_dispositivo", "id_contraparte", "estado_transaccion")
          .withColumn("ts", F.col("timestamp_tx").cast("timestamp").cast("long")))

ev = spark.read.format("delta").load(f"{SILVER}/eventos_dispositivo")

dev_agg = (ev.groupBy("device_id")
           .agg(F.max(F.col("is_rooted").cast("int")).alias("rooted"),
                F.max(F.col("is_emulator").cast("int")).alias("emu"),
                F.max(F.col("sim_swap_72h").cast("int")).alias("simswap"),
                F.countDistinct("id_cliente").alias("n_cli_dev"))).cache()

login_fail = (ev.filter(F.col("event_type") == "LOGIN_FALLIDO")
              .groupBy(F.col("id_cliente").alias("lf_id_cliente"), F.to_date("event_ts").alias("lf_fecha"))
              .agg(F.count("*").alias("f_login_fallidos_24h"))).cache()

dsp = (spark.read.format("delta").load(f"{SILVER}/disputas")
       .select("id_transaccion", F.lit(True).alias("y_fraude"))).cache()

periodos = ([None] if MODO == "full" else
            [r[0] for r in tx_all.select(F.date_format("timestamp_tx", "yyyyMM").alias("p"))
             .distinct().orderBy("p").collect()])

for i, per in enumerate(periodos, 1):
    if per is None:
        sub = tx_all
    else:
        ini = F.to_date(F.lit(per + "01"), "yyyyMMdd")
        sub = tx_all.filter((F.col("timestamp_tx") >= F.date_sub(ini, LOOKBACK)) &
                            (F.col("timestamp_tx") < F.add_months(ini, 1)))

    df = aplicar_score(construir_features(sub.repartition("id_cliente"), dev_agg, login_fail, dsp))
    if per is not None:
        df = df.filter(F.date_format("timestamp_tx", "yyyyMM") == per)

    (redondear(df).select(*COLUMNAS_SALIDA)
     .withColumn("periodo", F.lit(per if per else "FULL"))
     .write.format("delta").mode("overwrite" if i == 1 else "append")
     .option("overwriteSchema", True)
     .partitionBy("periodo").save(RUTA_FS))
    print(f"[{i:>2}/{len(periodos)}] periodo {per or 'FULL'} listo  ({time.time()-t0:,.0f} s)")

spark.sql(f"CREATE TABLE IF NOT EXISTS gold.feature_store_tx USING DELTA LOCATION '{RUTA_FS}'")
spark.sql(f"OPTIMIZE delta.`{RUTA_FS}` ZORDER BY (id_cliente)")

# COMMAND ----------

# MAGIC %md ## Evaluación del poder discriminante y propagación del score al hecho

# COMMAND ----------

res = spark.read.format("delta").load(RUTA_FS)

display(res.groupBy("banda_riesgo")
        .agg(F.count("*").alias("n_tx"), F.sum(F.col("y_fraude").cast("int")).alias("n_fraude"))
        .withColumn("tasa_fraude_pct", F.round(100.0 * F.col("n_fraude") / F.col("n_tx"), 3))
        .orderBy(F.desc("tasa_fraude_pct")))

tot, tot_fr = res.count(), res.filter("y_fraude").count()
alto = res.filter("banda_riesgo IN ('ALTO','CRITICO')")
rev, cap = alto.count(), alto.filter("y_fraude").count()
print(f"Cobertura: con fricción en el {100*rev/tot:.2f}% de las transacciones se captura "
      f"el {100*cap/max(tot_fr,1):.1f}% del fraude confirmado")
print(f"Lift vs revisión aleatoria: {(cap/max(rev,1))/(tot_fr/tot):.1f}x")

# COMMAND ----------

# El MERGE propaga el score a la tabla de hechos: una sola fuente de verdad para
# Power BI. Sin Delta esto exigiría reescribir la tabla completa.
from delta.tables import DeltaTable

fact = DeltaTable.forPath(spark, f"{GOLD}/fact_transaccion")
(fact.alias("f")
 .merge(res.select("id_transaccion", "score_riesgo", "banda_riesgo").alias("s"),
        "f.id_transaccion = s.id_transaccion")
 .whenMatchedUpdate(set={"score_riesgo": "s.score_riesgo", "banda_riesgo": "s.banda_riesgo"})
 .execute())

print("score propagado a gold.fact_transaccion")
# COMMAND ----------

# Salida del notebook en celda propia: en una ejecucion de job, dbutils.notebook.exit
# oculta lo impreso por la misma celda (p.ej. el resumen ejecutivo).
dbutils.notebook.exit("OK")
