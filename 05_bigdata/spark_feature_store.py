"""
================================================================================
 RISKSTREAM | ETL 03 : FEATURE STORE DISTRIBUIDA  (Apache Spark)
================================================================================
Por que Spark y no SQL: el calculo de features de comportamiento exige ventanas
deslizantes por cliente sobre el eje temporal (rangeBetween sobre segundos). El
costo es O(n log n) con shuffle por particion de cliente; a 2M filas ya es un
job distribuido, y a 200M filas (volumen real de un switch nacional) es el unico
camino viable. El mismo codigo escala de 1 nodo local a un cluster EMR/Databricks
cambiando unicamente el master y el numero de particiones.

24 FEATURES PRODUCIDAS
  VELOCIDAD   transacciones y montos en ventanas de 1h / 24h / 7d
  DESVIACION  media y desviacion movil 30d, z-score, ratio vs promedio
  GEO         distancia haversine y velocidad implicita vs la tx anterior
              -> geo-imposibilidad (>900 km/h) = desplazamiento fisicamente imposible
  IDENTIDAD   dispositivo nuevo, dispositivo compartido, SIM swap, root/emulador
  RED         contraparte nueva, contrapartes distintas en 30d

ANTI DATA-LEAKAGE
  Todas las ventanas usan rangeBetween(..., -1): excluyen la fila actual, de modo
  que ninguna feature "ve el futuro". Es el error mas comun en feature stores de
  fraude y la causa de que un modelo con 0.95 AUC en desarrollo colapse a 0.60 en
  produccion.

ESTRATEGIA DE CARGA INCREMENTAL
  Se procesa un periodo mensual por iteracion, leyendo ademas los 31 dias previos
  para que las ventanas de 30 dias esten completas en la frontera del mes. La
  memoria del driver queda acotada al tamano de 2 meses, no al historico completo:
  el mismo codigo corre en un portatil y en un cluster, cambiando solo el paralelismo.

Ejecucion local:   python3 spark_feature_store.py
Ejecucion cluster: spark-submit --master yarn --num-executors 20 --executor-memory 8g \\
                        spark_feature_store.py --modo full
================================================================================
"""
import argparse, os, time

from pyspark.sql import SparkSession, Window
from pyspark.sql import functions as F

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SILVER = os.path.join(BASE, "02_datalake", "silver")
GOLD = os.path.join(BASE, "02_datalake", "gold")

SEG_1H, SEG_24H, SEG_7D, SEG_30D = 3600, 86400, 604800, 2592000

COLUMNAS_SALIDA = [
    "id_transaccion", "id_cliente", "timestamp_tx", "fecha_tx",
    "f_tx_ult_1h", "f_tx_ult_24h", "f_tx_ult_7d",
    "f_monto_ult_24h_pen", "f_monto_ult_7d_pen",
    "f_monto_prom_30d", "f_monto_std_30d", "f_zscore_monto", "f_ratio_monto_vs_prom",
    "f_seg_desde_tx_previa", "f_km_desde_tx_previa", "f_velocidad_kmh",
    "f_flag_geo_imposible", "f_dispositivo_nuevo", "f_n_clientes_x_disposit",
    "f_sim_swap_72h", "f_rooted_o_emulador", "f_login_fallidos_24h",
    "f_contraparte_nueva", "f_n_contrapartes_30d",
    "score_riesgo", "banda_riesgo", "y_fraude",
]


def crear_spark():
    return (SparkSession.builder.appName("RiskStream-FeatureStore")
            .master("local[*]")
            .config("spark.driver.memory", "1400m")
            .config("spark.sql.shuffle.partitions", "12")
            .config("spark.sql.adaptive.enabled", "true")
            .config("spark.ui.showConsoleProgress", "false")
            .config("spark.sql.parquet.compression.codec", "snappy")
            .getOrCreate())


