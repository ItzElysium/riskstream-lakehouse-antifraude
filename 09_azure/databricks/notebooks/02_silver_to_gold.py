# Databricks notebook source
# MAGIC %md
# MAGIC # RiskStream · 02 — Silver a Gold (modelo dimensional Kimball)
# MAGIC
# MAGIC **Los dos problemas técnicos que resuelve este notebook**
# MAGIC
# MAGIC 1. **SCD tipo 2 sobre un data lake.** En un DWH relacional se resuelve con
# MAGIC    `UPDATE` + `INSERT` dentro de una transacción. Un data lake clásico no
# MAGIC    tiene transacciones: por eso el SCD2 exige Delta Lake y su `MERGE INTO`.
# MAGIC    Sin ACID, un fallo a mitad de la operación deja la dimensión con dos
# MAGIC    versiones vigentes del mismo cliente y corrompe todo el histórico.
# MAGIC
# MAGIC 2. **Unión temporal.** Spark no tiene `ASOF JOIN` como DuckDB. Se reemplaza
# MAGIC    por una unión por igualdad de `id_cliente` (sort-merge join) más un filtro
# MAGIC    de vigencia. Se probó la sugerencia `RANGE_JOIN` de Databricks, pero con la
# MAGIC    fecha abierta 9999-12-31 del SCD2 multiplicaba los cubos y dejó la tarea
# MAGIC    detenida 31 minutos; sin ella la tarea termina en pocos minutos (ver sección 4).

# COMMAND ----------

from datetime import datetime
import uuid

from pyspark.sql import functions as F, Window
from delta.tables import DeltaTable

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

BRONZE = f"abfss://bronze@{CUENTA}.dfs.core.windows.net"
SILVER = f"abfss://silver@{CUENTA}.dfs.core.windows.net"
GOLD = f"abfss://gold@{CUENTA}.dfs.core.windows.net"

BATCH_ID = f"G{datetime.now().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:6]}"
FECHA_INFINITO = "9999-12-31"
FECHA_INICIO_DWH = "2025-01-01"

spark.sql("CREATE SCHEMA IF NOT EXISTS gold")
try:
    spark.conf.set("spark.databricks.delta.optimizeWrite.enabled", "true")
except Exception:
    pass  # computo que no admite esta configuracion: se usa el valor por defecto
print(f"batch_id = {BATCH_ID}")

# COMMAND ----------

# MAGIC %md ## 1. Dimensiones de calendario y contexto

# COMMAND ----------

feriados = [r[0] for r in spark.read.option("header", True).csv(f"{BRONZE}/cat_feriados_pe.csv")
            .select(F.to_date("fecha")).collect()]

dim_tiempo = (spark.sql("SELECT explode(sequence(to_date('2025-01-01'), to_date('2026-12-31'), interval 1 day)) AS fecha")
              .withColumn("sk_fecha", F.date_format("fecha", "yyyyMMdd").cast("int"))
              .withColumn("anio", F.year("fecha")).withColumn("trimestre", F.quarter("fecha"))
              .withColumn("mes", F.month("fecha")).withColumn("nombre_mes", F.date_format("fecha", "MMMM"))
              .withColumn("semana_iso", F.weekofyear("fecha")).withColumn("dia", F.dayofmonth("fecha"))
              .withColumn("dia_semana", F.dayofweek("fecha")).withColumn("nombre_dia", F.date_format("fecha", "EEEE"))
              .withColumn("es_fin_semana", F.dayofweek("fecha").isin(1, 7))
              .withColumn("es_feriado", F.col("fecha").isin(feriados))
              .withColumn("es_dia_habil", ~F.dayofweek("fecha").isin(1, 7) & ~F.col("fecha").isin(feriados))
              .withColumn("es_quincena", F.dayofmonth("fecha").isin(14, 15, 16, 29, 30, 31))
              .withColumn("es_fin_mes", F.col("fecha") == F.last_day("fecha"))
              .withColumn("periodo_yyyymm", F.date_format("fecha", "yyyyMM").cast("int")))
