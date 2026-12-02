/* ============================================================================
   RISKSTREAM | CAPA ANALITICA - CONSULTAS DE NEGOCIO
   ----------------------------------------------------------------------------
   Estas consultas son el contrato entre el DWH y Power BI. Cada una responde
   una pregunta de negocio concreta y sostiene un visual del tablero.
   Motor: DuckDB (sintaxis portable a PostgreSQL / Snowflake)
   ========================================================================== */

-- ============================================================================
-- Q01 | PERDIDA POR FRAUDE Y TASA DE INCIDENCIA POR MES
-- Pregunta: como evoluciona la exposicion al fraude y donde esta el punto de quiebre
-- ============================================================================
SELECT t.periodo_yyyymm,
       COUNT(*)                                                     AS n_transacciones,
       ROUND(SUM(f.monto_pen), 2)                                   AS monto_transado_pen,
       SUM(CASE WHEN f.flag_fraude_confirmado THEN 1 ELSE 0 END)    AS n_fraudes,
       ROUND(100.0 * SUM(CASE WHEN f.flag_fraude_confirmado THEN 1 ELSE 0 END) / COUNT(*), 4) AS tasa_fraude_pct,
       ROUND(SUM(f.monto_perdida_pen), 2)                           AS perdida_pen,
       ROUND(10000.0 * SUM(f.monto_perdida_pen) / NULLIF(SUM(f.monto_pen), 0), 2) AS bps_perdida,
       ROUND(AVG(f.dias_deteccion), 1)                              AS dias_deteccion_prom
FROM gold.fact_transaccion f
JOIN gold.dim_tiempo t ON f.sk_fecha = t.sk_fecha
GROUP BY 1 ORDER BY 1;

-- ============================================================================
-- Q02 | MATRIZ DE RIESGO: CANAL x FRANJA HORARIA
-- Pregunta: donde concentrar el refuerzo de controles con el menor costo de friccion
-- ============================================================================
SELECT c.canal, c.tipo_canal, h.franja_horaria,
       COUNT(*)                                                     AS n_tx,
       ROUND(100.0 * SUM(CASE WHEN f.flag_fraude_confirmado THEN 1 ELSE 0 END) / COUNT(*), 4) AS tasa_fraude_pct,
       ROUND(SUM(f.monto_perdida_pen), 2)                           AS perdida_pen,
       -- lift respecto de la tasa global: >1 indica concentracion de riesgo
       ROUND((SUM(CASE WHEN f.flag_fraude_confirmado THEN 1.0 ELSE 0 END) / COUNT(*)) /
             (SELECT SUM(CASE WHEN flag_fraude_confirmado THEN 1.0 ELSE 0 END) / COUNT(*)
              FROM gold.fact_transaccion), 2)                       AS lift
FROM gold.fact_transaccion f
JOIN gold.dim_canal c ON f.sk_canal = c.sk_canal
JOIN gold.dim_hora  h ON f.sk_hora  = h.sk_hora
GROUP BY 1,2,3
HAVING COUNT(*) > 500
ORDER BY lift DESC LIMIT 20;

-- ============================================================================
-- Q03 | EFICIENCIA DEL MOTOR AML: FALSOS POSITIVOS Y COSTO POR REGLA
-- Pregunta: que reglas legadas apagar o recalibrar para liberar horas de analista
-- ============================================================================
SELECT a.regla_disparada,
       COUNT(*)                                                     AS n_alertas,
       SUM(CASE WHEN a.flag_ros_reportado THEN 1 ELSE 0 END)        AS n_ros,
       ROUND(100.0 * SUM(CASE WHEN a.flag_falso_positivo THEN 1 ELSE 0 END) / COUNT(*), 2) AS tasa_fp_pct,
       ROUND(SUM(a.costo_investigacion_pen), 2)                     AS costo_total_pen,
       ROUND(SUM(a.costo_investigacion_pen) /
             NULLIF(SUM(CASE WHEN a.flag_ros_reportado THEN 1 ELSE 0 END), 0), 2) AS costo_por_ros_pen,
       ROUND(AVG(a.dias_resolucion), 1)                             AS dias_resolucion_prom
