/* ============================================================================
   TFP - II PEID UNI | Proyecto RISKSTREAM
   DDL DEL LAKEHOUSE ANALITICO  (arquitectura Medallion: Bronze -> Silver -> Gold)
   Motor de referencia: DuckDB (portable a PostgreSQL / Snowflake / Databricks SQL)
   ----------------------------------------------------------------------------
   Convenciones:
     sk_*   : surrogate key (clave subrogada, generada por el DWH)
     id_*   : natural / business key (clave del sistema origen)
     dq_*   : metadatos de calidad de datos
     _audit : metadatos de linaje y auditoria (obligatorios por politica GOB-03)
   ========================================================================== */

CREATE SCHEMA IF NOT EXISTS bronze;   -- datos crudos, inmutables, tal cual origen
CREATE SCHEMA IF NOT EXISTS silver;   -- conformados, deduplicados, tipados, PII tokenizada
CREATE SCHEMA IF NOT EXISTS gold;     -- modelo dimensional Kimball listo para consumo
CREATE SCHEMA IF NOT EXISTS gov;      -- gobierno: catalogo, reglas, linaje, bitacoras

/* ============================================================================
   1. SILVER - Entidades conformadas
   ========================================================================== */

CREATE TABLE IF NOT EXISTS silver.clientes (
    id_cliente              BIGINT       NOT NULL,
    tipo_documento          VARCHAR(12),
    documento_token         VARCHAR(64),          -- SHA-256 (PII tokenizada, politica GOB-05)
    documento_masked        VARCHAR(16),          -- ****5678 para uso operativo
    nombre_token            VARCHAR(64),
    email_valido            BOOLEAN,
    email_dominio           VARCHAR(60),
    fecha_nacimiento        DATE,
    edad                    SMALLINT,
    rango_etario            VARCHAR(15),
    genero                  VARCHAR(1),
    ubigeo                  VARCHAR(6),
    ocupacion               VARCHAR(30),
    segmento_comercial      VARCHAR(20),
    ingreso_declarado_pen   DECIMAL(14,2),
    flag_pep                BOOLEAN,
    nivel_riesgo_kyc        VARCHAR(10),
    fecha_alta              DATE,
    antiguedad_meses        INTEGER,
    canal_captacion         VARCHAR(25),
    estado_cliente          VARCHAR(12),
    fecha_extraccion        TIMESTAMP,
    dq_score                DECIMAL(5,2),         -- 0-100, score de calidad del registro
    dq_flags                VARCHAR,              -- lista de reglas incumplidas
    _audit_source           VARCHAR(40),
    _audit_load_ts          TIMESTAMP,
    _audit_batch_id         VARCHAR(40)
);

CREATE TABLE IF NOT EXISTS silver.cuentas (
    id_cuenta               BIGINT NOT NULL,
    id_cliente              BIGINT,
    tipo_producto           VARCHAR(30),
    moneda_iso              VARCHAR(3),           -- normalizado a ISO-4217
    fecha_apertura          DATE,
    limite_diario           DECIMAL(14,2),
    estado_cuenta           VARCHAR(12),
    saldo_actual            DECIMAL(16,2),
    flag_fk_huerfana        BOOLEAN,
    dq_score                DECIMAL(5,2),
    dq_flags                VARCHAR,
    _audit_source           VARCHAR(40),
    _audit_load_ts          TIMESTAMP,
    _audit_batch_id         VARCHAR(40)
);

CREATE TABLE IF NOT EXISTS silver.transacciones (
    id_transaccion          BIGINT NOT NULL,
    id_cuenta               BIGINT,
    id_cliente              BIGINT,
    timestamp_tx            TIMESTAMP,
    fecha_tx                DATE,
    hora_tx                 SMALLINT,
    tipo_transaccion        VARCHAR(35),
    canal                   VARCHAR(25),
    monto_original          DECIMAL(16,2),
    moneda_iso              VARCHAR(3),
    tipo_cambio_aplicado    DECIMAL(10,4),
    monto_pen               DECIMAL(16,2),        -- metrica aditiva conformada
    mcc                     VARCHAR(4),
    id_comercio             VARCHAR(20),
    pais_operacion          VARCHAR(3),
    latitud                 DOUBLE,
    longitud                DOUBLE,
    id_dispositivo          VARCHAR(32),
    ip_hash                 VARCHAR(32),
    estado_transaccion      VARCHAR(12),
    id_contraparte          VARCHAR(20),
    dq_score                DECIMAL(5,2),
    dq_flags                VARCHAR,
    _audit_source           VARCHAR(40),
    _audit_load_ts          TIMESTAMP,
    _audit_batch_id         VARCHAR(40)
);

