"""
================================================================================
 RISKSTREAM | CAPA STREAMING : SCORING EN NEAR REAL-TIME  (Spark Structured Streaming)
================================================================================
El batch nocturno sirve para analitica y reentrenamiento, pero NO para bloquear
un fraude: el dinero sale en segundos. Esta capa consume el topico Kafka del
switch transaccional, calcula features de ventana con watermark y emite una
decision (APROBAR / RETAR CON OTP / BLOQUEAR) con latencia objetivo < 3 s p95.

Arquitectura Kappa complementaria al batch (patron Lambda):
  Kafka topic  tx.raw.v1
        |
        +--> [este job] ventanas 5 min con watermark 2 min -> score -> tx.scored.v1
        |                                                        |
        |                                                        +--> motor de decision
        +--> [sink Delta/Parquet] --> capa Bronze del lakehouse (reproceso batch)

Modo demostracion (sin cluster Kafka): --modo archivo levanta un stream de
ficheros que replica el mismo DAG de transformaciones sobre la capa Silver,
lo que permite evidenciar la logica de streaming en un entorno local.

Ejecucion demo:  python3 spark_streaming_scoring.py --modo archivo --lotes 3
Ejecucion prod:  spark-submit --master yarn --packages org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.3 \\
                     spark_streaming_scoring.py --modo kafka
================================================================================
"""
import argparse, os, shutil, time

from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import (StructType, StructField, LongType, StringType,
                               DoubleType, TimestampType)

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SILVER = os.path.join(BASE, "02_datalake", "silver")
STREAM_IN = os.path.join(BASE, "02_datalake", "stream_in")
STREAM_OUT = os.path.join(BASE, "02_datalake", "gold", "stream_scored")
CKPT = os.path.join(BASE, "02_datalake", "_checkpoints", "scoring")

ESQUEMA_TX = StructType([
    StructField("id_transaccion", LongType()), StructField("id_cuenta", LongType()),
    StructField("id_cliente", LongType()), StructField("timestamp_tx", TimestampType()),
    StructField("tipo_transaccion", StringType()), StructField("canal", StringType()),
    StructField("monto_pen", DoubleType()), StructField("mcc", StringType()),
    StructField("pais_operacion", StringType()), StructField("latitud", DoubleType()),
    StructField("longitud", DoubleType()), StructField("id_dispositivo", StringType()),
    StructField("estado_transaccion", StringType()),
])


def spark_session():
    return (SparkSession.builder.appName("RiskStream-Scoring-Streaming")
            .master("local[*]")
            .config("spark.driver.memory", "1500m")
            .config("spark.sql.shuffle.partitions", "4")
            .config("spark.ui.showConsoleProgress", "false")
            .config("spark.sql.streaming.schemaInference", "false")
            .getOrCreate())