dim_tiempo.write.format("delta").mode("overwrite").option("overwriteSchema", True).save(f"{GOLD}/dim_tiempo")

dim_hora = (spark.range(24).withColumnRenamed("id", "sk_hora")
            .withColumn("hora", F.col("sk_hora"))
            .withColumn("franja_horaria",
                        F.when(F.col("hora") < 6, "MADRUGADA").when(F.col("hora") < 12, "MANANA")
                         .when(F.col("hora") < 19, "TARDE").otherwise("NOCHE"))
            .withColumn("es_horario_atipico", F.col("hora") < 6))
dim_hora.write.format("delta").mode("overwrite").option("overwriteSchema", True).save(f"{GOLD}/dim_hora")

tx = spark.read.format("delta").load(f"{SILVER}/transacciones")
cli = spark.read.format("delta").load(f"{SILVER}/clientes")
cta = spark.read.format("delta").load(f"{SILVER}/cuentas")
ev = spark.read.format("delta").load(f"{SILVER}/eventos_dispositivo")
dsp = spark.read.format("delta").load(f"{SILVER}/disputas")
aml = spark.read.format("delta").load(f"{SILVER}/alertas_aml")

# ---- geografía, comercio, canal y tipo de transacción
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

ubi = leer_csv(f"{BRONZE}/cat_ubigeo.csv")
centro = (tx.join(cli.select("id_cliente", "ubigeo"), "id_cliente")
          .filter("pais_operacion = 'PER'")
          .groupBy("ubigeo").agg(F.avg("latitud").alias("lat_c"), F.avg("longitud").alias("lon_c")))

dim_geo = (ubi.join(centro, "ubigeo", "left")
           .withColumn("sk_geografia", F.row_number().over(Window.orderBy("ubigeo")))
           .withColumn("macrorregion",
                       F.when(F.col("departamento").isin("LIMA", "CALLAO", "ICA", "ANCASH", "LA LIBERTAD",
                                                          "LAMBAYEQUE", "PIURA", "TACNA"), "COSTA")
                        .when(F.col("departamento").isin("CUSCO", "PUNO", "JUNIN", "HUANUCO",
                                                          "CAJAMARCA", "AREQUIPA"), "SIERRA").otherwise("SELVA"))
           .select("sk_geografia", "ubigeo", "departamento", "provincia", "distrito", "macrorregion",
                   F.col("indice_ingreso"), F.col("lat_c").alias("latitud_centroide"),
                   F.col("lon_c").alias("longitud_centroide")))
dim_geo.write.format("delta").mode("overwrite").option("overwriteSchema", True).save(f"{GOLD}/dim_geografia")

mcc = spark.read.option("header", True).option("inferSchema", True).csv(f"{BRONZE}/cat_mcc.csv")
dim_com = (mcc.withColumn("sk_comercio", F.row_number().over(Window.orderBy("mcc")))
           .withColumn("flag_alto_riesgo", F.col("indice_confianza") < 0.35)
           .select("sk_comercio", "mcc", "descripcion_mcc", "rubro", "indice_confianza", "flag_alto_riesgo"))
dim_com.write.format("delta").mode("overwrite").option("overwriteSchema", True).save(f"{GOLD}/dim_comercio")

dim_canal = (tx.select("canal").distinct()
             .withColumn("sk_canal", F.row_number().over(Window.orderBy("canal")))
             .withColumn("tipo_canal",
                         F.when(F.col("canal").isin("APP_MOBILE", "WEB", "API_PARTNER"), "DIGITAL")
                          .when(F.col("canal").isin("ATM", "POS", "CAJERO_HUMANO"), "FISICO").otherwise("TERCERO"))
             .withColumn("presencial", F.col("canal").isin("ATM", "POS", "CAJERO_HUMANO", "AGENTE_CORRESPONSAL"))
             .withColumn("riesgo_intrinseco",
                         F.when(F.col("canal").isin("WEB", "API_PARTNER"), "ALTO")
                          .when(F.col("canal").isin("APP_MOBILE", "AGENTE_CORRESPONSAL"), "MEDIO").otherwise("BAJO")))