# ============================================================================
# DAG de transformaciones: identico en local y en cluster
# ============================================================================
def construir_features(tx, dev_agg, login_fail, dsp):
    w_ord = Window.partitionBy("id_cliente").orderBy("ts")
    w_1h = Window.partitionBy("id_cliente").orderBy("ts").rangeBetween(-SEG_1H, -1)
    w_24h = Window.partitionBy("id_cliente").orderBy("ts").rangeBetween(-SEG_24H, -1)
    w_7d = Window.partitionBy("id_cliente").orderBy("ts").rangeBetween(-SEG_7D, -1)
    w_30d = Window.partitionBy("id_cliente").orderBy("ts").rangeBetween(-SEG_30D, -1)
    w_hist = Window.partitionBy("id_cliente").orderBy("ts").rangeBetween(-SEG_30D, -1)

    df = (tx
          # ---------- VELOCIDAD (excluyen la fila actual)
          .withColumn("f_tx_ult_1h", F.count("*").over(w_1h))
          .withColumn("f_tx_ult_24h", F.count("*").over(w_24h))
          .withColumn("f_tx_ult_7d", F.count("*").over(w_7d))
          .withColumn("f_monto_ult_24h_pen", F.coalesce(F.sum("monto_pen").over(w_24h), F.lit(0.0)))
          .withColumn("f_monto_ult_7d_pen", F.coalesce(F.sum("monto_pen").over(w_7d), F.lit(0.0)))
          # ---------- DESVIACION vs comportamiento historico de 30 dias
          .withColumn("f_monto_prom_30d", F.avg("monto_pen").over(w_30d))
          .withColumn("f_monto_std_30d", F.stddev("monto_pen").over(w_30d))
          .withColumn("f_zscore_monto",
                      F.when(F.col("f_monto_std_30d") > 0,
                             (F.col("monto_pen") - F.col("f_monto_prom_30d")) / F.col("f_monto_std_30d"))
                       .otherwise(F.lit(0.0)))
          .withColumn("f_ratio_monto_vs_prom",
                      F.when(F.col("f_monto_prom_30d") > 0,
                             F.col("monto_pen") / F.col("f_monto_prom_30d")).otherwise(F.lit(1.0)))
          # ---------- GEO-VELOCIDAD (haversine contra la transaccion anterior)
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
          # ---------- IDENTIDAD: dispositivo visto antes por este cliente
          .withColumn("dev_prev", F.collect_set("id_dispositivo").over(w_hist))
          .withColumn("f_dispositivo_nuevo",
                      F.when(F.col("dev_prev").isNull(), F.lit(True))
                       .otherwise(~F.array_contains(F.col("dev_prev"), F.col("id_dispositivo"))))
          # ---------- RED: contrapartes
          .withColumn("cp_prev", F.collect_set("id_contraparte").over(w_hist))
          .withColumn("f_n_contrapartes_30d", F.coalesce(F.size("cp_prev"), F.lit(0)))
          .withColumn("f_contraparte_nueva",
                      F.when(F.col("id_contraparte").isNull(), F.lit(False))
                       .when(F.col("cp_prev").isNull(), F.lit(True))
                       .otherwise(~F.array_contains(F.col("cp_prev"), F.col("id_contraparte"))))
          .drop("dev_prev", "cp_prev", "lat_prev", "lon_prev", "ts_prev"))

    # ---------- senales del stream de la app (broadcast joins)
    df = (df.join(F.broadcast(dev_agg), df.id_dispositivo == dev_agg.device_id, "left")
            .withColumn("f_rooted_o_emulador",
                        (F.coalesce(F.col("rooted"), F.lit(0)) + F.coalesce(F.col("emu"), F.lit(0))) > 0)
            .withColumn("f_sim_swap_72h", F.coalesce(F.col("simswap"), F.lit(0)) == 1)
            .withColumn("f_n_clientes_x_disposit", F.coalesce(F.col("n_cli_dev"), F.lit(1)))
            .drop("device_id", "rooted", "emu", "simswap", "n_cli_dev"))

    df = (df.withColumn("fecha_tx", F.to_date("timestamp_tx"))
            .join(F.broadcast(login_fail),
                  (F.col("id_cliente") == F.col("lf_id_cliente")) &
                  (F.col("fecha_tx") == F.col("lf_fecha")), "left")
            .drop("lf_id_cliente", "lf_fecha")
            .withColumn("f_login_fallidos_24h", F.coalesce(F.col("f_login_fallidos_24h"), F.lit(0))))

    # ---------- etiqueta supervisada
    df = (df.join(F.broadcast(dsp), "id_transaccion", "left")
            .withColumn("y_fraude", F.coalesce(F.col("y_fraude"), F.lit(False))))
    return df


def aplicar_score(df):
    """Score de riesgo por reglas ponderadas.
    Cumple dos funciones: (1) baseline explicable contra el que se mide cualquier
    modelo de ML futuro, y (2) fallback operativo cuando el servicio de inferencia
    no responde -- requisito de continuidad del oficial de cumplimiento."""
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