FROM gold.fact_alerta_aml a
GROUP BY 1 ORDER BY costo_por_ros_pen DESC NULLS LAST;

-- ============================================================================
-- Q04 | PODER DISCRIMINANTE DEL SCORE (curva de captura acumulada)
-- Pregunta: cuanto fraude captura el motor revisando solo el top-N% de riesgo
-- ============================================================================
WITH ranked AS (
  SELECT f.id_transaccion, f.score_riesgo, f.flag_fraude_confirmado, f.monto_perdida_pen,
         NTILE(100) OVER (ORDER BY f.score_riesgo DESC) AS percentil
  FROM gold.fact_transaccion f WHERE f.score_riesgo IS NOT NULL),
acum AS (
  SELECT percentil,
         SUM(COUNT(*))                      OVER (ORDER BY percentil) AS tx_acum,
         SUM(SUM(CASE WHEN flag_fraude_confirmado THEN 1 ELSE 0 END))
                                            OVER (ORDER BY percentil) AS fraude_acum,
         SUM(SUM(monto_perdida_pen))        OVER (ORDER BY percentil) AS perdida_evitable_pen
  FROM ranked GROUP BY percentil)
SELECT percentil                                                     AS pct_revisado,
       tx_acum,
       fraude_acum,
       ROUND(100.0 * fraude_acum / (SELECT SUM(CASE WHEN flag_fraude_confirmado THEN 1 ELSE 0 END)
                                    FROM gold.fact_transaccion WHERE score_riesgo IS NOT NULL), 2) AS pct_fraude_capturado,
       ROUND(perdida_evitable_pen, 2)                                AS perdida_evitable_pen
FROM acum WHERE percentil IN (1,2,5,10,20,30,50,100) ORDER BY percentil;

-- ============================================================================
-- Q05 | EFECTO DEL SCD TIPO 2: MIGRACION DE RIESGO KYC
-- Pregunta: los clientes que subieron de riesgo, transaccionaron distinto antes y despues
-- Esta consulta solo es posible porque la dimension es SCD2; con SCD1 el pasado se pierde.
-- ============================================================================
SELECT d.nivel_riesgo_kyc,
       d.version,
       COUNT(DISTINCT d.id_cliente)                                 AS n_clientes,
       COUNT(f.sk_transaccion)                                      AS n_tx,
       ROUND(AVG(f.monto_pen), 2)                                   AS ticket_prom_pen,
       ROUND(100.0 * SUM(CASE WHEN f.flag_fraude_confirmado THEN 1 ELSE 0 END) /
             NULLIF(COUNT(f.sk_transaccion), 0), 4)                 AS tasa_fraude_pct
FROM gold.dim_cliente d
LEFT JOIN gold.fact_transaccion f ON f.sk_cliente = d.sk_cliente
WHERE d.sk_cliente <> -1
GROUP BY 1,2 ORDER BY 1,2;

-- ============================================================================
-- Q06 | RED DE MULAS: DISPOSITIVOS COMPARTIDOS
-- Pregunta: existen anillos de cuentas operadas desde un mismo equipo
-- ============================================================================
SELECT dd.device_id,
       dd.n_clientes_asociados,
       COUNT(f.sk_transaccion)                                      AS n_tx,
       ROUND(SUM(f.monto_pen), 2)                                   AS monto_total_pen,
       SUM(CASE WHEN f.flag_fraude_confirmado THEN 1 ELSE 0 END)    AS n_fraudes,
       ROUND(100.0 * SUM(CASE WHEN f.flag_fraude_confirmado THEN 1 ELSE 0 END) /
             COUNT(f.sk_transaccion), 3)                            AS tasa_fraude_pct