dim_canal.write.format("delta").mode("overwrite").option("overwriteSchema", True).save(f"{GOLD}/dim_canal")

dim_tipo = (tx.select("tipo_transaccion").distinct()
            .withColumn("sk_tipo_tx", F.row_number().over(Window.orderBy("tipo_transaccion")))
            .withColumn("familia_tx",
                        F.when(F.col("tipo_transaccion").startswith("TRANSFERENCIA"), "TRANSFERENCIA")
                         .when(F.col("tipo_transaccion").startswith("COMPRA"), "CONSUMO")
                         .when(F.col("tipo_transaccion").isin("RETIRO_ATM", "DEPOSITO_AGENTE"), "EFECTIVO")
                         .otherwise("PAGOS"))
            .withColumn("es_salida_fondos", F.col("tipo_transaccion") != "DEPOSITO_AGENTE"))
dim_tipo.write.format("delta").mode("overwrite").option("overwriteSchema", True).save(f"{GOLD}/dim_tipo_transaccion")

# ---- dispositivo: el conteo de titulares por equipo delata redes de mulas
dev_tx = tx.groupBy(F.col("id_dispositivo").alias("device_id")).agg(F.countDistinct("id_cliente").alias("n_cli"))
dev_ev = ev.groupBy("device_id").agg(F.max("os_familia").alias("os_familia"),
                                     F.max(F.col("is_rooted").cast("int")).alias("rooted"),
                                     F.max(F.col("is_emulator").cast("int")).alias("emu"))
dim_dev = (dev_tx.join(dev_ev, "device_id", "left")
           .withColumn("sk_dispositivo", F.row_number().over(Window.orderBy("device_id")))
           .withColumn("flag_rooted", F.coalesce(F.col("rooted"), F.lit(0)) == 1)
           .withColumn("flag_emulador", F.coalesce(F.col("emu"), F.lit(0)) == 1)
           .withColumn("flag_dispositivo_compartido", F.col("n_cli") > 3)
           .select("sk_dispositivo", "device_id", F.coalesce("os_familia", F.lit("DESCONOCIDO")).alias("os_familia"),
                   "flag_rooted", "flag_emulador", F.col("n_cli").alias("n_clientes_asociados"),
                   "flag_dispositivo_compartido"))
dim_dev.write.format("delta").mode("overwrite").option("overwriteSchema", True).save(f"{GOLD}/dim_dispositivo")
print(f"dispositivos compartidos (>3 titulares): {dim_dev.filter('flag_dispositivo_compartido').count():,}")

# COMMAND ----------

# MAGIC %md ## 2. dim_cliente — SCD tipo 2 con MERGE de Delta Lake

# COMMAND ----------

ATRIBUTOS_SCD2 = ["segmento_comercial", "nivel_riesgo_kyc", "flag_pep", "estado_cliente", "ubigeo"]

def con_hash(df):
    """El hash de los atributos historizados es el detector de cambios: si cambia,
    hay una versión nueva; si no, la fila del CDC es ruido y se descarta."""
    return df.withColumn("hash_scd2", F.md5(F.concat_ws("|", *[F.col(c).cast("string") for c in ATRIBUTOS_SCD2])))

def banda_ingreso(col):
    return (F.when(col.isNull(), "NO_DECLARADO").when(col < 1200, "A_MENOS_1200")
             .when(col < 2500, "B_1200_2500").when(col < 5000, "C_2500_5000")
             .when(col < 10000, "D_5000_10000").otherwise("E_MAS_10000"))

ruta_dim_cli = f"{GOLD}/dim_cliente"