# ============================================================================
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modo", choices=["incremental", "full"], default="incremental")
    ap.add_argument("--lookback_dias", type=int, default=31)
    ap.add_argument("--muestra", type=float, default=1.0)
    a = ap.parse_args()

    t0 = time.time()
    spark = crear_spark(); spark.sparkContext.setLogLevel("ERROR")
    print("=" * 78)
    print(f" ETL 03 FEATURE STORE (Spark {spark.version})   modo={a.modo}")
    print("=" * 78)

    tx_all = (spark.read.parquet(f"{SILVER}/transacciones.parquet")
              .select("id_transaccion", "id_cliente", "timestamp_tx", "monto_pen", "canal",
                      "tipo_transaccion", "mcc", "pais_operacion", "latitud", "longitud",
                      "id_dispositivo", "id_contraparte", "estado_transaccion")
              # DuckDB escribe TIMESTAMP_NTZ; se normaliza para las ventanas temporales
              .withColumn("timestamp_tx", F.col("timestamp_tx").cast("timestamp"))
              .withColumn("ts", F.col("timestamp_tx").cast("timestamp").cast("long")))

    if a.muestra < 1.0:
        cli = tx_all.select("id_cliente").distinct().sample(False, a.muestra, seed=42)
        tx_all = tx_all.join(F.broadcast(cli), "id_cliente")

    ev = (spark.read.parquet(f"{SILVER}/eventos_dispositivo.parquet")
          .withColumn("event_ts", F.col("event_ts").cast("timestamp")))

    dev_agg = (ev.groupBy("device_id")
               .agg(F.max(F.col("is_rooted").cast("int")).alias("rooted"),
                    F.max(F.col("is_emulator").cast("int")).alias("emu"),
                    F.max(F.col("sim_swap_72h").cast("int")).alias("simswap"),
                    F.countDistinct("id_cliente").alias("n_cli_dev"))).cache()

    login_fail = (ev.filter(F.col("event_type") == "LOGIN_FALLIDO")
                  .groupBy(F.col("id_cliente").alias("lf_id_cliente"),
                           F.to_date("event_ts").alias("lf_fecha"))
                  .agg(F.count("*").alias("f_login_fallidos_24h"))).cache()

    dsp = (spark.read.parquet(f"{SILVER}/disputas.parquet")
           .select("id_transaccion", F.lit(True).alias("y_fraude"))).cache()

    salida = f"{GOLD}/feature_store_tx"

    if a.modo == "full":
        periodos = [None]
    else:
        periodos = [r[0] for r in tx_all.select(F.date_format("timestamp_tx", "yyyyMM").alias("p"))
                    .distinct().orderBy("p").collect()]

    for i, per in enumerate(periodos, 1):
        if per is None:
            sub, etiqueta = tx_all, "FULL"
        else:
            ini_mes = F.to_date(F.lit(per + "01"), "yyyyMMdd")
            sub = tx_all.filter((F.col("timestamp_tx") >= F.date_sub(ini_mes, a.lookback_dias)) &
                                (F.col("timestamp_tx") < F.add_months(ini_mes, 1)))
            etiqueta = per

        df = aplicar_score(construir_features(sub.repartition(12, "id_cliente"),
                                              dev_agg, login_fail, dsp))
        if per is not None:
            df = df.filter(F.date_format("timestamp_tx", "yyyyMM") == per)

        (redondear(df).select(*COLUMNAS_SALIDA)
           .withColumn("periodo", F.lit(per if per else "FULL"))
           .write.mode("overwrite" if i == 1 else "append")
           .partitionBy("periodo").parquet(salida))
        print(f"  [{i:>2}/{len(periodos)}] periodo {etiqueta} listo   ({time.time()-t0:,.0f} s acum.)")

    # ------------------------------------------------ evaluacion del baseline
    res = spark.read.parquet(salida)
    print("\n  --- Poder discriminante del score baseline ---")
    (res.groupBy("banda_riesgo")
        .agg(F.count("*").alias("n_tx"), F.sum(F.col("y_fraude").cast("int")).alias("n_fraude"))
        .withColumn("tasa_fraude_pct", F.round(100.0 * F.col("n_fraude") / F.col("n_tx"), 3))
        .orderBy(F.desc("tasa_fraude_pct")).show(truncate=False))

    tot, tot_fr = res.count(), res.filter("y_fraude").count()
    alto = res.filter("banda_riesgo IN ('ALTO','CRITICO')")
    rev, cap = alto.count(), alto.filter("y_fraude").count()
    print(f"  Cobertura: revisando el {100*rev/tot:.2f}% de las transacciones se captura "
          f"el {100*cap/max(tot_fr,1):.1f}% del fraude confirmado")
    print(f"  Lift vs revision aleatoria: {(cap/max(rev,1))/(tot_fr/tot):.1f}x")
    print(f"\n  OK -> {salida}   ({time.time()-t0:,.1f} s)")
    spark.stop()


if __name__ == "__main__":
    main()