FROM gold.dim_dispositivo dd
JOIN gold.fact_transaccion f ON f.sk_dispositivo = dd.sk_dispositivo
WHERE dd.flag_dispositivo_compartido
GROUP BY 1,2 ORDER BY n_fraudes DESC LIMIT 15;

-- ============================================================================
-- Q07 | CONCENTRACION GEOGRAFICA DEL RIESGO
-- Pregunta: donde desplegar campanas de educacion financiera antifraude
-- ============================================================================
SELECT g.departamento, g.macrorregion,
       COUNT(*)                                                     AS n_tx,
       COUNT(DISTINCT f.sk_cliente)                                 AS n_clientes,
       ROUND(SUM(f.monto_pen), 2)                                   AS monto_pen,
       ROUND(100.0 * SUM(CASE WHEN f.flag_fraude_confirmado THEN 1 ELSE 0 END) / COUNT(*), 4) AS tasa_fraude_pct,
       ROUND(SUM(f.monto_perdida_pen) / COUNT(DISTINCT f.sk_cliente), 2) AS perdida_por_cliente_pen
FROM gold.fact_transaccion f
JOIN gold.dim_geografia g ON f.sk_geografia = g.sk_geografia
WHERE g.sk_geografia <> -1
GROUP BY 1,2 ORDER BY tasa_fraude_pct DESC;

-- ============================================================================
-- Q08 | SALUD DE LA CALIDAD DE DATOS POR LOTE (tablero del Data Governance Office)
-- ============================================================================
SELECT r.batch_id,
       rc.dimension_dama,
       COUNT(*)                                                     AS n_reglas,
       SUM(CASE WHEN r.resultado = 'PASS' THEN 1 ELSE 0 END)        AS n_pass,
       SUM(CASE WHEN r.resultado = 'FAIL' THEN 1 ELSE 0 END)        AS n_fail,
       ROUND(AVG(r.pct_conformidad), 3)                             AS conformidad_prom_pct
FROM gov.resultados_calidad r
JOIN gov.reglas_calidad rc ON r.id_regla = rc.id_regla
GROUP BY 1,2 ORDER BY 1, conformidad_prom_pct;

-- ============================================================================
-- Q09 | CASO DE NEGOCIO: AHORRO ANUALIZADO DE LA PLATAFORMA
-- Combina reduccion de perdida por fraude + liberacion de horas de analista AML
-- ============================================================================
WITH base AS (
  SELECT SUM(monto_perdida_pen)                                     AS perdida_total,
         COUNT(*)                                                   AS n_tx,
         SUM(CASE WHEN banda_riesgo IN ('ALTO','CRITICO') THEN monto_perdida_pen ELSE 0 END) AS perdida_capturable,
         SUM(CASE WHEN banda_riesgo IN ('ALTO','CRITICO') THEN 1 ELSE 0 END) AS tx_a_revisar
  FROM gold.fact_transaccion WHERE banda_riesgo IS NOT NULL),
aml AS (
  SELECT SUM(costo_investigacion_pen)                               AS costo_aml,
         SUM(CASE WHEN flag_falso_positivo THEN costo_investigacion_pen ELSE 0 END) AS costo_fp
  FROM gold.fact_alerta_aml)
SELECT ROUND(b.perdida_total, 2)                                    AS perdida_18m_pen,
       ROUND(b.perdida_capturable, 2)                               AS perdida_interceptable_pen,
       ROUND(100.0 * b.perdida_capturable / b.perdida_total, 2)     AS pct_interceptable,
       ROUND(100.0 * b.tx_a_revisar / b.n_tx, 3)                    AS pct_tx_con_friccion,
       ROUND(a.costo_fp, 2)                                         AS costo_falsos_positivos_pen,
       -- escenario conservador: se intercepta el 60% de lo interceptable
       -- y se reduce en 35% el costo de falsos positivos AML
       ROUND((b.perdida_capturable * 0.60 + a.costo_fp * 0.35) * (12.0/18.0), 2) AS ahorro_anualizado_pen
FROM base b CROSS JOIN aml a;
