"""
================================================================================
 RISKSTREAM | ORQUESTACION : DAG DE APACHE AIRFLOW
================================================================================
Politica de orquestacion del lakehouse.

Decisiones de diseno relevantes para la defensa del trabajo:

 1. QUALITY GATE COMO TAREA BLOQUEANTE. La promocion a Gold no ocurre si una
    regla BLOQUEANTE falla. Un DWH que carga datos malos rapido es peor que uno
    que carga datos buenos tarde: el costo de una decision tomada sobre datos
    corruptos supera al de un tablero desactualizado un dia.

 2. IDEMPOTENCIA. Cada tarea puede reejecutarse sobre el mismo periodo sin
    duplicar filas (DELETE + INSERT por particion / MERGE por clave natural).
    Es el requisito que permite backfills y reprocesos sin intervencion manual.

 3. SEPARACION BATCH / STREAMING. El DAG gobierna el batch nocturno. El job de
    streaming corre como servicio permanente supervisado aparte; Airflow solo
    verifica su latido (heartbeat) y alerta si el lag de Kafka crece.

 4. SLA POR CAPA. Silver 02:30, Gold 04:00, feature store 05:00. El tablero de
    riesgo debe estar disponible antes del inicio de la operacion (07:00).

Despliegue:  copiar a $AIRFLOW_HOME/dags/
================================================================================
"""
from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.operators.python import PythonOperator, BranchPythonOperator
from airflow.operators.empty import EmptyOperator
from airflow.utils.trigger_rule import TriggerRule

PROYECTO = "/opt/riskstream"

DEFAULT_ARGS = {
    "owner": "data-engineering",
    "depends_on_past": False,
    "email": ["dgo@fintech.pe", "riesgos@fintech.pe"],
    "email_on_failure": True,
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
    "retry_exponential_backoff": True,
    "execution_timeout": timedelta(hours=2),
}


def evaluar_quality_gate(**context):
    """Consulta gov.resultados_calidad del lote y decide la ruta del DAG.
    Devuelve el task_id siguiente: bifurcacion explicita en lugar de un
    fallo silencioso, para que el incidente quede visible en la UI."""
    import duckdb
    con = duckdb.connect(f"{PROYECTO}/02_datalake/riskstream_dwh.duckdb", read_only=True)
    fails = con.execute("""
        SELECT COUNT(*) FROM gov.resultados_calidad r
        JOIN gov.reglas_calidad g ON r.id_regla = g.id_regla
        WHERE r.resultado = 'FAIL' AND g.severidad = 'BLOQUEANTE'
          AND r.batch_id = (SELECT MAX(batch_id) FROM gov.resultados_calidad)
    """).fetchone()[0]
    con.close()
    context["ti"].xcom_push(key="fails_bloqueantes", value=fails)
    return "detener_y_notificar" if fails > 0 else "grupo_gold"


def notificar_incidente(**context):
    n = context["ti"].xcom_pull(key="fails_bloqueantes", task_ids="quality_gate")
    raise RuntimeError(
        f"QUALITY GATE: {n} regla(s) BLOQUEANTE(S) en FAIL. "
        f"Promocion a Gold detenida. Revisar gov.resultados_calidad y gov.cuarentena.")


def verificar_frescura_gold(**context):
    """Control de oportunidad: la capa Gold no puede tener mas de 26 h de antiguedad."""
    import duckdb
    con = duckdb.connect(f"{PROYECTO}/02_datalake/riskstream_dwh.duckdb", read_only=True)
    horas = con.execute("""
        SELECT DATE_DIFF('hour', MAX(_audit_load_ts), now()) FROM gold.fact_transaccion
    """).fetchone()[0]
    con.close()
    if horas is not None and horas > 26:
        raise ValueError(f"Capa Gold desactualizada: {horas} h de antiguedad (SLA 26 h)")
    return horas


