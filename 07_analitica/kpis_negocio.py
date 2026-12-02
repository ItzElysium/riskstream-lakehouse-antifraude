"""
================================================================================
 RISKSTREAM | CAPA ANALITICA : EJECUCION DE KPIs Y EXPORTACION A POWER BI
================================================================================
Ejecuta las consultas de negocio sobre el modelo estrella, imprime el resumen
ejecutivo y exporta cada resultado a CSV para el modelo semantico de Power BI.

Ejecucion:  python3 kpis_negocio.py
================================================================================
"""
import os
import duckdb

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DB = os.path.join(BASE, "02_datalake", "riskstream_dwh.duckdb")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "salidas_powerbi")
SQL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "consultas_negocio.sql")


def separar_consultas(texto):
    """Divide el archivo .sql por los encabezados Qxx y devuelve (nombre, sql)."""
    bloques, actual, nombre = [], [], None
    for linea in texto.splitlines():
        if linea.strip().startswith("-- Q") and "|" in linea:
            if nombre:
                bloques.append((nombre, "\n".join(actual)))
            nombre = linea.strip("- ").split("|")[0].strip()
            actual = []
        elif nombre and not linea.strip().startswith("--"):
            actual.append(linea)
    if nombre:
        bloques.append((nombre, "\n".join(actual)))
    return [(n, s.strip().rstrip(";")) for n, s in bloques if s.strip()]


def main():
    os.makedirs(OUT, exist_ok=True)
    con = duckdb.connect(DB, read_only=True)
    con.execute("PRAGMA threads=2;")
    consultas = separar_consultas(open(SQL, encoding="utf-8").read())

    print("=" * 78); print(" KPIs DE NEGOCIO - RISKSTREAM"); print("=" * 78)
    for nombre, sql in consultas:
        try:
            df = con.execute(sql).df()
            df.to_csv(os.path.join(OUT, f"{nombre}.csv"), index=False)
            print(f"\n  [{nombre}]  {len(df):,} filas -> salidas_powerbi/{nombre}.csv")
        except Exception as e:
            print(f"\n  [{nombre}]  ERROR: {str(e)[:120]}")

    # ---------------------------------------------------------------- resumen
    print("\n" + "=" * 78); print(" RESUMEN EJECUTIVO"); print("=" * 78)

    r = con.execute("""
        SELECT COUNT(*) n_tx, ROUND(SUM(monto_pen)/1e6,1) monto_mm,
               SUM(CASE WHEN flag_fraude_confirmado THEN 1 ELSE 0 END) n_fraude,
               ROUND(SUM(monto_perdida_pen),0) perdida,
               ROUND(10000.0*SUM(monto_perdida_pen)/SUM(monto_pen),2) bps
        FROM gold.fact_transaccion""").fetchone()
    print(f"  Volumen procesado      : {r[0]:,} transacciones | S/ {r[1]:,.1f} MM")
    print(f"  Fraude confirmado      : {r[2]:,} casos | perdida S/ {r[3]:,.0f} ({r[4]} bps del transado)")

    r = con.execute("""
        SELECT ROUND(100.0*SUM(CASE WHEN banda_riesgo IN ('ALTO','CRITICO') THEN 1 ELSE 0 END)/COUNT(*),2),
               ROUND(100.0*SUM(CASE WHEN banda_riesgo IN ('ALTO','CRITICO') AND flag_fraude_confirmado THEN 1 ELSE 0 END)
                     /NULLIF(SUM(CASE WHEN flag_fraude_confirmado THEN 1 ELSE 0 END),0),1),
               ROUND(SUM(CASE WHEN banda_riesgo IN ('ALTO','CRITICO') THEN monto_perdida_pen ELSE 0 END),0)
        FROM gold.fact_transaccion WHERE banda_riesgo IS NOT NULL""").fetchone()
    print(f"  Motor de scoring       : con friccion en {r[0]}% de las tx captura {r[1]}% del fraude "
          f"(S/ {r[2]:,.0f} interceptables)")

    r = con.execute("""
        SELECT COUNT(*), ROUND(100.0*SUM(CASE WHEN flag_falso_positivo THEN 1 ELSE 0 END)/COUNT(*),1),
               ROUND(SUM(costo_investigacion_pen),0),
               ROUND(SUM(CASE WHEN flag_falso_positivo THEN costo_investigacion_pen ELSE 0 END),0)
        FROM gold.fact_alerta_aml""").fetchone()
    print(f"  Motor AML legado       : {r[0]:,} alertas | {r[1]}% falsos positivos | "
          f"costo S/ {r[2]:,.0f} (S/ {r[3]:,.0f} desperdiciados)")

    r = con.execute("""
        SELECT COUNT(*) FILTER (WHERE version > 1), COUNT(DISTINCT id_cliente)
        FROM gold.dim_cliente WHERE sk_cliente <> -1""").fetchone()
    print(f"  Historizacion SCD2     : {r[0]:,} versiones historicas sobre {r[1]:,} clientes")

    r = con.execute("""
        SELECT ROUND(AVG(pct_conformidad),2), SUM(CASE WHEN resultado='FAIL' THEN 1 ELSE 0 END), COUNT(*)
        FROM gov.resultados_calidad""").fetchone()
    print(f"  Calidad de datos       : conformidad promedio {r[0]}% | {r[1]} de {r[2]} reglas en FAIL")

    r = con.execute("SELECT COUNT(*) FROM gov.cuarentena WHERE estado_remediacion='PENDIENTE'").fetchone()
    print(f"  Cuarentena             : {r[0]:,} registros pendientes de remediacion")

    r = con.execute("""
        SELECT ROUND(SUM(duracion_seg),1), SUM(filas_escritas)
        FROM gov.bitacora_ejecucion""").fetchone()
    print(f"  Pipeline               : {r[0]:,} s de computo acumulado | {r[1]:,} filas escritas")

    # -------- caso de negocio
    r = con.execute("""
        WITH b AS (SELECT SUM(CASE WHEN banda_riesgo IN ('ALTO','CRITICO') THEN monto_perdida_pen ELSE 0 END) p
                   FROM gold.fact_transaccion),
             a AS (SELECT SUM(CASE WHEN flag_falso_positivo THEN costo_investigacion_pen ELSE 0 END) c
                   FROM gold.fact_alerta_aml)
        SELECT ROUND((b.p*0.60 + a.c*0.35)*(12.0/18.0),0) FROM b CROSS JOIN a""").fetchone()
    print(f"\n  >> AHORRO ANUALIZADO ESTIMADO (escenario conservador): S/ {r[0]:,.0f}")
    print(f"     Supuestos: se intercepta 60% de la perdida marcada como ALTO/CRITICO")
    print(f"                y se reduce 35% el costo de falsos positivos AML")
    con.close()
    print(f"\n  Datasets exportados a: {OUT}")


if __name__ == "__main__":
    main()
