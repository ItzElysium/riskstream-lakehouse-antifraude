"""
================================================================================
 RISKSTREAM | ETL 02 : SILVER -> GOLD  (modelo dimensional Kimball)
================================================================================
  1. Construccion de 9 dimensiones conformadas (+ miembro UNKNOWN sk=-1)
  2. gold.dim_cliente con SLOWLY CHANGING DIMENSION TIPO 2 a partir del log CDC
     - deteccion de cambios por hash de atributos historizados
     - cierre de version anterior + apertura de nueva version
  3. gold.fact_transaccion  (grano: 1 transaccion)  con ASOF JOIN temporal:
     cada transaccion se asocia a la VERSION del cliente vigente ESE DIA,
     no a la version actual  -> evita el sesgo retrospectivo clasico del DWH
  4. gold.fact_alerta_aml y gold.agg_cliente_mes (aggregate fact table)
  5. Registro de linaje columna-a-columna en gov.linaje

Ejecucion:  python3 etl_02_silver_to_gold.py
================================================================================
"""
import os, time, uuid
from datetime import datetime
import duckdb

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BRONZE = os.path.join(BASE, "02_datalake", "bronze")
GOLD = os.path.join(BASE, "02_datalake", "gold")
DB = os.path.join(BASE, "02_datalake", "riskstream_dwh.duckdb")
BATCH_ID = f"G{datetime.now().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:6]}"

# Ventana de vigencia inicial del DWH
FECHA_INICIO_DWH = "2025-01-01"
FECHA_INFINITO = "9999-12-31"


def log(m): print(f"  {m}", flush=True)


def bit(con, proc, t0, leidas, escritas, msg=""):
    con.execute("INSERT INTO gov.bitacora_ejecucion VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                [BATCH_ID, proc, "GOLD", datetime.fromtimestamp(t0), datetime.now(),
                 round(time.time() - t0, 3), leidas, escritas, 0, "OK", msg])