with DAG(
    dag_id="riskstream_lakehouse_batch",
    description="Pipeline batch del lakehouse antifraude: Bronze -> Silver -> Gold -> Feature Store",
    default_args=DEFAULT_ARGS,
    start_date=datetime(2026, 1, 1),
    schedule="0 1 * * *",               # 01:00 diario
    catchup=False,                       # backfill manual y controlado
    max_active_runs=1,                   # evita solapamiento de lotes
    tags=["lakehouse", "fraude", "aml", "peid-uni"],
) as dag:

    inicio = EmptyOperator(task_id="inicio")

    # ---------------------------------------------------------------- INGESTA
    ingesta_crm = BashOperator(
        task_id="ingesta_crm",
        bash_command=f"cd {PROYECTO}/04_etl && python3 etl_01_bronze_to_silver.py --fuente crm")
    ingesta_core = BashOperator(
        task_id="ingesta_core",
        bash_command=f"cd {PROYECTO}/04_etl && python3 etl_01_bronze_to_silver.py --fuente core")
    ingesta_switch = BashOperator(
        task_id="ingesta_switch",
        bash_command=f"cd {PROYECTO}/04_etl && python3 etl_01_bronze_to_silver.py --fuente switch")
    ingesta_eventos = BashOperator(
        task_id="ingesta_eventos",
        bash_command=f"cd {PROYECTO}/04_etl && python3 etl_01_bronze_to_silver.py --fuente app")

    # ------------------------------------------------------------ QUALITY GATE
    motor_calidad = BashOperator(
        task_id="motor_calidad",
        bash_command=f"cd {PROYECTO}/04_etl && python3 etl_01_bronze_to_silver.py --solo-calidad",
        trigger_rule=TriggerRule.ALL_SUCCESS)

    quality_gate = BranchPythonOperator(task_id="quality_gate", python_callable=evaluar_quality_gate)

    detener = PythonOperator(task_id="detener_y_notificar", python_callable=notificar_incidente)

    # ------------------------------------------------------------------- GOLD
    grupo_gold = EmptyOperator(task_id="grupo_gold")

    dimensiones = BashOperator(
        task_id="cargar_dimensiones",
        bash_command=f"cd {PROYECTO}/04_etl && python3 etl_02_silver_to_gold.py --solo-dimensiones")
    hechos = BashOperator(
        task_id="cargar_hechos",
        bash_command=f"cd {PROYECTO}/04_etl && python3 etl_02_silver_to_gold.py --solo-hechos")

    # ---------------------------------------------------------- BIG DATA (Spark)
    feature_store = BashOperator(
        task_id="spark_feature_store",
        bash_command=(f"spark-submit --master yarn --deploy-mode cluster "
                      f"--num-executors 20 --executor-memory 8g --executor-cores 4 "
                      f"--conf spark.sql.shuffle.partitions=400 "
                      f"{PROYECTO}/05_bigdata/spark_feature_store.py "
                      f"--modo incremental --lookback_dias 31"),
        execution_timeout=timedelta(hours=3))

    carga_features = BashOperator(
        task_id="carga_feature_store_dwh",
        bash_command=f"cd {PROYECTO}/04_etl && python3 etl_04_carga_feature_store.py")

    # ------------------------------------------------------------- GOBIERNO
    catalogo = BashOperator(
        task_id="actualizar_catalogo",
        bash_command=f"cd {PROYECTO}/06_gobierno && python3 catalogo_datos.py")

    frescura = PythonOperator(task_id="verificar_frescura_gold", python_callable=verificar_frescura_gold)

    kpis = BashOperator(
        task_id="publicar_kpis",
        bash_command=f"cd {PROYECTO}/07_analitica && python3 kpis_negocio.py")

    refrescar_powerbi = BashOperator(
        task_id="refrescar_dataset_powerbi",
        bash_command="curl -s -X POST $PBI_REFRESH_ENDPOINT -H \"Authorization: Bearer $PBI_TOKEN\"")

    purga_retencion = BashOperator(
        task_id="purga_por_retencion",
        bash_command=f"cd {PROYECTO}/06_gobierno && python3 purga_retencion.py --politica catalogo")

    fin = EmptyOperator(task_id="fin", trigger_rule=TriggerRule.NONE_FAILED_MIN_ONE_SUCCESS)

    # ----------------------------------------------------------------- GRAFO
    inicio >> [ingesta_crm, ingesta_core, ingesta_switch, ingesta_eventos] >> motor_calidad
    motor_calidad >> quality_gate >> [detener, grupo_gold]
    grupo_gold >> dimensiones >> hechos >> feature_store >> carga_features
    carga_features >> [catalogo, frescura] >> kpis >> refrescar_powerbi
    refrescar_powerbi >> purga_retencion >> fin
