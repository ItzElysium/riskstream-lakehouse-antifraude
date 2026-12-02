"""
================================================================================
 RISKSTREAM | ETL 01 : BRONZE -> SILVER
================================================================================
Responsabilidades de esta capa (Data Quality Gate):
  1. Ingesta de 6 fuentes heterogeneas (CSV, Parquet particionado, JSON Lines)
  2. Deduplicacion e idempotencia (re-ejecutable sin efectos colaterales)
  3. Conformacion de tipos, dominios y codigos (ISO-4217, ubigeo INEI)
  4. Conversion monetaria a moneda unica (PEN) con tipo de cambio SBS del dia
  5. Tokenizacion / enmascaramiento de PII  -> politica GOB-05 (Ley N.o 29733)
  6. Ejecucion del MOTOR DE REGLAS DE CALIDAD (6 dimensiones DAMA-DMBOK)
  7. Cuarentena de registros no conformes + bitacora de linaje y auditoria

Ejecucion:  python3 etl_01_bronze_to_silver.py
================================================================================
"""
import json, os, time, uuid, hashlib
from datetime import datetime

import duckdb

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BRONZE = os.path.join(BASE, "02_datalake", "bronze")
SILVER = os.path.join(BASE, "02_datalake", "silver")
DB = os.path.join(BASE, "02_datalake", "riskstream_dwh.duckdb")
DDL = os.path.join(BASE, "03_modelo", "ddl_lakehouse.sql")
REGLAS = os.path.join(BASE, "06_gobierno", "reglas_calidad.json")

BATCH_ID = f"B{datetime.now().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:6]}"
# Sal de tokenizacion PII: se lee de una variable de entorno. El valor por defecto es solo
# para la demo local con datos sinteticos. En produccion: Azure Key Vault / KMS, rotacion trimestral.
SALT = os.environ.get("RISKSTREAM_SALT", "demo-local-solo-datos-sinteticos")


def log(msg): print(f"  {msg}", flush=True)