if not DeltaTable.isDeltaTable(spark, ruta_dim_cli):
    # --------- carga inicial: versión 1 de cada cliente
    v1 = (con_hash(cli)
          .withColumn("sk_cliente", F.row_number().over(Window.orderBy("id_cliente")))
          .withColumn("version", F.lit(1))
          .withColumn("banda_ingreso", banda_ingreso(F.col("ingreso_declarado_pen")))
          .withColumn("fecha_inicio_vigencia", F.to_date(F.lit(FECHA_INICIO_DWH)))
          .withColumn("fecha_fin_vigencia", F.to_date(F.lit(FECHA_INFINITO)))
          .withColumn("es_vigente", F.lit(True))
          .withColumn("_audit_load_ts", F.current_timestamp())
          .select("sk_cliente", "id_cliente", "version", "documento_masked", "tipo_documento",
                  "rango_etario", "genero", "ocupacion", "segmento_comercial", "nivel_riesgo_kyc",
                  "flag_pep", "estado_cliente", "ubigeo", "banda_ingreso", "canal_captacion",
                  "fecha_alta", "antiguedad_meses", "fecha_inicio_vigencia", "fecha_fin_vigencia",
                  "es_vigente", "hash_scd2", "dq_score", "_audit_load_ts"))
    v1.write.format("delta").mode("overwrite").option("overwriteSchema", True).save(ruta_dim_cli)
    print(f"carga inicial dim_cliente: {v1.count():,} filas")

dim_cli_tbl = DeltaTable.forPath(spark, ruta_dim_cli)

# --------- log CDC: cada cambio trae su fecha efectiva de negocio
cdc = (leer_csv(f"{BRONZE}/crm_clientes_cdc.csv")
       .withColumn("segmento_comercial", F.upper(F.trim("segmento_comercial")))
       .withColumn("nivel_riesgo_kyc", F.upper(F.trim("nivel_riesgo_kyc")))
       .withColumn("estado_cliente", F.upper(F.trim("estado_cliente")))
       .withColumn("fecha_cambio", F.expr("date_add(to_date('2025-04-01'), CAST(abs(hash(id_cliente)) % 420 AS INT))")))
cdc = con_hash(cdc)

vigentes = spark.read.format("delta").load(ruta_dim_cli).filter("es_vigente")
cambios = (cdc.alias("n").join(vigentes.alias("v"), "id_cliente")
           .filter(F.col("n.hash_scd2") != F.col("v.hash_scd2"))
           .select(F.col("n.id_cliente"), F.col("v.sk_cliente").alias("sk_antiguo"),
                   F.col("v.version").alias("version_antigua"), F.col("n.fecha_cambio"),
                   F.col("n.hash_scd2").alias("hash_nuevo"),
                   *[F.col(f"n.{c}").alias(c) for c in ATRIBUTOS_SCD2],
                   F.col("n.ingreso_declarado_pen")))
# Se materializan los cambios ANTES del MERGE. Un .cache() no basta: al escribir,
# Delta invalida las caches que dependen de la tabla y 'cambios' se recalcularia
# contra la dimension ya cerrada (es_vigente = false) -> 0 filas, y la version
# nueva nunca se abriria. La tabla de staging ademas deja evidencia auditable.
ruta_stg = f"{GOLD}/_stg_scd2_cambios"
cambios.write.format("delta").mode("overwrite").option("overwriteSchema", True).save(ruta_stg)
cambios = spark.read.format("delta").load(ruta_stg)
n_cambios = cambios.count()
print(f"cambios SCD2 detectados: {n_cambios:,}")

# --------- paso 1: cerrar la versión anterior (MERGE transaccional)
(dim_cli_tbl.alias("d")
 .merge(cambios.alias("c"), "d.sk_cliente = c.sk_antiguo")
 .whenMatchedUpdate(set={
     "fecha_fin_vigencia": "date_sub(c.fecha_cambio, 1)",
     "es_vigente": "false"})
 .execute())