def reglas_de_decision(df, perfiles):
    """Feature engineering en streaming + motor de decision.
    Las features de ventana usan watermark: Spark descarta estado mas viejo que
    el watermark, de modo que la memoria del job es acotada aunque el stream sea
    infinito (requisito para operar 24x7 sin degradacion)."""

    base = (df.withWatermark("timestamp_tx", "2 minutes"))

    # --- Feature de velocidad en ventana deslizante de 5 minutos por cliente
    vel = (base.groupBy(F.window("timestamp_tx", "5 minutes", "1 minute"), "id_cliente")
               .agg(F.count("*").alias("f_tx_5min"),
                    F.sum("monto_pen").alias("f_monto_5min"),
                    F.countDistinct("id_dispositivo").alias("f_dev_5min"),
                    F.countDistinct("pais_operacion").alias("f_paises_5min")))

    # --- Enriquecimiento con el perfil historico del cliente (tabla estatica del
    #     feature store batch): join stream-static, patron Lambda de referencia.
    enr = (base.join(F.broadcast(perfiles), "id_cliente", "left")
               .withColumn("f_zscore_monto",
                           F.when(F.col("std_monto_hist") > 0,
                                  (F.col("monto_pen") - F.col("prom_monto_hist")) / F.col("std_monto_hist"))
                            .otherwise(F.lit(0.0)))
               .withColumn("f_ratio_vs_p95",
                           F.col("monto_pen") / F.coalesce(F.col("p95_monto_hist"), F.lit(1.0))))

    score = (F.lit(0.0)
             + F.when(F.col("f_zscore_monto") > 4, 28).when(F.col("f_zscore_monto") > 2.5, 14).otherwise(0)
             + F.when(F.col("f_ratio_vs_p95") > 3, 20).when(F.col("f_ratio_vs_p95") > 1.5, 8).otherwise(0)
             + F.when(F.col("pais_operacion") != "PER", 15).otherwise(0)
             + F.when(F.hour("timestamp_tx").between(0, 5), 10).otherwise(0)
             + F.when(F.col("canal").isin("WEB", "API_PARTNER"), 8).otherwise(0)
             + F.when(F.col("n_clientes_dispositivo") > 3, 25).otherwise(0))

    return (enr.withColumn("score_riesgo", F.least(F.lit(100.0), score) / 100.0)
               .withColumn("decision",
                           F.when(F.col("score_riesgo") >= 0.55, "BLOQUEAR")
                            .when(F.col("score_riesgo") >= 0.35, "RETAR_OTP")
                            .when(F.col("score_riesgo") >= 0.18, "MONITOREAR")
                            .otherwise("APROBAR"))
               .withColumn("ts_scoring", F.current_timestamp())
               .select("id_transaccion", "id_cliente", "timestamp_tx", "monto_pen",
                       "canal", "pais_operacion", "f_zscore_monto", "f_ratio_vs_p95",
                       "n_clientes_dispositivo", "score_riesgo", "decision", "ts_scoring")), vel


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modo", choices=["archivo", "kafka"], default="archivo")
    ap.add_argument("--lotes", type=int, default=3)
    ap.add_argument("--kafka_bootstrap", default="localhost:9092")
    a = ap.parse_args()

    spark = spark_session(); spark.sparkContext.setLogLevel("ERROR")
    print("=" * 78); print(f" STREAMING SCORING  modo={a.modo}"); print("=" * 78)

    # ---- perfil historico del cliente (feature store batch -> tabla estatica)
    tx = spark.read.parquet(f"{SILVER}/transacciones.parquet")
    perfiles = (tx.groupBy("id_cliente")
                .agg(F.avg("monto_pen").alias("prom_monto_hist"),
                     F.stddev("monto_pen").alias("std_monto_hist"),
                     F.expr("percentile_approx(monto_pen, 0.95)").alias("p95_monto_hist"))
                .join(tx.groupBy("id_dispositivo")
                        .agg(F.countDistinct("id_cliente").alias("n_clientes_dispositivo"))
                        .join(tx.select("id_cliente", "id_dispositivo").distinct(), "id_dispositivo")
                        .groupBy("id_cliente").agg(F.max("n_clientes_dispositivo").alias("n_clientes_dispositivo")),
                      "id_cliente", "left")
                .fillna({"n_clientes_dispositivo": 1}))
    perfiles.cache(); print(f"  perfiles historicos cargados: {perfiles.count():,} clientes")

    if a.modo == "kafka":
        raw = (spark.readStream.format("kafka")
               .option("kafka.bootstrap.servers", a.kafka_bootstrap)
               .option("subscribe", "tx.raw.v1")
               .option("startingOffsets", "latest")
               .option("maxOffsetsPerTrigger", 20000)      # backpressure
               .load())
        stream = (raw.select(F.from_json(F.col("value").cast("string"), ESQUEMA_TX).alias("d"))
                     .select("d.*"))
    else:
        # Demostracion: micro-lotes desde ficheros que simulan el topico
        if os.path.exists(STREAM_IN):
            shutil.rmtree(STREAM_IN)
        os.makedirs(STREAM_IN, exist_ok=True)
        muestra = (tx.select([f.name for f in ESQUEMA_TX.fields])
                     .orderBy(F.rand(7)).limit(60000))
        muestra.repartition(a.lotes).write.mode("overwrite").json(STREAM_IN)
        stream = (spark.readStream.schema(ESQUEMA_TX)
                  .option("maxFilesPerTrigger", 1).json(STREAM_IN))

    scored, vel = reglas_de_decision(stream, perfiles)

    for p in (CKPT, STREAM_OUT):
        if os.path.exists(p):
            shutil.rmtree(p)

    q = (scored.writeStream.format("parquet")
         .option("path", STREAM_OUT).option("checkpointLocation", CKPT)
         .outputMode("append").trigger(processingTime="5 seconds").start())

    print("  stream iniciado; procesando micro-lotes ...")
    t0 = time.time()
    while q.isActive and time.time() - t0 < 180:
        time.sleep(6)
        prog = q.lastProgress
        if prog and prog.get("numInputRows", 0) >= 0:
            print(f"   batch={prog.get('batchId')} filas={prog.get('numInputRows')} "
                  f"latencia={prog.get('durationMs', {}).get('triggerExecution', 0)} ms")
        if prog and prog.get("numInputRows", 0) == 0 and prog.get("batchId", 0) >= a.lotes:
            break
    q.stop()

    if os.path.exists(STREAM_OUT):
        out = spark.read.parquet(STREAM_OUT)
        print(f"\n  transacciones scoreadas: {out.count():,}")
        out.groupBy("decision").count().orderBy(F.desc("count")).show(truncate=False)
    spark.stop()


if __name__ == "__main__":
    main()
