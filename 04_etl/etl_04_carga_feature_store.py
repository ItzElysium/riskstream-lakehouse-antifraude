"""
================================================================================
 RISKSTREAM | ETL 04 : CARGA DE FEATURE STORE AL DWH + ACTUALIZACION DE SCORE
================================================================================
Cierra el ciclo: el resultado del job Spark (parquet particionado) se materializa
en gold.feature_store_tx y propaga score_riesgo / banda_riesgo a la tabla de
hechos, de modo que Power BI consulte una sola fuente de verdad.

Ejecucion:  python3 etl_04_carga_feature_store.py
================================================================================
"""
import os, time, uuid
from datetime import datetime
import duckdb

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
FS = os.path.join(BASE, "02_datalake", "gold", "feature_store_tx")
DB = os.path.join(BASE, "02_datalake", "riskstream_dwh.duckdb")
BATCH_ID = f"F{datetime.now().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:6]}"


def main():
    t0 = time.time()
    print("=" * 78); print(f" ETL 04 CARGA FEATURE STORE   |   batch = {BATCH_ID}"); print("=" * 78)
    con = duckdb.connect(DB)
    con.execute("PRAGMA threads=2; PRAGMA memory_limit='2GB';")

    con.execute(f"""
    DELETE FROM gold.feature_store_tx;
    INSERT INTO gold.feature_store_tx
    SELECT id_transaccion, id_cliente, timestamp_tx, fecha_tx,
           f_tx_ult_1h, f_tx_ult_24h, f_tx_ult_7d, f_monto_ult_24h_pen, f_monto_ult_7d_pen,
           f_monto_prom_30d, f_monto_std_30d, f_zscore_monto, f_ratio_monto_vs_prom,
           f_seg_desde_tx_previa, f_km_desde_tx_previa, f_velocidad_kmh, f_flag_geo_imposible,
           f_dispositivo_nuevo, f_n_clientes_x_disposit, f_sim_swap_72h, f_rooted_o_emulador,
           f_login_fallidos_24h, f_contraparte_nueva, f_n_contrapartes_30d,
           y_fraude, now()
    FROM read_parquet('{FS}/*/*.parquet', hive_partitioning=true);
    """)
    n = con.execute("SELECT count(*) FROM gold.feature_store_tx").fetchone()[0]
    print(f"  gold.feature_store_tx: {n:,} filas")

    # Propagacion del score a la tabla de hechos (una sola fuente de verdad)
    con.execute(f"""
    CREATE OR REPLACE TEMP TABLE sc AS
    SELECT id_transaccion, score_riesgo, banda_riesgo
    FROM read_parquet('{FS}/*/*.parquet', hive_partitioning=true);

    UPDATE gold.fact_transaccion f
    SET score_riesgo = sc.score_riesgo, banda_riesgo = sc.banda_riesgo
    FROM sc WHERE f.id_transaccion = sc.id_transaccion;
    """)
    act = con.execute("SELECT count(*) FROM gold.fact_transaccion WHERE score_riesgo IS NOT NULL").fetchone()[0]
    print(f"  hechos con score actualizado: {act:,}")

    print("\n  --- Matriz de decision: banda de riesgo vs fraude confirmado ---")
    for r in con.execute("""
        SELECT banda_riesgo,
               COUNT(*) n_tx,
               SUM(CASE WHEN flag_fraude_confirmado THEN 1 ELSE 0 END) n_fraude,
               ROUND(100.0*SUM(CASE WHEN flag_fraude_confirmado THEN 1 ELSE 0 END)/COUNT(*),3) tasa_pct,
               ROUND(SUM(monto_perdida_pen),0) perdida_pen
        FROM gold.fact_transaccion WHERE banda_riesgo IS NOT NULL
        GROUP BY 1 ORDER BY tasa_pct DESC""").fetchall():
        print(f"    {r[0]:<9} tx={r[1]:>9,}  fraude={r[2]:>6,}  tasa={r[3]:>6.3f}%  perdida=S/{r[4]:>12,.0f}")

    con.execute("INSERT INTO gov.bitacora_ejecucion VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                [BATCH_ID, "etl_04_feature_store", "GOLD", datetime.fromtimestamp(t0), datetime.now(),
                 round(time.time() - t0, 3), n, n, 0, "OK", "carga desde Spark"])
    con.close()
    print(f"\n ETL 04 finalizado en {time.time()-t0:,.1f} s")


if __name__ == "__main__":
    main()