# --------- paso 2: abrir la versión nueva
max_sk = spark.read.format("delta").load(ruta_dim_cli).agg(F.max("sk_cliente")).collect()[0][0]
antiguas = spark.read.format("delta").load(ruta_dim_cli).select(
    "sk_cliente", "documento_masked", "tipo_documento", "rango_etario", "genero",
    "ocupacion", "canal_captacion", "fecha_alta", "antiguedad_meses", "dq_score")

nuevas = (cambios.join(antiguas, cambios.sk_antiguo == antiguas.sk_cliente).drop(antiguas.sk_cliente)
          .withColumn("sk_cliente", F.lit(max_sk) + F.row_number().over(Window.orderBy("id_cliente")))
          .withColumn("version", F.col("version_antigua") + 1)
          .withColumn("banda_ingreso", banda_ingreso(F.col("ingreso_declarado_pen")))
          .withColumn("fecha_inicio_vigencia", F.col("fecha_cambio"))
          .withColumn("fecha_fin_vigencia", F.to_date(F.lit(FECHA_INFINITO)))
          .withColumn("es_vigente", F.lit(True))
          .withColumnRenamed("hash_nuevo", "hash_scd2")
          .withColumn("_audit_load_ts", F.current_timestamp())
          # Se castea al esquema de la dimension: el CDC llega de un CSV con tipos
          # inferidos (p.ej. ubigeo como entero) y Delta rechaza el append con
          # DELTA_FAILED_TO_MERGE_FIELDS si los tipos no coinciden.
          .select(*[F.col(c.name).cast(c.dataType) for c in
                    spark.read.format("delta").load(ruta_dim_cli).schema]))

nuevas.write.format("delta").mode("append").save(ruta_dim_cli)

# --------- miembro UNKNOWN para dimensiones de llegada tardía
dim_cli_final = spark.read.format("delta").load(ruta_dim_cli)
if dim_cli_final.filter("sk_cliente = -1").count() == 0:
    fila = (-1, -1, 0, "****0000", "NA", "NA", "X", "NO_DETERMINADO",
                                      "NO_DETERMINADO", "NO_DETERMINADO", False, "NO_DETERMINADO", "999999",
                                      "NO_DECLARADO", "NO_DETERMINADO", datetime(2025, 1, 1).date(), 0,
                                      datetime(2025, 1, 1).date(), datetime(9999, 12, 31).date(), True,
                                      "UNKNOWN", 0.0, datetime.now())
    # Los tipos de la dimension dependen de la inferencia del CSV de origen (p.ej.
    # flag_pep llega como entero 0/1): se ajusta cada valor al tipo de su columna
    # para que el miembro UNKNOWN no falle con CANNOT_ACCEPT_OBJECT_IN_TYPE.
    def _ajustar(v, t):
        n = t.typeName()
        if n in ("integer", "long", "short", "byte") and isinstance(v, bool): return int(v)
        if n == "boolean" and isinstance(v, int): return bool(v)
        if n in ("double", "float") and isinstance(v, int) and not isinstance(v, bool): return float(v)
        if n == "string" and v is not None and not isinstance(v, str): return str(v)
        return v
    fila = tuple(_ajustar(v, c.dataType) for v, c in zip(fila, dim_cli_final.schema))
    unknown = spark.createDataFrame([fila], schema=dim_cli_final.schema)
    unknown.write.format("delta").mode("append").save(ruta_dim_cli)

spark.sql(f"CREATE TABLE IF NOT EXISTS gold.dim_cliente USING DELTA LOCATION '{ruta_dim_cli}'")
print(f"dim_cliente: {spark.read.format('delta').load(ruta_dim_cli).count():,} filas totales")

# COMMAND ----------

# MAGIC %md ## 3. dim_cuenta

# COMMAND ----------