CREATE TABLE IF NOT EXISTS silver.eventos_dispositivo (
    event_id                VARCHAR(20),
    id_cliente              BIGINT,
    event_ts                TIMESTAMP,
    event_type              VARCHAR(30),
    device_id               VARCHAR(32),
    os_familia              VARCHAR(10),
    os_version              VARCHAR(10),
    app_version             VARCHAR(12),
    is_rooted               BOOLEAN,
    is_emulator             BOOLEAN,
    vpn_detected            BOOLEAN,
    sim_swap_72h            BOOLEAN,
    biometric_ok            BOOLEAN,
    flag_schema_incompleto  BOOLEAN,
    _audit_load_ts          TIMESTAMP,
    _audit_batch_id         VARCHAR(40)
);

/* ============================================================================
   2. GOLD - Dimensiones
   ========================================================================== */

-- ---- DIM CLIENTE :: SLOWLY CHANGING DIMENSION TIPO 2 ------------------------
CREATE TABLE IF NOT EXISTS gold.dim_cliente (
    sk_cliente              BIGINT       NOT NULL,   -- PK subrogada
    id_cliente              BIGINT       NOT NULL,   -- natural key
    version                 SMALLINT     NOT NULL,
    documento_masked        VARCHAR(16),
    tipo_documento          VARCHAR(12),
    rango_etario            VARCHAR(15),
    genero                  VARCHAR(1),
    ocupacion               VARCHAR(30),
    segmento_comercial      VARCHAR(20),   -- ATRIBUTO SCD2 (cambia -> nueva version)
    nivel_riesgo_kyc        VARCHAR(10),   -- ATRIBUTO SCD2
    flag_pep                BOOLEAN,       -- ATRIBUTO SCD2
    estado_cliente          VARCHAR(12),   -- ATRIBUTO SCD2
    ubigeo                  VARCHAR(6),    -- ATRIBUTO SCD2
    banda_ingreso           VARCHAR(20),
    canal_captacion         VARCHAR(25),
    fecha_alta              DATE,
    antiguedad_meses        INTEGER,
    fecha_inicio_vigencia   DATE         NOT NULL,
    fecha_fin_vigencia      DATE         NOT NULL,   -- 9999-12-31 = version vigente
    es_vigente              BOOLEAN      NOT NULL,
    hash_scd2               VARCHAR(64),               -- hash de atributos historizados
    dq_score                DECIMAL(5,2),
    _audit_load_ts          TIMESTAMP,
    PRIMARY KEY (sk_cliente)
);

CREATE TABLE IF NOT EXISTS gold.dim_cuenta (          -- SCD Tipo 1 (sobrescribe)
    sk_cuenta               BIGINT NOT NULL,
    id_cuenta               BIGINT NOT NULL,
    id_cliente              BIGINT,
    tipo_producto           VARCHAR(30),
    familia_producto        VARCHAR(20),
    moneda_iso              VARCHAR(3),
    banda_limite            VARCHAR(20),
    estado_cuenta           VARCHAR(12),
    fecha_apertura          DATE,
    _audit_load_ts          TIMESTAMP,
    PRIMARY KEY (sk_cuenta)
);

CREATE TABLE IF NOT EXISTS gold.dim_tiempo (
    sk_fecha                INTEGER NOT NULL,   -- YYYYMMDD
    fecha                   DATE    NOT NULL,
    anio                    SMALLINT, trimestre SMALLINT, mes SMALLINT,
    nombre_mes              VARCHAR(12), semana_iso SMALLINT,
    dia                     SMALLINT, dia_semana SMALLINT, nombre_dia VARCHAR(12),
    es_fin_semana           BOOLEAN, es_feriado BOOLEAN, es_dia_habil BOOLEAN,
    es_quincena             BOOLEAN, es_fin_mes BOOLEAN,
    periodo_yyyymm          INTEGER,
    PRIMARY KEY (sk_fecha)
);