def bitacora(con, proceso, capa, t0, leidas, escritas, cuarentena, estado="OK", msg=""):
    con.execute("""INSERT INTO gov.bitacora_ejecucion VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                [BATCH_ID, proceso, capa, datetime.fromtimestamp(t0), datetime.now(),
                 round(time.time() - t0, 3), leidas, escritas, cuarentena, estado, msg])


# ============================================================================
def main():
    t_all = time.time()
    print("=" * 78); print(f" ETL 01 BRONZE -> SILVER   |   batch_id = {BATCH_ID}"); print("=" * 78)

    con = duckdb.connect(DB)
    con.execute("PRAGMA threads=2; PRAGMA memory_limit='2GB';")
    con.execute(open(DDL).read())
    con.execute(f"CREATE OR REPLACE MACRO tok(x) AS md5(concat('{SALT}', CAST(x AS VARCHAR)));")

    # ------------------------------------------------------------------ #
    # 1. CLIENTES : dedup + validaciones + tokenizacion PII
    # ------------------------------------------------------------------ #
    t0 = time.time(); log("[1/6] silver.clientes")
    con.execute(f"""
    CREATE OR REPLACE TEMP TABLE stg_clientes AS
    SELECT * FROM read_csv_auto('{BRONZE}/crm_clientes.csv', header=true, sample_size=-1);
    """)
    leidas = con.execute("SELECT count(*) FROM stg_clientes").fetchone()[0]

    con.execute(f"""
    CREATE OR REPLACE TEMP TABLE cli_dedup AS
    -- Idempotencia: se conserva la ultima version por id_cliente (fecha_extraccion desc)
    SELECT * EXCLUDE (rn) FROM (
        SELECT *, ROW_NUMBER() OVER (PARTITION BY id_cliente
                                     ORDER BY fecha_extraccion DESC, nombre_completo) rn
        FROM stg_clientes) WHERE rn = 1;
    """)

    con.execute(f"""
    CREATE OR REPLACE TEMP TABLE cli_val AS
    SELECT
        id_cliente,
        UPPER(TRIM(tipo_documento))                                   AS tipo_documento,
        CAST(numero_documento AS VARCHAR)                             AS documento_raw,
        UPPER(TRIM(COALESCE(segmento_comercial,'NO_DEFINIDO')))       AS segmento_comercial,
        TRY_CAST(fecha_nacimiento AS DATE)                            AS fecha_nacimiento,
        TRY_CAST(fecha_alta AS DATE)                                  AS fecha_alta,
        email, telefono, nombre_completo, genero, ubigeo, ocupacion,
        TRY_CAST(ingreso_declarado_pen AS DECIMAL(14,2))              AS ingreso_declarado_pen,
        CAST(flag_pep AS BOOLEAN)                                     AS flag_pep,
        UPPER(TRIM(nivel_riesgo_kyc))                                 AS nivel_riesgo_kyc,
        UPPER(TRIM(canal_captacion))                                  AS canal_captacion,
        UPPER(TRIM(estado_cliente))                                   AS estado_cliente,
        TRY_CAST(fecha_extraccion AS TIMESTAMP)                       AS fecha_extraccion,
        -- ---------- EVALUACION DE REGLAS DE CALIDAD (por registro) ----------
        (regexp_matches(email, '^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{{2,}}$'))            AS r_dq001_email,
        (tipo_documento <> 'DNI' OR length(CAST(numero_documento AS VARCHAR)) = 8)               AS r_dq002_doc,
        (ingreso_declarado_pen IS NOT NULL)                                                     AS r_dq003_ingreso,
        (TRY_CAST(fecha_nacimiento AS DATE) BETWEEN DATE '1926-01-01' AND DATE '2008-12-31')    AS r_dq004_fnac,
        (ubigeo IN (SELECT ubigeo FROM read_csv_auto('{BRONZE}/cat_ubigeo.csv')))               AS r_dq005_ubigeo,
        (UPPER(TRIM(nivel_riesgo_kyc)) IN ('BAJO','MEDIO','ALTO'))                              AS r_dq006_kyc
    FROM cli_dedup;
    """)

    con.execute("""
    CREATE OR REPLACE TEMP TABLE cli_scored AS
    SELECT *,
        ROUND(100.0 * ( CAST(r_dq001_email AS INT)+CAST(r_dq002_doc AS INT)+CAST(r_dq003_ingreso AS INT)
                      + CAST(r_dq004_fnac AS INT)+CAST(r_dq005_ubigeo AS INT)+CAST(r_dq006_kyc AS INT))/6.0, 2) AS dq_score,
        CONCAT_WS('|',
            CASE WHEN NOT r_dq001_email   THEN 'DQ001_EMAIL_INVALIDO'   END,
            CASE WHEN NOT r_dq002_doc     THEN 'DQ002_DOC_LONGITUD'     END,
            CASE WHEN NOT r_dq003_ingreso THEN 'DQ003_INGRESO_NULO'     END,
            CASE WHEN NOT r_dq004_fnac    THEN 'DQ004_FNAC_FUERA_RANGO' END,
            CASE WHEN NOT r_dq005_ubigeo  THEN 'DQ005_UBIGEO_INVALIDO'  END,
            CASE WHEN NOT r_dq006_kyc     THEN 'DQ006_KYC_DOMINIO'      END) AS dq_flags
    FROM cli_val;
    """)

    # Regla BLOQUEANTE: fecha de nacimiento fuera de rango -> cuarentena (no entra a silver)
    con.execute(f"""
    INSERT INTO gov.cuarentena
    SELECT '{BATCH_ID}','bronze.crm_clientes', CAST(id_cliente AS VARCHAR), dq_flags,
           CONCAT('doc=', documento_raw, ';ubigeo=', ubigeo), now(), 'PENDIENTE'
    FROM cli_scored WHERE NOT r_dq004_fnac;
    """)
    cuar = con.execute(f"SELECT count(*) FROM gov.cuarentena WHERE batch_id='{BATCH_ID}'").fetchone()[0]

    con.execute(f"""
    DELETE FROM silver.clientes;
    INSERT INTO silver.clientes
    SELECT
        id_cliente, tipo_documento,
        tok(documento_raw)                                            AS documento_token,
        CONCAT('****', RIGHT(documento_raw, 4))                       AS documento_masked,
        tok(nombre_completo)                                          AS nombre_token,
        r_dq001_email                                                 AS email_valido,
        CASE WHEN r_dq001_email THEN SPLIT_PART(email,'@',2) END      AS email_dominio,
        fecha_nacimiento,
        DATE_DIFF('year', fecha_nacimiento, DATE '2026-06-30')        AS edad,
        CASE WHEN DATE_DIFF('year', fecha_nacimiento, DATE '2026-06-30') < 26 THEN '18-25'
             WHEN DATE_DIFF('year', fecha_nacimiento, DATE '2026-06-30') < 36 THEN '26-35'
             WHEN DATE_DIFF('year', fecha_nacimiento, DATE '2026-06-30') < 51 THEN '36-50'
             WHEN DATE_DIFF('year', fecha_nacimiento, DATE '2026-06-30') < 66 THEN '51-65'
             ELSE '66+' END                                           AS rango_etario,
        genero,
        CASE WHEN r_dq005_ubigeo THEN ubigeo ELSE '999999' END        AS ubigeo,
        ocupacion, segmento_comercial, ingreso_declarado_pen, flag_pep, nivel_riesgo_kyc,
        fecha_alta,
        DATE_DIFF('month', fecha_alta, DATE '2026-06-30')             AS antiguedad_meses,
        canal_captacion, estado_cliente, fecha_extraccion, dq_score, dq_flags,
        'CRM_SALESFORCE', now(), '{BATCH_ID}'
    FROM cli_scored WHERE r_dq004_fnac;
    """)
    esc = con.execute("SELECT count(*) FROM silver.clientes").fetchone()[0]
    log(f"      leidas={leidas:,} -> silver={esc:,} | cuarentena={cuar:,} | dedup={leidas-esc-cuar:,}")
    bitacora(con, "etl_01_clientes", "SILVER", t0, leidas, esc, cuar)

    # ------------------------------------------------------------------ #
    # 2. CUENTAS : normalizacion ISO-4217 + integridad referencial
    # ------------------------------------------------------------------ #
    t0 = time.time(); log("[2/6] silver.cuentas")
    con.execute(f"""
    DELETE FROM silver.cuentas;
    INSERT INTO silver.cuentas
    WITH stg AS (SELECT * FROM read_csv_auto('{BRONZE}/core_cuentas.csv', header=true, sample_size=-1)),
    norm AS (
      SELECT id_cuenta, id_cliente, UPPER(TRIM(tipo_producto)) tipo_producto,
        CASE WHEN UPPER(TRIM(moneda)) IN ('PEN','SOLES','S/','S/.') THEN 'PEN'
             WHEN UPPER(TRIM(moneda)) IN ('USD','DOLARES','$')      THEN 'USD'
             ELSE 'DESCONOCIDA' END                                  AS moneda_iso,
        TRY_CAST(fecha_apertura AS DATE) fecha_apertura,
        TRY_CAST(limite_diario AS DECIMAL(14,2)) limite_diario,
        UPPER(TRIM(estado_cuenta)) estado_cuenta,
        TRY_CAST(saldo_actual AS DECIMAL(16,2)) saldo_actual
      FROM stg)
    SELECT n.id_cuenta, n.id_cliente, n.tipo_producto, n.moneda_iso, n.fecha_apertura,
           n.limite_diario, n.estado_cuenta, n.saldo_actual,
           (c.id_cliente IS NULL)                                     AS flag_fk_huerfana,
           ROUND(100.0*(CAST(n.moneda_iso<>'DESCONOCIDA' AS INT)
                      + CAST(n.saldo_actual >= 0 AS INT)
                      + CAST(c.id_cliente IS NOT NULL AS INT))/3.0,2) AS dq_score,
           CONCAT_WS('|', CASE WHEN n.moneda_iso='DESCONOCIDA' THEN 'DQ010_MONEDA_NO_ISO' END,
                          CASE WHEN n.saldo_actual < 0 THEN 'DQ011_SALDO_NEGATIVO' END,
                          CASE WHEN c.id_cliente IS NULL THEN 'DQ012_FK_HUERFANA' END) AS dq_flags,
           'CORE_T24', now(), '{BATCH_ID}'
    FROM norm n LEFT JOIN silver.clientes c ON n.id_cliente = c.id_cliente;
    """)
    n_cta = con.execute("SELECT count(*) FROM silver.cuentas").fetchone()[0]
    huer = con.execute("SELECT count(*) FROM silver.cuentas WHERE flag_fk_huerfana").fetchone()[0]
    log(f"      cuentas={n_cta:,} | FK huerfanas detectadas={huer:,}")
    bitacora(con, "etl_01_cuentas", "SILVER", t0, n_cta, n_cta, 0)

    # ------------------------------------------------------------------ #
    # 3. TRANSACCIONES : parquet particionado + conversion FX + dedup
    # ------------------------------------------------------------------ #
    t0 = time.time(); log("[3/6] silver.transacciones  (parquet particionado, ~2M filas)")
    con.execute(f"""
    DELETE FROM silver.transacciones;
    INSERT INTO silver.transacciones
    WITH stg AS (
        SELECT * FROM read_parquet('{BRONZE}/transacciones/*/*/*.parquet', hive_partitioning=true)
    ),
    dedup AS (   -- reintentos del switch: misma id_transaccion duplicada
        SELECT * EXCLUDE (rn) FROM (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY id_transaccion ORDER BY timestamp_tx) rn FROM stg
        ) WHERE rn = 1
    ),
    fx AS (SELECT TRY_CAST(fecha AS DATE) fecha, tc_venta FROM read_csv_auto('{BRONZE}/cat_tipo_cambio.csv'))
    SELECT d.id_transaccion, d.id_cuenta, d.id_cliente, d.timestamp_tx,
           CAST(d.timestamp_tx AS DATE)                      AS fecha_tx,
           EXTRACT(hour FROM d.timestamp_tx)                 AS hora_tx,
           d.tipo_transaccion, d.canal,
           d.monto                                           AS monto_original,
           CASE WHEN UPPER(TRIM(d.moneda)) IN ('PEN','SOLES','S/','S/.') THEN 'PEN'
                WHEN UPPER(TRIM(d.moneda)) IN ('USD','$')                THEN 'USD'
                ELSE 'PEN' END                               AS moneda_iso,
           COALESCE(fx.tc_venta, 3.75)                       AS tipo_cambio_aplicado,
           ROUND(CASE WHEN UPPER(TRIM(d.moneda)) LIKE 'USD%' THEN d.monto * COALESCE(fx.tc_venta,3.75)
                      ELSE d.monto END, 2)                   AS monto_pen,
           d.mcc, d.id_comercio, d.pais_operacion, d.latitud, d.longitud,
           d.id_dispositivo, d.ip_hash, d.estado_transaccion, d.id_contraparte,
           ROUND(100.0*(CAST(d.monto IS NOT NULL AS INT)
                      + CAST(COALESCE(d.monto,0) > 0 AS INT)
                      + CAST(d.timestamp_tx BETWEEN TIMESTAMP '2025-01-01' AND TIMESTAMP '2026-07-01' AS INT))/3.0,2),
           CONCAT_WS('|', CASE WHEN d.monto IS NULL THEN 'DQ020_MONTO_NULO' END,
                          CASE WHEN d.monto <= 0    THEN 'DQ021_MONTO_NO_POSITIVO' END),
           'SWITCH_TRANSACCIONAL', now(), '{BATCH_ID}'
    FROM dedup d LEFT JOIN fx ON CAST(d.timestamp_tx AS DATE) = fx.fecha
    WHERE d.monto IS NOT NULL AND d.monto > 0;   -- regla BLOQUEANTE DQ020/DQ021
    """)
    n_tx = con.execute("SELECT count(*) FROM silver.transacciones").fetchone()[0]
    n_raw = con.execute(f"SELECT count(*) FROM read_parquet('{BRONZE}/transacciones/*/*/*.parquet')").fetchone()[0]
    log(f"      bronze={n_raw:,} -> silver={n_tx:,}  (descartadas {n_raw-n_tx:,} por dedup/monto invalido)")
    bitacora(con, "etl_01_transacciones", "SILVER", t0, n_raw, n_tx, n_raw - n_tx)

    # ------------------------------------------------------------------ #
    # 4. EVENTOS DE DISPOSITIVO : JSON semiestructurado -> tabular
    # ------------------------------------------------------------------ #
    t0 = time.time(); log("[4/6] silver.eventos_dispositivo  (JSONL, schema drift)")
    con.execute(f"""
    DELETE FROM silver.eventos_dispositivo;
    INSERT INTO silver.eventos_dispositivo
    SELECT event_id, CAST(id_cliente AS BIGINT), TRY_CAST(event_ts AS TIMESTAMP), event_type,
           device.device_id,
           SPLIT_PART(device.os, ' ', 1)                       AS os_familia,
           SPLIT_PART(device.os, ' ', 2)                       AS os_version,
           device.app_version,
           device.is_rooted, device.is_emulator,
           network.vpn_detected,
           COALESCE(risk_signals.sim_swap_72h, false)          AS sim_swap_72h,
           COALESCE(risk_signals.biometric_ok, true)           AS biometric_ok,
           (risk_signals IS NULL)                              AS flag_schema_incompleto,
           now(), '{BATCH_ID}'
    FROM read_json_auto('{BRONZE}/eventos_dispositivo/eventos_app.jsonl',
                        format='newline_delimited', union_by_name=true, sample_size=-1);
    """)
    n_ev = con.execute("SELECT count(*) FROM silver.eventos_dispositivo").fetchone()[0]
    drift = con.execute("SELECT count(*) FROM silver.eventos_dispositivo WHERE flag_schema_incompleto").fetchone()[0]
    log(f"      eventos={n_ev:,} | con schema drift={drift:,} (imputados con default)")
    bitacora(con, "etl_01_eventos", "SILVER", t0, n_ev, n_ev, 0)

    # ------------------------------------------------------------------ #
    # 5. AML + DISPUTAS  (se dejan como vistas conformadas en silver)
    # ------------------------------------------------------------------ #
    t0 = time.time(); log("[5/6] silver.alertas_aml / silver.disputas")
    con.execute(f"""
    CREATE OR REPLACE TABLE silver.alertas_aml AS
    SELECT id_alerta, id_cliente, TRY_CAST(fecha_alerta AS DATE) fecha_alerta, regla_disparada,
           TRY_CAST(monto_involucrado_pen AS DECIMAL(16,2)) monto_involucrado_pen,
           estado_investigacion, dias_resolucion, analista_asignado,
           now() AS _audit_load_ts, '{BATCH_ID}' AS _audit_batch_id
    FROM read_csv_auto('{BRONZE}/aml_alertas.csv', header=true, sample_size=-1);

    CREATE OR REPLACE TABLE silver.disputas AS
    SELECT id_caso, id_transaccion, TRY_CAST(fecha_confirmacion AS TIMESTAMP) fecha_confirmacion,
           tipo_fraude, TRY_CAST(monto_perdida_pen AS DECIMAL(16,2)) monto_perdida_pen, canal_reclamo,
           now() AS _audit_load_ts, '{BATCH_ID}' AS _audit_batch_id
    FROM read_csv_auto('{BRONZE}/disputas_chargebacks.csv', header=true, sample_size=-1)
    -- unicidad de la etiqueta: 1 caso por transaccion (evita fan-out 1:N en el hecho)
    QUALIFY ROW_NUMBER() OVER (PARTITION BY id_transaccion ORDER BY fecha_confirmacion) = 1;
    """)
    n_aml = con.execute("SELECT count(*) FROM silver.alertas_aml").fetchone()[0]
    n_dsp = con.execute("SELECT count(*) FROM silver.disputas").fetchone()[0]
    log(f"      alertas_aml={n_aml:,} | disputas={n_dsp:,}")
    bitacora(con, "etl_01_aml_disputas", "SILVER", t0, n_aml + n_dsp, n_aml + n_dsp, 0)

    # ------------------------------------------------------------------ #
    # 6. MOTOR DE REGLAS DE CALIDAD (evaluacion agregada + semaforo)
    # ------------------------------------------------------------------ #
    t0 = time.time(); log("[6/6] motor de reglas de calidad DAMA")
    reglas = json.load(open(REGLAS, encoding="utf-8"))
    con.execute("DELETE FROM gov.reglas_calidad;")
    for r in reglas:
        con.execute("INSERT INTO gov.reglas_calidad VALUES (?,?,?,?,?,?,?,?,?,?)",
                    [r["id_regla"], r["dimension_dama"], r["tabla_objetivo"], r["campo_objetivo"],
                     r["descripcion"], r["expresion_sql"], r["severidad"],
                     r["umbral_aceptacion_pct"], r["accion_si_falla"], r["responsable"]])

    con.execute(f"DELETE FROM gov.resultados_calidad WHERE batch_id='{BATCH_ID}';")
    fails = 0
    for r in reglas:
        try:
            tot, ok = con.execute(
                f"SELECT count(*), SUM(CASE WHEN {r['expresion_sql']} THEN 1 ELSE 0 END) "
                f"FROM {r['tabla_objetivo']}").fetchone()
            ok = ok or 0
            pct = round(100.0 * ok / tot, 3) if tot else 100.0
            res = "PASS" if pct >= r["umbral_aceptacion_pct"] else (
                  "FAIL" if r["severidad"] in ("BLOQUEANTE", "ALTA") else "WARN")
            if res == "FAIL":
                fails += 1
            con.execute("INSERT INTO gov.resultados_calidad VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        [f"{BATCH_ID}_{r['id_regla']}", r["id_regla"], BATCH_ID, datetime.now(),
                         tot, ok, tot - ok, pct, r["umbral_aceptacion_pct"], res, r["accion_si_falla"]])
        except Exception as e:
            log(f"      ! regla {r['id_regla']} no evaluable: {str(e)[:70]}")

    resumen = con.execute(f"""
        SELECT resultado, count(*) FROM gov.resultados_calidad
        WHERE batch_id='{BATCH_ID}' GROUP BY 1 ORDER BY 1""").fetchall()
    log(f"      resultados: {dict(resumen)}")
    bitacora(con, "etl_01_calidad", "GOV", t0, len(reglas), len(reglas) - fails, fails,
             "OK" if fails == 0 else "DEGRADADO")

    # ---- Export silver a parquet (formato abierto, portable a Spark/Databricks)
    os.makedirs(SILVER, exist_ok=True)
    for t in ["clientes", "cuentas", "transacciones", "eventos_dispositivo", "alertas_aml", "disputas"]:
        con.execute(f"COPY silver.{t} TO '{SILVER}/{t}.parquet' (FORMAT PARQUET, COMPRESSION ZSTD);")

    con.close()
    print("-" * 78)
    print(f" ETL 01 finalizado en {time.time()-t_all:,.1f} s   |   batch={BATCH_ID}")
    print("=" * 78)


if __name__ == "__main__":
    main()