dim_cta = (cta.withColumn("sk_cuenta", F.row_number().over(Window.orderBy("id_cuenta")))
           .withColumn("familia_producto",
                       F.when(F.col("tipo_producto").contains("AHORRO"), "AHORRO")
                        .when(F.col("tipo_producto").contains("BILLETERA") |
                              F.col("tipo_producto").contains("PREPAGO"), "DIGITAL")
                        .when(F.col("tipo_producto").contains("NEGOCIO"), "EMPRESARIAL")
                        .otherwise("TRANSACCIONAL"))
           .withColumn("banda_limite",
                       F.when(F.col("limite_diario") < 5000, "BAJO")
                        .when(F.col("limite_diario") < 15000, "MEDIO").otherwise("ALTO"))
           .select("sk_cuenta", "id_cuenta", "id_cliente", "tipo_producto", "familia_producto",
                   "moneda_iso", "banda_limite", "estado_cuenta", "fecha_apertura")
           .withColumn("_audit_load_ts", F.current_timestamp()))
dim_cta.write.format("delta").mode("overwrite").option("overwriteSchema", True).save(f"{GOLD}/dim_cuenta")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. fact_transaccion — unión temporal contra la SCD2
# MAGIC
# MAGIC Se une por igualdad de `id_cliente` (sort-merge join) y se filtra la vigencia. NO se usa la
# MAGIC sugerencia `RANGE_JOIN`: con la fecha abierta 9999-12-31 del SCD2 cada versión vigente
# MAGIC generaría ~97 mil cubos de 30 días y la unión explotaría a miles de millones de filas.

# COMMAND ----------

# Solo las columnas de la union: evita referencias ambiguas (dq_score, id_cliente)
# con las columnas homonimas de la transaccion.
dim_cli_v = (spark.read.format("delta").load(f"{GOLD}/dim_cliente").filter("sk_cliente <> -1")
             .select("sk_cliente", F.col("id_cliente").alias("dc_id_cliente"),
                     "fecha_inicio_vigencia", "fecha_fin_vigencia"))
dim_cta_v = spark.read.format("delta").load(f"{GOLD}/dim_cuenta")
dim_geo_v = spark.read.format("delta").load(f"{GOLD}/dim_geografia")
dim_dev_v = spark.read.format("delta").load(f"{GOLD}/dim_dispositivo")

p995 = tx.groupBy("id_cliente").agg(F.expr("percentile_approx(monto_pen, 0.995)").alias("p995_monto"))

hechos = (tx.alias("t")
          .join(dim_cli_v.alias("dc"),
                (F.col("t.id_cliente") == F.col("dc.dc_id_cliente")) &
                (F.col("t.fecha_tx") >= F.col("dc.fecha_inicio_vigencia")) &
                (F.col("t.fecha_tx") <= F.col("dc.fecha_fin_vigencia")), "left")
          .join(F.broadcast(dim_cta_v.select("sk_cuenta", F.col("id_cuenta").alias("_ic"))),
                F.col("t.id_cuenta") == F.col("_ic"), "left")
          .join(F.broadcast(dim_canal.select("sk_canal", F.col("canal").alias("_ca"))),
                F.col("t.canal") == F.col("_ca"), "left")
          .join(F.broadcast(dim_tipo.select("sk_tipo_tx", F.col("tipo_transaccion").alias("_tt"))),
                F.col("t.tipo_transaccion") == F.col("_tt"), "left")
          .join(F.broadcast(dim_com.select("sk_comercio", F.col("mcc").alias("_mc"))),
                F.col("t.mcc") == F.col("_mc"), "left")
          .join(cli.select(F.col("id_cliente").alias("_ci"), F.col("ubigeo").alias("_ub")),
                F.col("t.id_cliente") == F.col("_ci"), "left")
          .join(F.broadcast(dim_geo_v.select("sk_geografia", F.col("ubigeo").alias("_ug"))),
                F.col("_ub") == F.col("_ug"), "left")
          .join(dim_dev_v.select("sk_dispositivo", F.col("device_id").alias("_dv")),
                F.col("t.id_dispositivo") == F.col("_dv"), "left")
          .join(p995, "id_cliente", "left")
          .join(dsp.select("id_transaccion", "tipo_fraude", "monto_perdida_pen", "fecha_confirmacion"),
                "id_transaccion", "left"))