CREATE TABLE IF NOT EXISTS gold.dim_hora (
    sk_hora                 SMALLINT NOT NULL,
    hora                    SMALLINT,
    franja_horaria          VARCHAR(15),
    es_horario_atipico      BOOLEAN,      -- 00:00-05:00, factor de riesgo
    PRIMARY KEY (sk_hora)
);

CREATE TABLE IF NOT EXISTS gold.dim_geografia (
    sk_geografia            INTEGER NOT NULL,
    ubigeo                  VARCHAR(6),
    departamento            VARCHAR(30), provincia VARCHAR(40), distrito VARCHAR(50),
    macrorregion            VARCHAR(20),
    indice_ingreso          DECIMAL(6,3),
    latitud_centroide       DOUBLE, longitud_centroide DOUBLE,
    PRIMARY KEY (sk_geografia)
);

CREATE TABLE IF NOT EXISTS gold.dim_comercio (
    sk_comercio             INTEGER NOT NULL,
    mcc                     VARCHAR(4),
    descripcion_mcc         VARCHAR(60),
    rubro                   VARCHAR(20),
    indice_confianza        DECIMAL(4,2),
    flag_alto_riesgo        BOOLEAN,
    PRIMARY KEY (sk_comercio)
);

CREATE TABLE IF NOT EXISTS gold.dim_canal (
    sk_canal                SMALLINT NOT NULL,
    canal                   VARCHAR(25),
    tipo_canal              VARCHAR(15),      -- DIGITAL / FISICO / TERCERO
    presencial              BOOLEAN,
    riesgo_intrinseco       VARCHAR(10),
    PRIMARY KEY (sk_canal)
);

CREATE TABLE IF NOT EXISTS gold.dim_tipo_transaccion (
    sk_tipo_tx              SMALLINT NOT NULL,
    tipo_transaccion        VARCHAR(35),
    familia_tx              VARCHAR(20),
    es_salida_fondos        BOOLEAN,
    PRIMARY KEY (sk_tipo_tx)
);

CREATE TABLE IF NOT EXISTS gold.dim_dispositivo (
    sk_dispositivo          BIGINT NOT NULL,
    device_id               VARCHAR(32),
    os_familia              VARCHAR(10),
    flag_rooted             BOOLEAN,
    flag_emulador           BOOLEAN,
    n_clientes_asociados    INTEGER,          -- >3 => senal de cuenta mula
    flag_dispositivo_compartido BOOLEAN,
    PRIMARY KEY (sk_dispositivo)
);

/* ============================================================================
   3. GOLD - Hechos
   ========================================================================== */

-- Grano: UNA fila por transaccion financiera autorizada o rechazada.
CREATE TABLE IF NOT EXISTS gold.fact_transaccion (
    sk_transaccion          BIGINT NOT NULL,
    id_transaccion          BIGINT NOT NULL,      -- dimension degenerada
    sk_fecha                INTEGER,
    sk_hora                 SMALLINT,
    sk_cliente              BIGINT,               -- apunta a la VERSION SCD2 vigente al momento de la tx
    sk_cuenta               BIGINT,
    sk_canal                SMALLINT,
    sk_tipo_tx              SMALLINT,
    sk_comercio             INTEGER,
    sk_geografia            INTEGER,
    sk_dispositivo          BIGINT,
    timestamp_tx            TIMESTAMP,
    -- Metricas
    monto_pen               DECIMAL(16,2),
    monto_original          DECIMAL(16,2),
    tipo_cambio_aplicado    DECIMAL(10,4),
    cantidad_tx             SMALLINT DEFAULT 1,
    -- Flags analiticos
    flag_aprobada           BOOLEAN,
    flag_internacional      BOOLEAN,
    flag_horario_atipico    BOOLEAN,
    flag_monto_atipico      BOOLEAN,              -- > p99.5 del cliente
    -- Etiqueta supervisada (llega con lag -> se actualiza en reproceso)
    flag_fraude_confirmado  BOOLEAN,
    tipo_fraude             VARCHAR(30),
    monto_perdida_pen       DECIMAL(16,2),
    dias_deteccion          INTEGER,
    -- Score
    score_riesgo            DECIMAL(6,4),
    banda_riesgo            VARCHAR(10),
    dq_score                DECIMAL(5,2),
    _audit_batch_id         VARCHAR(40),
    _audit_load_ts          TIMESTAMP,
    PRIMARY KEY (sk_transaccion)
);