def main():
    t_all = time.time()
    print("=" * 78); print(f" ETL 02 SILVER -> GOLD   |   batch_id = {BATCH_ID}"); print("=" * 78)
    con = duckdb.connect(DB)
    con.execute("PRAGMA threads=2; PRAGMA memory_limit='2GB';")

    # =====================================================================
    # 1. DIMENSIONES DE CALENDARIO
    # =====================================================================
    t0 = time.time(); log("[1/8] gold.dim_tiempo + gold.dim_hora")
    con.execute(f"""
    DELETE FROM gold.dim_tiempo;
    INSERT INTO gold.dim_tiempo
    WITH cal AS (SELECT UNNEST(generate_series(DATE '2025-01-01', DATE '2026-12-31', INTERVAL 1 DAY)) AS d),
         fer AS (SELECT TRY_CAST(fecha AS DATE) f FROM read_csv_auto('{BRONZE}/cat_feriados_pe.csv'))
    SELECT CAST(STRFTIME(CAST(d AS DATE), '%Y%m%d') AS INTEGER)  AS sk_fecha,
           CAST(d AS DATE), EXTRACT(year FROM d), EXTRACT(quarter FROM d), EXTRACT(month FROM d),
           STRFTIME(CAST(d AS DATE), '%B'), EXTRACT(week FROM d),
           EXTRACT(day FROM d), EXTRACT(dayofweek FROM d), STRFTIME(CAST(d AS DATE), '%A'),
           EXTRACT(dayofweek FROM d) IN (0, 6)                                       AS es_fin_semana,
           CAST(d AS DATE) IN (SELECT f FROM fer)                                    AS es_feriado,
           EXTRACT(dayofweek FROM d) NOT IN (0,6) AND CAST(d AS DATE) NOT IN (SELECT f FROM fer) AS es_dia_habil,
           EXTRACT(day FROM d) IN (14,15,16,29,30,31)                                AS es_quincena,
           CAST(d AS DATE) = LAST_DAY(CAST(d AS DATE))                               AS es_fin_mes,
           CAST(STRFTIME(CAST(d AS DATE), '%Y%m') AS INTEGER)
    FROM cal;

    DELETE FROM gold.dim_hora;
    INSERT INTO gold.dim_hora
    SELECT h, h,
           CASE WHEN h BETWEEN 0 AND 5 THEN 'MADRUGADA' WHEN h BETWEEN 6 AND 11 THEN 'MANANA'
                WHEN h BETWEEN 12 AND 18 THEN 'TARDE' ELSE 'NOCHE' END,
           h BETWEEN 0 AND 5
    FROM (SELECT UNNEST(generate_series(0,23)) AS h);
    """)
    bit(con, "dim_tiempo", t0, 0, con.execute("SELECT count(*) FROM gold.dim_tiempo").fetchone()[0])

    # =====================================================================
    # 2. DIMENSIONES DE CONTEXTO
    # =====================================================================
    t0 = time.time(); log("[2/8] gold.dim_geografia / dim_comercio / dim_canal / dim_tipo_transaccion")
    con.execute(f"""
    DELETE FROM gold.dim_geografia;
    INSERT INTO gold.dim_geografia
    WITH centro AS (SELECT c.ubigeo, AVG(t.latitud) la, AVG(t.longitud) lo
                    FROM silver.transacciones t JOIN silver.clientes c USING (id_cliente)
                    WHERE t.pais_operacion='PER' GROUP BY 1)
    SELECT ROW_NUMBER() OVER (ORDER BY u.ubigeo) AS sk_geografia, u.ubigeo, u.departamento,
           u.provincia, u.distrito,
           CASE WHEN u.departamento IN ('LIMA','CALLAO','ICA','ANCASH','LA LIBERTAD','LAMBAYEQUE','PIURA','TACNA') THEN 'COSTA'
                WHEN u.departamento IN ('CUSCO','PUNO','JUNIN','HUANUCO','CAJAMARCA','AREQUIPA') THEN 'SIERRA'
                ELSE 'SELVA' END, u.indice_ingreso, ce.la, ce.lo
    FROM read_csv_auto('{BRONZE}/cat_ubigeo.csv') u LEFT JOIN centro ce USING (ubigeo)
    UNION ALL SELECT -1,'999999','NO_DETERMINADO','NO_DETERMINADO','NO_DETERMINADO','NO_DETERMINADO',NULL,NULL,NULL;

    DELETE FROM gold.dim_comercio;
    INSERT INTO gold.dim_comercio
    SELECT ROW_NUMBER() OVER (ORDER BY mcc), mcc, descripcion_mcc, rubro, indice_confianza,
           indice_confianza < 0.35
    FROM read_csv_auto('{BRONZE}/cat_mcc.csv')
    UNION ALL SELECT -1,'0000','NO APLICA / TRANSFERENCIA','NO_APLICA',1.0,false;

    DELETE FROM gold.dim_canal;
    INSERT INTO gold.dim_canal
    SELECT ROW_NUMBER() OVER (ORDER BY canal), canal,
           CASE WHEN canal IN ('APP_MOBILE','WEB','API_PARTNER') THEN 'DIGITAL'
                WHEN canal IN ('ATM','POS','CAJERO_HUMANO') THEN 'FISICO' ELSE 'TERCERO' END,
           canal IN ('ATM','POS','CAJERO_HUMANO','AGENTE_CORRESPONSAL'),
           CASE WHEN canal IN ('WEB','API_PARTNER') THEN 'ALTO'
                WHEN canal IN ('APP_MOBILE','AGENTE_CORRESPONSAL') THEN 'MEDIO' ELSE 'BAJO' END
    FROM (SELECT DISTINCT canal FROM silver.transacciones);

    DELETE FROM gold.dim_tipo_transaccion;
    INSERT INTO gold.dim_tipo_transaccion
    SELECT ROW_NUMBER() OVER (ORDER BY tipo_transaccion), tipo_transaccion,
           CASE WHEN tipo_transaccion LIKE 'TRANSFERENCIA%' THEN 'TRANSFERENCIA'
                WHEN tipo_transaccion LIKE 'COMPRA%' THEN 'CONSUMO'
                WHEN tipo_transaccion IN ('RETIRO_ATM','DEPOSITO_AGENTE') THEN 'EFECTIVO'
                ELSE 'PAGOS' END,
           tipo_transaccion NOT IN ('DEPOSITO_AGENTE')
    FROM (SELECT DISTINCT tipo_transaccion FROM silver.transacciones);
    """)
    bit(con, "dim_contexto", t0, 0, 0)

    # =====================================================================
    # 3. DIM_DISPOSITIVO  (senal de red: dispositivo compartido = cuenta mula)
    # =====================================================================
    t0 = time.time(); log("[3/8] gold.dim_dispositivo")
    con.execute("""
    DELETE FROM gold.dim_dispositivo;
    INSERT INTO gold.dim_dispositivo
    WITH d AS (
      SELECT id_dispositivo AS device_id, COUNT(DISTINCT id_cliente) n_cli
      FROM silver.transacciones GROUP BY 1),
    e AS (
      SELECT device_id, MAX(os_familia) os_familia,
             BOOL_OR(is_rooted) rooted, BOOL_OR(is_emulator) emu
      FROM silver.eventos_dispositivo GROUP BY 1)
    SELECT ROW_NUMBER() OVER (ORDER BY d.device_id), d.device_id,
           COALESCE(e.os_familia,'DESCONOCIDO'), COALESCE(e.rooted,false), COALESCE(e.emu,false),
           d.n_cli, d.n_cli > 3
    FROM d LEFT JOIN e USING (device_id)
    UNION ALL SELECT -1,'UNKNOWN','DESCONOCIDO',false,false,0,false;
    """)
    n_comp = con.execute("SELECT count(*) FROM gold.dim_dispositivo WHERE flag_dispositivo_compartido").fetchone()[0]
    log(f"      dispositivos compartidos (>3 clientes): {n_comp:,}  -> senal de red de mulas")
    bit(con, "dim_dispositivo", t0, 0, n_comp)

    # =====================================================================
    # 4. DIM_CLIENTE  ::  SCD TIPO 2
    # =====================================================================
    t0 = time.time(); log("[4/8] gold.dim_cliente  (SCD Tipo 2 desde log CDC)")
    con.execute(f"""
    -- 4.1 Carga inicial: version 1 de cada cliente, vigente desde el inicio del DWH
    DELETE FROM gold.dim_cliente;
    INSERT INTO gold.dim_cliente
    SELECT ROW_NUMBER() OVER (ORDER BY id_cliente) AS sk_cliente, id_cliente, 1,
           documento_masked, tipo_documento, rango_etario, genero, ocupacion,
           segmento_comercial, nivel_riesgo_kyc, flag_pep, estado_cliente, ubigeo,
           CASE WHEN ingreso_declarado_pen IS NULL THEN 'NO_DECLARADO'
                WHEN ingreso_declarado_pen < 1200 THEN 'A_MENOS_1200'
                WHEN ingreso_declarado_pen < 2500 THEN 'B_1200_2500'
                WHEN ingreso_declarado_pen < 5000 THEN 'C_2500_5000'
                WHEN ingreso_declarado_pen < 10000 THEN 'D_5000_10000'
                ELSE 'E_MAS_10000' END,
           canal_captacion, fecha_alta, antiguedad_meses,
           DATE '{FECHA_INICIO_DWH}', DATE '{FECHA_INFINITO}', true,
           md5(CONCAT_WS('|', segmento_comercial, nivel_riesgo_kyc, CAST(flag_pep AS VARCHAR),
                              estado_cliente, ubigeo)),
           dq_score, now()
    FROM silver.clientes;
    """)

    # 4.2 Log CDC: cada cambio trae su fecha efectiva de negocio
    con.execute(f"""
    CREATE OR REPLACE TEMP TABLE cdc AS
    SELECT id_cliente,
           UPPER(TRIM(segmento_comercial)) segmento_comercial,
           UPPER(TRIM(nivel_riesgo_kyc))   nivel_riesgo_kyc,
           CAST(flag_pep AS BOOLEAN)       flag_pep,
           UPPER(TRIM(estado_cliente))     estado_cliente,
           ubigeo,
           TRY_CAST(ingreso_declarado_pen AS DECIMAL(14,2)) ingreso_declarado_pen,
           -- fecha efectiva del cambio (distribuida en la ventana del DWH)
           DATE '2025-04-01' + CAST(hash(id_cliente) % 420 AS INTEGER) AS fecha_cambio,
           md5(CONCAT_WS('|', UPPER(TRIM(segmento_comercial)), UPPER(TRIM(nivel_riesgo_kyc)),
                              CAST(CAST(flag_pep AS BOOLEAN) AS VARCHAR),
                              UPPER(TRIM(estado_cliente)), ubigeo)) AS hash_nuevo
    FROM read_csv_auto('{BRONZE}/crm_clientes_cdc.csv', header=true, sample_size=-1);

    -- 4.3 Solo son cambios reales aquellos cuyo hash difiere de la version vigente
    CREATE OR REPLACE TEMP TABLE cambios AS
    SELECT c.*, d.sk_cliente sk_antiguo, d.version version_antigua
    FROM cdc c JOIN gold.dim_cliente d
      ON c.id_cliente = d.id_cliente AND d.es_vigente
    WHERE c.hash_nuevo <> d.hash_scd2;
    """)
    n_camb = con.execute("SELECT count(*) FROM cambios").fetchone()[0]

    con.execute(f"""
    -- 4.4 Cierre de la version anterior (fecha_fin = dia previo al cambio)
    UPDATE gold.dim_cliente d
    SET fecha_fin_vigencia = c.fecha_cambio - INTERVAL 1 DAY, es_vigente = false
    FROM cambios c
    WHERE d.sk_cliente = c.sk_antiguo;

    -- 4.5 Apertura de la nueva version
    INSERT INTO gold.dim_cliente
    SELECT (SELECT MAX(sk_cliente) FROM gold.dim_cliente) + ROW_NUMBER() OVER (ORDER BY c.id_cliente),
           c.id_cliente, c.version_antigua + 1,
           d.documento_masked, d.tipo_documento, d.rango_etario, d.genero, d.ocupacion,
           c.segmento_comercial, c.nivel_riesgo_kyc, c.flag_pep, c.estado_cliente, c.ubigeo,
           CASE WHEN c.ingreso_declarado_pen IS NULL THEN 'NO_DECLARADO'
                WHEN c.ingreso_declarado_pen < 1200 THEN 'A_MENOS_1200'
                WHEN c.ingreso_declarado_pen < 2500 THEN 'B_1200_2500'
                WHEN c.ingreso_declarado_pen < 5000 THEN 'C_2500_5000'
                WHEN c.ingreso_declarado_pen < 10000 THEN 'D_5000_10000'
                ELSE 'E_MAS_10000' END,
           d.canal_captacion, d.fecha_alta, d.antiguedad_meses,
           c.fecha_cambio, DATE '{FECHA_INFINITO}', true, c.hash_nuevo, d.dq_score, now()
    FROM cambios c JOIN gold.dim_cliente d ON d.sk_cliente = c.sk_antiguo;

    -- 4.6 Miembro UNKNOWN (late arriving dimension / FK huerfana)
    INSERT INTO gold.dim_cliente VALUES
    (-1,-1,0,'****0000','NA','NA','X','NO_DETERMINADO','NO_DETERMINADO','NO_DETERMINADO',false,
     'NO_DETERMINADO','999999','NO_DECLARADO','NO_DETERMINADO',DATE '{FECHA_INICIO_DWH}',0,
     DATE '{FECHA_INICIO_DWH}', DATE '{FECHA_INFINITO}', true,'UNKNOWN',0,now());
    """)
    tot_dim = con.execute("SELECT count(*) FROM gold.dim_cliente").fetchone()[0]
    v2 = con.execute("SELECT count(*) FROM gold.dim_cliente WHERE version > 1").fetchone()[0]
    log(f"      filas dim_cliente={tot_dim:,} | cambios SCD2 aplicados={n_camb:,} | versiones>1={v2:,}")
    bit(con, "dim_cliente_scd2", t0, n_camb, tot_dim, f"cambios={n_camb}")

    # =====================================================================
    # 5. DIM_CUENTA (SCD1)
    # =====================================================================
    t0 = time.time(); log("[5/8] gold.dim_cuenta")
    con.execute("""
    DELETE FROM gold.dim_cuenta;
    INSERT INTO gold.dim_cuenta
    SELECT ROW_NUMBER() OVER (ORDER BY id_cuenta), id_cuenta, id_cliente, tipo_producto,
           CASE WHEN tipo_producto LIKE '%AHORRO%' THEN 'AHORRO'
                WHEN tipo_producto LIKE '%BILLETERA%' OR tipo_producto LIKE '%PREPAGO%' THEN 'DIGITAL'
                WHEN tipo_producto LIKE '%NEGOCIO%' THEN 'EMPRESARIAL' ELSE 'TRANSACCIONAL' END,
           moneda_iso,
           CASE WHEN limite_diario < 5000 THEN 'BAJO' WHEN limite_diario < 15000 THEN 'MEDIO' ELSE 'ALTO' END,
           estado_cuenta, fecha_apertura, now()
    FROM silver.cuentas
    UNION ALL SELECT -1,-1,-1,'NO_DETERMINADO','NO_DETERMINADO','NA','NA','NA',NULL,now();
    """)
    bit(con, "dim_cuenta", t0, 0, con.execute("SELECT count(*) FROM gold.dim_cuenta").fetchone()[0])

    # =====================================================================
    # 6. FACT_TRANSACCION  (ASOF JOIN temporal contra la SCD2)
    # =====================================================================
    t0 = time.time(); log("[6/8] gold.fact_transaccion  (ASOF JOIN temporal SCD2, ~2M filas)")
    con.execute("""
    -- Umbral personalizado de monto atipico: percentil 99.5 POR CLIENTE
    CREATE OR REPLACE TEMP TABLE p995 AS
    SELECT id_cliente, QUANTILE_CONT(monto_pen, 0.995) AS p995_monto
    FROM silver.transacciones GROUP BY 1;
    """)
    con.execute(f"""
    DELETE FROM gold.fact_transaccion;
    INSERT INTO gold.fact_transaccion
    SELECT ROW_NUMBER() OVER (ORDER BY t.timestamp_tx, t.id_transaccion) AS sk_transaccion,
           t.id_transaccion,
           CAST(STRFTIME(t.fecha_tx, '%Y%m%d') AS INTEGER)          AS sk_fecha,
           t.hora_tx                                                AS sk_hora,
           COALESCE(dc.sk_cliente, -1)                              AS sk_cliente,
           COALESCE(dcta.sk_cuenta, -1)                             AS sk_cuenta,
           dcan.sk_canal, dtt.sk_tipo_tx,
           COALESCE(dcom.sk_comercio, -1)                           AS sk_comercio,
           COALESCE(dg.sk_geografia, -1)                            AS sk_geografia,
           COALESCE(ddis.sk_dispositivo, -1)                        AS sk_dispositivo,
           t.timestamp_tx, t.monto_pen, t.monto_original, t.tipo_cambio_aplicado, 1,
           t.estado_transaccion = 'APROBADA'                        AS flag_aprobada,
           t.pais_operacion <> 'PER'                                AS flag_internacional,
           t.hora_tx BETWEEN 0 AND 5                                AS flag_horario_atipico,
           t.monto_pen > p.p995_monto                               AS flag_monto_atipico,
           d.id_transaccion IS NOT NULL                             AS flag_fraude_confirmado,
           d.tipo_fraude,
           COALESCE(d.monto_perdida_pen, 0)                         AS monto_perdida_pen,
           DATE_DIFF('day', t.timestamp_tx, d.fecha_confirmacion)   AS dias_deteccion,
           NULL, NULL,                                              -- score_riesgo lo escribe ETL 03 (Spark)
           t.dq_score, '{BATCH_ID}', now()
    FROM silver.transacciones t
    -- ASOF JOIN: version del cliente VIGENTE el dia de la transaccion (clave del SCD2)
    ASOF LEFT JOIN gold.dim_cliente dc
         ON t.id_cliente = dc.id_cliente AND t.fecha_tx >= dc.fecha_inicio_vigencia
    LEFT JOIN gold.dim_cuenta  dcta ON t.id_cuenta = dcta.id_cuenta
    LEFT JOIN gold.dim_canal   dcan ON t.canal = dcan.canal
    LEFT JOIN gold.dim_tipo_transaccion dtt ON t.tipo_transaccion = dtt.tipo_transaccion
    LEFT JOIN gold.dim_comercio dcom ON t.mcc = dcom.mcc
    LEFT JOIN silver.clientes  sc  ON t.id_cliente = sc.id_cliente
    LEFT JOIN gold.dim_geografia dg ON sc.ubigeo = dg.ubigeo
    LEFT JOIN gold.dim_dispositivo ddis ON t.id_dispositivo = ddis.device_id
    LEFT JOIN p995 p ON t.id_cliente = p.id_cliente
    LEFT JOIN silver.disputas d ON t.id_transaccion = d.id_transaccion;
    """)
    n_f = con.execute("SELECT count(*) FROM gold.fact_transaccion").fetchone()[0]
    n_fr = con.execute("SELECT count(*) FROM gold.fact_transaccion WHERE flag_fraude_confirmado").fetchone()[0]
    n_unk = con.execute("SELECT count(*) FROM gold.fact_transaccion WHERE sk_cliente = -1").fetchone()[0]
    log(f"      hechos={n_f:,} | fraude confirmado={n_fr:,} ({100*n_fr/n_f:.3f}%) | sk_cliente UNKNOWN={n_unk:,}")
    bit(con, "fact_transaccion", t0, n_f, n_f, f"fraude={n_fr}")

    # =====================================================================
    # 7. FACT_ALERTA_AML
    # =====================================================================
    t0 = time.time(); log("[7/8] gold.fact_alerta_aml")
    con.execute("""
    DELETE FROM gold.fact_alerta_aml;
    INSERT INTO gold.fact_alerta_aml
    SELECT ROW_NUMBER() OVER (ORDER BY a.id_alerta), a.id_alerta,
           CAST(STRFTIME(a.fecha_alerta,'%Y%m%d') AS INTEGER),
           COALESCE(dc.sk_cliente,-1), a.regla_disparada, a.monto_involucrado_pen,
           a.estado_investigacion, a.dias_resolucion,
           a.estado_investigacion = 'CERRADA_ROS',
           a.estado_investigacion = 'CERRADA_DESCARTADA',
           -- Costeo por actividad (ABC): S/205 costo-dia analista AML, 12 alertas/dia en triaje L1
           CASE a.estado_investigacion
                WHEN 'CERRADA_DESCARTADA' THEN 17.0                       -- triaje L1
                WHEN 'EN_INVESTIGACION'   THEN 17.0 + a.dias_resolucion*1.7
                WHEN 'ESCALADA'           THEN 120.0 + a.dias_resolucion*3.4
                ELSE 340.0 + a.dias_resolucion*3.4 END,                   -- CERRADA_ROS: expediente UIF
           now()
    FROM silver.alertas_aml a
    ASOF LEFT JOIN gold.dim_cliente dc
         ON a.id_cliente = dc.id_cliente AND a.fecha_alerta >= dc.fecha_inicio_vigencia;
    """)
    fp = con.execute("""SELECT ROUND(100.0*SUM(CASE WHEN flag_falso_positivo THEN 1 ELSE 0 END)/count(*),2),
                               ROUND(SUM(costo_investigacion_pen),0) FROM gold.fact_alerta_aml""").fetchone()
    log(f"      tasa falsos positivos AML={fp[0]}% | costo investigacion acumulado=S/ {fp[1]:,.0f}")
    bit(con, "fact_alerta_aml", t0, 0, 0)

    # =====================================================================
    # 8. AGGREGATE FACT TABLE
    # =====================================================================
    t0 = time.time(); log("[8/8] gold.agg_cliente_mes  (aggregate fact table)")
    con.execute("""
    DELETE FROM gold.agg_cliente_mes;
    INSERT INTO gold.agg_cliente_mes
    SELECT t.periodo_yyyymm, f.sk_cliente, COUNT(*), SUM(f.monto_pen), MAX(f.monto_pen),
           COUNT(DISTINCT f.sk_canal), COUNT(DISTINCT f.sk_dispositivo),
           COUNT(DISTINCT f.flag_internacional),
           SUM(CASE WHEN NOT f.flag_aprobada THEN 1 ELSE 0 END),
           SUM(CASE WHEN f.flag_fraude_confirmado THEN 1 ELSE 0 END),
           SUM(f.monto_perdida_pen),
           COUNT(DISTINCT f.sk_fecha),
           ROUND(AVG(f.monto_pen),2)
    FROM gold.fact_transaccion f JOIN gold.dim_tiempo t ON f.sk_fecha = t.sk_fecha
    GROUP BY 1,2;
    """)
    n_agg = con.execute("SELECT count(*) FROM gold.agg_cliente_mes").fetchone()[0]
    log(f"      filas agregadas={n_agg:,}  (compresion {n_f/n_agg:.1f}x vs tabla de hechos)")
    bit(con, "agg_cliente_mes", t0, n_f, n_agg)

    # ---- Linaje ---------------------------------------------------------
    con.execute("DELETE FROM gov.linaje;")
    linaje = [
        ("L01", "CRM_SALESFORCE.crm_clientes", "silver.clientes", "DEDUP+TOKENIZACION+DQ", "etl_01", "BRONZE", "SILVER", "Dedup por id_cliente, SHA-256 sobre PII, 6 reglas DQ"),
        ("L02", "CORE_T24.core_cuentas", "silver.cuentas", "NORMALIZACION_ISO+FK_CHECK", "etl_01", "BRONZE", "SILVER", "Moneda a ISO-4217, validacion de integridad referencial"),
        ("L03", "SWITCH.transacciones", "silver.transacciones", "DEDUP+CONVERSION_FX", "etl_01", "BRONZE", "SILVER", "Dedup por id_transaccion, conversion a PEN con TC SBS"),
        ("L04", "APP.eventos_app_jsonl", "silver.eventos_dispositivo", "FLATTEN_JSON+SCHEMA_DRIFT", "etl_01", "BRONZE", "SILVER", "Aplanado de estructuras anidadas, default en schema drift"),
        ("L05", "silver.clientes + crm_clientes_cdc", "gold.dim_cliente", "SCD_TIPO_2", "etl_02", "SILVER", "GOLD", "Historizacion por hash de atributos, cierre y apertura de versiones"),
        ("L06", "silver.transacciones", "gold.fact_transaccion", "ASOF_JOIN+CONFORMACION_SK", "etl_02", "SILVER", "GOLD", "Asignacion de sk_cliente vigente a la fecha de la transaccion"),
        ("L07", "silver.disputas", "gold.fact_transaccion.flag_fraude_confirmado", "ENRIQUECIMIENTO_ETIQUETA", "etl_02", "SILVER", "GOLD", "Etiqueta supervisada con label delay de 2 a 75 dias"),
        ("L08", "gold.fact_transaccion", "gold.agg_cliente_mes", "AGREGACION", "etl_02", "GOLD", "GOLD", "Pre-agregado diario por cliente para dashboards"),
        ("L09", "silver.transacciones + eventos", "gold.feature_store_tx", "WINDOW_FUNCTIONS_SPARK", "etl_03", "SILVER", "GOLD", "24 features de velocidad, desviacion, geo y dispositivo"),
        ("L10", "gold.feature_store_tx", "gold.fact_transaccion.score_riesgo", "SCORING", "etl_03", "GOLD", "GOLD", "Score de riesgo por reglas ponderadas + banda de decision"),
    ]
    con.executemany("INSERT INTO gov.linaje VALUES (?,?,?,?,?,?,?,?)", linaje)

    con.close()
    print("-" * 78)
    print(f" ETL 02 finalizado en {time.time()-t_all:,.1f} s")
    print("=" * 78)


if __name__ == "__main__":
    main()