fact = (hechos
        .withColumn("sk_transaccion", F.row_number().over(Window.orderBy("timestamp_tx", "id_transaccion")))
        .withColumn("sk_fecha", F.date_format("fecha_tx", "yyyyMMdd").cast("int"))
        .withColumn("sk_hora", F.col("hora_tx"))
        .withColumn("sk_cliente", F.coalesce(F.col("dc.sk_cliente"), F.lit(-1)))
        .withColumn("sk_cuenta", F.coalesce(F.col("sk_cuenta"), F.lit(-1)))
        .withColumn("sk_comercio", F.coalesce(F.col("sk_comercio"), F.lit(-1)))
        .withColumn("sk_geografia", F.coalesce(F.col("sk_geografia"), F.lit(-1)))
        .withColumn("sk_dispositivo", F.coalesce(F.col("sk_dispositivo"), F.lit(-1)))
        .withColumn("cantidad_tx", F.lit(1))
        .withColumn("flag_aprobada", F.col("estado_transaccion") == "APROBADA")
        .withColumn("flag_internacional", F.col("pais_operacion") != "PER")
        .withColumn("flag_horario_atipico", F.col("hora_tx") < 6)
        .withColumn("flag_monto_atipico", F.col("monto_pen") > F.col("p995_monto"))
        .withColumn("flag_fraude_confirmado", F.col("tipo_fraude").isNotNull())
        .withColumn("monto_perdida_pen", F.coalesce("monto_perdida_pen", F.lit(0.0)))
        .withColumn("dias_deteccion", F.datediff("fecha_confirmacion", "timestamp_tx"))
        .withColumn("score_riesgo", F.lit(None).cast("double"))
        .withColumn("banda_riesgo", F.lit(None).cast("string"))
        .withColumn("_audit_batch_id", F.lit(BATCH_ID))
        .withColumn("_audit_load_ts", F.current_timestamp())
        .select("sk_transaccion", "id_transaccion", "sk_fecha", "sk_hora", "sk_cliente", "sk_cuenta",
                "sk_canal", "sk_tipo_tx", "sk_comercio", "sk_geografia", "sk_dispositivo",
                "timestamp_tx", "monto_pen", "monto_original", "tipo_cambio_aplicado", "cantidad_tx",
                "flag_aprobada", "flag_internacional", "flag_horario_atipico", "flag_monto_atipico",
                "flag_fraude_confirmado", "tipo_fraude", "monto_perdida_pen", "dias_deteccion",
                "score_riesgo", "banda_riesgo", "dq_score", "_audit_batch_id", "_audit_load_ts",
                F.date_format("timestamp_tx", "yyyyMM").alias("periodo")))

(fact.write.format("delta").mode("overwrite").option("overwriteSchema", True)
 .partitionBy("periodo").save(f"{GOLD}/fact_transaccion"))
spark.sql(f"CREATE TABLE IF NOT EXISTS gold.fact_transaccion USING DELTA LOCATION '{GOLD}/fact_transaccion'")
spark.sql(f"OPTIMIZE delta.`{GOLD}/fact_transaccion` ZORDER BY (sk_cliente, sk_fecha)")

f_read = spark.read.format("delta").load(f"{GOLD}/fact_transaccion")
print(f"fact_transaccion: {f_read.count():,} filas | fraude: {f_read.filter('flag_fraude_confirmado').count():,} "
      f"| sk_cliente UNKNOWN: {f_read.filter('sk_cliente = -1').count():,}")

# COMMAND ----------

# MAGIC %md ## 5. fact_alerta_aml y agregado mensual

# COMMAND ----------