-- Grano: UNA fila por alerta AML generada por el motor de reglas.
CREATE TABLE IF NOT EXISTS gold.fact_alerta_aml (
    sk_alerta               BIGINT NOT NULL,
    id_alerta               VARCHAR(15),
    sk_fecha                INTEGER,
    sk_cliente              BIGINT,
    regla_disparada         VARCHAR(30),
    monto_involucrado_pen   DECIMAL(16,2),
    estado_investigacion    VARCHAR(25),
    dias_resolucion         INTEGER,
    flag_ros_reportado      BOOLEAN,
    flag_falso_positivo     BOOLEAN,
    costo_investigacion_pen DECIMAL(12,2),   -- dias * costo/dia analista
    _audit_load_ts          TIMESTAMP,
    PRIMARY KEY (sk_alerta)
);

-- Hecho agregado (aggregate fact table) para dashboards de alta concurrencia.
CREATE TABLE IF NOT EXISTS gold.agg_cliente_mes (
    periodo_yyyymm          INTEGER,
    sk_cliente              BIGINT,
    n_transacciones         INTEGER,
    monto_total_pen         DECIMAL(16,2),
    monto_max_pen           DECIMAL(16,2),
    n_canales_distintos     SMALLINT,
    n_dispositivos_distintos SMALLINT,
    n_paises_distintos      SMALLINT,
    n_tx_rechazadas         INTEGER,
    n_tx_fraude             INTEGER,
    monto_fraude_pen        DECIMAL(16,2),
    dias_activos            SMALLINT,
    ticket_promedio_pen     DECIMAL(16,2),
    PRIMARY KEY (periodo_yyyymm, sk_cliente)
);

/* ============================================================================
   4. GOLD - FEATURE STORE (capa de consumo para modelos de ML)
   Grano: una fila por transaccion, con features calculadas SOLO con informacion
   disponible ANTES de la transaccion (evita data leakage / fuga temporal).
   ========================================================================== */
CREATE TABLE IF NOT EXISTS gold.feature_store_tx (
    id_transaccion          BIGINT NOT NULL,
    id_cliente              BIGINT,
    timestamp_tx            TIMESTAMP,
    fecha_tx                DATE,
    -- Features de VELOCIDAD
    f_tx_ult_1h             INTEGER,
    f_tx_ult_24h            INTEGER,
    f_tx_ult_7d             INTEGER,
    f_monto_ult_24h_pen     DECIMAL(16,2),
    f_monto_ult_7d_pen      DECIMAL(16,2),
    -- Features de DESVIACION vs comportamiento historico
    f_monto_prom_30d        DECIMAL(16,2),
    f_monto_std_30d         DECIMAL(16,2),
    f_zscore_monto          DECIMAL(10,4),
    f_ratio_monto_vs_prom   DECIMAL(10,4),
    -- Features de CONTEXTO / geo-velocidad
    f_seg_desde_tx_previa   BIGINT,
    f_km_desde_tx_previa    DECIMAL(12,3),
    f_velocidad_kmh         DECIMAL(12,3),      -- geo-imposibilidad si > 900 km/h
    f_flag_geo_imposible    BOOLEAN,
    -- Features de DISPOSITIVO / IDENTIDAD
    f_dispositivo_nuevo     BOOLEAN,
    f_n_clientes_x_disposit INTEGER,
    f_sim_swap_72h          BOOLEAN,
    f_rooted_o_emulador     BOOLEAN,
    f_login_fallidos_24h    INTEGER,
    -- Features de RED / contraparte
    f_contraparte_nueva     BOOLEAN,
    f_n_contrapartes_30d    INTEGER,
    -- Etiqueta
    y_fraude                BOOLEAN,
    _audit_load_ts          TIMESTAMP,
    PRIMARY KEY (id_transaccion)
);