fact_aml = (aml.alias("a")
            .join(dim_cli_v.alias("dc"),
                  (F.col("a.id_cliente") == F.col("dc.dc_id_cliente")) &
                  (F.col("a.fecha_alerta") >= F.col("dc.fecha_inicio_vigencia")) &
                  (F.col("a.fecha_alerta") <= F.col("dc.fecha_fin_vigencia")), "left")
            .withColumn("sk_alerta", F.row_number().over(Window.orderBy("id_alerta")))
            .withColumn("sk_fecha", F.date_format("fecha_alerta", "yyyyMMdd").cast("int"))
            .withColumn("sk_cliente", F.coalesce(F.col("dc.sk_cliente"), F.lit(-1)))
            .withColumn("flag_ros_reportado", F.col("estado_investigacion") == "CERRADA_ROS")
            .withColumn("flag_falso_positivo", F.col("estado_investigacion") == "CERRADA_DESCARTADA")
            # Costeo por actividad: S/205 costo-día de analista AML, 12 alertas/día en triaje L1
            .withColumn("costo_investigacion_pen",
                        F.when(F.col("estado_investigacion") == "CERRADA_DESCARTADA", 17.0)
                         .when(F.col("estado_investigacion") == "EN_INVESTIGACION", 17.0 + F.col("dias_resolucion") * 1.7)
                         .when(F.col("estado_investigacion") == "ESCALADA", 120.0 + F.col("dias_resolucion") * 3.4)
                         .otherwise(340.0 + F.col("dias_resolucion") * 3.4))
            .select("sk_alerta", "id_alerta", "sk_fecha", "sk_cliente", "regla_disparada",
                    "monto_involucrado_pen", "estado_investigacion", "dias_resolucion",
                    "flag_ros_reportado", "flag_falso_positivo", "costo_investigacion_pen")
            .withColumn("_audit_load_ts", F.current_timestamp()))
fact_aml.write.format("delta").mode("overwrite").option("overwriteSchema", True).save(f"{GOLD}/fact_alerta_aml")
spark.sql(f"CREATE TABLE IF NOT EXISTS gold.fact_alerta_aml USING DELTA LOCATION '{GOLD}/fact_alerta_aml'")

agg = (f_read.join(F.broadcast(dim_tiempo.select("sk_fecha", "periodo_yyyymm")), "sk_fecha")
       .groupBy("periodo_yyyymm", "sk_cliente")
       .agg(F.count("*").alias("n_transacciones"),
            F.round(F.sum("monto_pen"), 2).alias("monto_total_pen"),
            F.round(F.max("monto_pen"), 2).alias("monto_max_pen"),
            F.countDistinct("sk_canal").alias("n_canales_distintos"),
            F.countDistinct("sk_dispositivo").alias("n_dispositivos_distintos"),
            F.countDistinct("flag_internacional").alias("n_paises_distintos"),
            F.sum((~F.col("flag_aprobada")).cast("int")).alias("n_tx_rechazadas"),
            F.sum(F.col("flag_fraude_confirmado").cast("int")).alias("n_tx_fraude"),
            F.round(F.sum("monto_perdida_pen"), 2).alias("monto_fraude_pen"),
            F.countDistinct("sk_fecha").alias("dias_activos"),
            F.round(F.avg("monto_pen"), 2).alias("ticket_promedio_pen")))
agg.write.format("delta").mode("overwrite").option("overwriteSchema", True).save(f"{GOLD}/agg_cliente_mes")
spark.sql(f"CREATE TABLE IF NOT EXISTS gold.agg_cliente_mes USING DELTA LOCATION '{GOLD}/agg_cliente_mes'")
print(f"agg_cliente_mes: {agg.count():,} filas")

# COMMAND ----------

# Salida del notebook en celda propia: en una ejecucion de job, dbutils.notebook.exit
# oculta lo impreso por la misma celda (p.ej. el resumen ejecutivo).
dbutils.notebook.exit(BATCH_ID)