/* ============================================================================
   5. GOV - Estructuras de Gobierno de Datos
   ========================================================================== */
CREATE TABLE IF NOT EXISTS gov.catalogo_activos (
    id_activo               VARCHAR(50) NOT NULL,
    capa                    VARCHAR(10),
    nombre_tabla            VARCHAR(60),
    nombre_campo            VARCHAR(60),
    tipo_dato               VARCHAR(30),
    descripcion_negocio     VARCHAR,
    clasificacion           VARCHAR(20),   -- PUBLICO / INTERNO / CONFIDENCIAL / RESTRINGIDO
    contiene_pii            BOOLEAN,
    base_legal_ley29733     VARCHAR(60),
    tecnica_proteccion      VARCHAR(30),   -- NINGUNA / MASKING / TOKENIZACION / CIFRADO
    data_owner              VARCHAR(50),
    data_steward            VARCHAR(50),
    sistema_origen          VARCHAR(40),
    criticidad              VARCHAR(10),
    retencion_meses         INTEGER,
    PRIMARY KEY (id_activo)
);

CREATE TABLE IF NOT EXISTS gov.reglas_calidad (
    id_regla                VARCHAR(20) NOT NULL,
    dimension_dama          VARCHAR(20),   -- EXACTITUD/COMPLETITUD/CONSISTENCIA/UNICIDAD/VALIDEZ/OPORTUNIDAD
    tabla_objetivo          VARCHAR(60),
    campo_objetivo          VARCHAR(60),
    descripcion             VARCHAR,
    expresion_sql           VARCHAR,
    severidad               VARCHAR(10),   -- BLOQUEANTE / ALTA / MEDIA / BAJA
    umbral_aceptacion_pct   DECIMAL(5,2),
    accion_si_falla         VARCHAR(30),   -- RECHAZAR / CUARENTENA / ALERTAR / CORREGIR
    responsable             VARCHAR(50),
    PRIMARY KEY (id_regla)
);

CREATE TABLE IF NOT EXISTS gov.resultados_calidad (
    id_ejecucion            VARCHAR(50),
    id_regla                VARCHAR(20),
    batch_id                VARCHAR(40),
    fecha_ejecucion         TIMESTAMP,
    filas_evaluadas         BIGINT,
    filas_conformes         BIGINT,
    filas_no_conformes      BIGINT,
    pct_conformidad         DECIMAL(6,3),
    umbral_pct              DECIMAL(5,2),
    resultado               VARCHAR(10),   -- PASS / WARN / FAIL
    accion_ejecutada        VARCHAR(30)
);

CREATE TABLE IF NOT EXISTS gov.linaje (
    id_linaje               VARCHAR(60),
    activo_origen           VARCHAR(80),
    activo_destino          VARCHAR(80),
    tipo_transformacion     VARCHAR(40),
    proceso                 VARCHAR(60),
    capa_origen             VARCHAR(10),
    capa_destino            VARCHAR(10),
    descripcion             VARCHAR
);

CREATE TABLE IF NOT EXISTS gov.bitacora_ejecucion (
    batch_id                VARCHAR(40),
    proceso                 VARCHAR(60),
    capa                    VARCHAR(10),
    ts_inicio               TIMESTAMP,
    ts_fin                  TIMESTAMP,
    duracion_seg            DECIMAL(10,3),
    filas_leidas            BIGINT,
    filas_escritas          BIGINT,
    filas_cuarentena        BIGINT,
    estado                  VARCHAR(15),
    mensaje                 VARCHAR
);

CREATE TABLE IF NOT EXISTS gov.cuarentena (
    batch_id                VARCHAR(40),
    tabla_origen            VARCHAR(60),
    id_registro             VARCHAR(60),
    reglas_incumplidas      VARCHAR,
    payload                 VARCHAR,
    fecha_cuarentena        TIMESTAMP,
    estado_remediacion      VARCHAR(20) DEFAULT 'PENDIENTE'
);
