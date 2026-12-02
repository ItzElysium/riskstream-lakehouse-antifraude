const fs = require('fs');
const d = require('docx');
const {
  Document, Packer, Paragraph, TextRun, HeadingLevel, AlignmentType,
  Table, TableRow, TableCell, WidthType, ShadingType, BorderStyle,
  TableOfContents, PageBreak, Footer, PageNumber, LevelFormat, convertInchesToTwip
} = d;

const ANCHO = 9000;
const AZUL = "1F3864";
const GRIS = "F2F2F2";

// ---------------------------------------------------------------- helpers
const P = (texto, opts = {}) => new Paragraph({
  alignment: opts.align || AlignmentType.JUSTIFIED,
  spacing: { after: opts.after ?? 140, line: 300 },
  indent: opts.indent,
  children: [new TextRun({ text: texto, size: opts.size || 22, font: "Calibri",
                           bold: opts.bold, italics: opts.italics, color: opts.color })]
});

const H1 = (t) => new Paragraph({
  heading: HeadingLevel.HEADING_1, spacing: { before: 320, after: 180 },
  children: [new TextRun({ text: t, size: 30, bold: true, color: AZUL, font: "Calibri" })]
});
const H2 = (t) => new Paragraph({
  heading: HeadingLevel.HEADING_2, spacing: { before: 240, after: 140 },
  children: [new TextRun({ text: t, size: 25, bold: true, color: AZUL, font: "Calibri" })]
});
const H3 = (t) => new Paragraph({
  heading: HeadingLevel.HEADING_3, spacing: { before: 200, after: 120 },
  children: [new TextRun({ text: t, size: 23, bold: true, color: "2E5496", font: "Calibri" })]
});

const LI = (t) => new Paragraph({
  bullet: { level: 0 }, alignment: AlignmentType.JUSTIFIED,
  spacing: { after: 90, line: 290 },
  children: [new TextRun({ text: t, size: 22, font: "Calibri" })]
});

const CODE = (lineas) => lineas.map((l) => new Paragraph({
  spacing: { after: 0, line: 250 },
  shading: { type: ShadingType.CLEAR, fill: "F7F7F7" },
  children: [new TextRun({ text: l, size: 17, font: "Consolas" })]
}));

const CAP = (t) => new Paragraph({
  alignment: AlignmentType.CENTER, spacing: { before: 60, after: 220 },
  children: [new TextRun({ text: t, size: 18, italics: true, color: "595959", font: "Calibri" })]
});

function tabla(encabezados, filas, anchos) {
  const w = anchos || encabezados.map(() => Math.floor(ANCHO / encabezados.length));
  const celda = (txt, i, esHead) => new TableCell({
    width: { size: w[i], type: WidthType.DXA },
    shading: { type: ShadingType.CLEAR, fill: esHead ? AZUL : "FFFFFF" },
    margins: { top: 60, bottom: 60, left: 90, right: 90 },
    children: [new Paragraph({
      spacing: { after: 0, line: 260 },
      children: [new TextRun({ text: String(txt), size: 17, font: "Calibri",
                               bold: esHead, color: esHead ? "FFFFFF" : "000000" })]
    })]
  });
  return new Table({
    width: { size: ANCHO, type: WidthType.DXA },
    columnWidths: w,
    rows: [
      new TableRow({ tableHeader: true, children: encabezados.map((h, i) => celda(h, i, true)) }),
      ...filas.map((f, r) => new TableRow({
        children: f.map((c, i) => {
          const cell = celda(c, i, false);
          if (r % 2 === 1) cell.root[1].root[0].root[1] = undefined;
          return cell;
        })
      }))
    ]
  });
}

// ================================================================ PORTADA
const portada = [
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 900, after: 60 },
    children: [new TextRun({ text: "UNIVERSIDAD NACIONAL DE INGENIERÍA", size: 30, bold: true, color: AZUL, font: "Calibri" })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 40 },
    children: [new TextRun({ text: "Facultad de Ingeniería Económica, Estadística y Ciencias Sociales", size: 22, font: "Calibri" })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 600 },
    children: [new TextRun({ text: "Centro de Formación Continua", size: 22, font: "Calibri" })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 500 },
    children: [new TextRun({ text: "II PROGRAMA DE ESPECIALIZACIÓN EN INGENIERÍA DE DATOS", size: 26, bold: true, font: "Calibri" })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 160 },
    children: [new TextRun({ text: "TRABAJO DE FIN DE PROGRAMA 2026-01", size: 24, bold: true, font: "Calibri" })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 400, after: 120 },
    children: [new TextRun({ text: "RISKSTREAM", size: 44, bold: true, color: AZUL, font: "Calibri" })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 700 },
    children: [new TextRun({ text: "Lakehouse analítico para la detección de fraude transaccional y el monitoreo de lavado de activos en una fintech de pagos peruana", size: 24, italics: true, font: "Calibri" })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 80 },
    children: [new TextRun({ text: "INTEGRANTES", size: 22, bold: true, font: "Calibri" })] }),
  ...["Apellido1, Nombres", "Apellido2, Nombres", "Apellido3, Nombres"].map(n =>
    new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 40 },
      children: [new TextRun({ text: n, size: 22, font: "Calibri" })] })),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 600 },
    children: [new TextRun({ text: "Lima, Perú — septiembre de 2026", size: 22, font: "Calibri" })] }),
  new Paragraph({ children: [new PageBreak()] }),
];

// ================================================================ ÍNDICE
const indice = [
  H1("Índice"),
  P("Nota: para poblar el índice, hacer clic derecho sobre él en Microsoft Word y seleccionar «Actualizar campos» → «Actualizar toda la tabla».", { italics: true, size: 19, color: "808080" }),
  new TableOfContents("Contenido", { hyperlink: true, headingStyleRange: "1-3" }),
  new Paragraph({ children: [new PageBreak()] }),
];

// ================================================================ CUERPO
const cuerpo = [];

// ---------- 1. CASO DE USO
cuerpo.push(H1("1. Descripción del caso de uso"));

cuerpo.push(H2("1.1 Contexto y fundamentación del problema"));
cuerpo.push(P("El sistema financiero peruano atraviesa una expansión acelerada de los pagos digitales. La interoperabilidad de billeteras dispuesta por el Banco Central de Reserva del Perú, la masificación de los pagos con código QR y la entrada de fintechs de pagos han multiplicado el volumen transaccional y, con él, la superficie de ataque. El fraude ya no ocurre en la ventanilla: ocurre en la aplicación móvil, de madrugada, desde un dispositivo comprometido y a través de una cuenta receptora que se abrió tres días antes."));
cuerpo.push(P("El caso de uso se sitúa en una fintech de pagos peruana con aproximadamente 60 mil clientes activos y un volumen de dos millones de transacciones en un horizonte de dieciocho meses. La entidad enfrenta simultáneamente dos problemas que la literatura suele tratar por separado pero que comparten la misma materia prima —el dato transaccional— y por tanto la misma solución de ingeniería:"));
cuerpo.push(LI("Fraude transaccional. La pérdida se materializa en segundos, pero el sistema legado la detecta en promedio treinta y ocho días después, cuando el cliente presenta el reclamo o llega el contracargo. Para entonces el dinero ya salió de la red."));
cuerpo.push(LI("Prevención del lavado de activos (LA/FT). El motor de reglas heredado genera un volumen alto de alertas cuya gran mayoría se descarta tras la investigación. Cada falso positivo consume horas de un analista de cumplimiento que no se dedican a los casos que sí importan."));
cuerpo.push(P("Ambos problemas comparten una causa raíz de ingeniería de datos: la información vive fragmentada en seis sistemas que no conversan entre sí, con formatos, granularidades y niveles de calidad distintos. El motor antifraude solo ve la transacción; no ve que ese mismo dispositivo opera catorce cuentas distintas, ni que el cliente cambió de nivel de riesgo hace dos meses, ni que hubo tres intentos fallidos de autenticación esa madrugada. La señal existe, pero está repartida y nadie la integra."));

cuerpo.push(H2("1.2 Cuantificación de la línea base"));
cuerpo.push(P("La ejecución del pipeline sobre el conjunto de datos construido permite dimensionar el problema con cifras concretas, que constituyen la línea base contra la cual se mide cualquier mejora:"));
cuerpo.push(tabla(
  ["Indicador de la línea base", "Valor observado (18 meses)"],
  [
    ["Transacciones procesadas", "1 992 937"],
    ["Monto transado", "S/ 328.3 millones"],
    ["Casos de fraude confirmado", "12 393"],
    ["Pérdida por fraude", "S/ 1 757 233 (53.53 puntos básicos del monto transado)"],
    ["Latencia media de detección", "38 días (vía contracargo o reclamo)"],
    ["Alertas AML generadas", "25 000"],
    ["Tasa de falsos positivos AML", "77.8 %"],
    ["Costo de investigación AML", "S/ 1 859 151, de los cuales S/ 330 820 se destinan a alertas descartadas"],
  ], [4200, 4800]));
cuerpo.push(CAP("Tabla 1. Línea base del problema, calculada sobre la capa Gold del lakehouse."));

cuerpo.push(H2("1.3 Objetivo de negocio"));
cuerpo.push(P("Reducir la pérdida económica por fraude transaccional y el costo de investigación de alertas de lavado de activos, sin incrementar la fricción sobre el cliente legítimo. La restricción es tan importante como el objetivo: una entidad puede llevar el fraude a cero bloqueando todo, y quebrar en el intento. El indicador que gobierna el proyecto no es la tasa de detección aislada, sino la relación entre el fraude interceptado y el porcentaje de transacciones legítimas sometidas a fricción."));

cuerpo.push(H2("1.4 Objetivo de ingeniería de datos"));
cuerpo.push(P("Diseñar e implementar un lakehouse analítico que integre seis fuentes operacionales heterogéneas bajo una arquitectura por capas, garantice la calidad y la trazabilidad del dato conforme a la Ley N.° 29733 y a la Resolución SBS N.° 2660-2015, e industrialice una feature store transaccional capaz de alimentar tanto el análisis histórico en lote como el scoring en tiempo casi real. Los objetivos específicos son:"));
cuerpo.push(LI("Unificar seis fuentes con formatos distintos (CSV, Parquet particionado y JSON Lines anidado) en un modelo dimensional único y conformado."));
cuerpo.push(LI("Implementar un control de calidad automatizado sobre las seis dimensiones del marco DAMA-DMBOK, con capacidad de bloquear la promoción de datos no conformes."));
cuerpo.push(LI("Historizar la evolución del perfil de riesgo del cliente mediante una dimensión de cambio lento de tipo 2, de modo que el análisis histórico refleje el estado vigente en cada momento y no el estado actual."));
cuerpo.push(LI("Calcular de forma distribuida veinticuatro variables de comportamiento sobre ventanas temporales deslizantes, sin fuga de información futura."));
cuerpo.push(LI("Establecer un marco de gobierno con catálogo de activos, clasificación de información sensible, linaje extremo a extremo y política de retención."));

cuerpo.push(new Paragraph({ children: [new PageBreak()] }));

// ---------- 2. DATASET
cuerpo.push(H1("2. Descripción del conjunto de datos"));

cuerpo.push(H2("2.1 Origen y estrategia de obtención"));
cuerpo.push(P("La naturaleza del caso de uso impone una restricción metodológica que conviene explicitar. Los datos transaccionales bancarios peruanos están protegidos por el secreto bancario (Ley N.° 26702, artículo 140) y por la Ley de Protección de Datos Personales, por lo que no existe un conjunto público con la granularidad requerida. Los repositorios abiertos disponibles resuelven parcialmente el problema pero ninguno lo cubre por completo:"));
cuerpo.push(tabla(
  ["Fuente pública evaluada", "Aporte", "Limitación para este caso"],
  [
    ["PaySim (Kaggle)", "6.3 millones de transacciones móviles simuladas con etiqueta de fraude", "Carece de maestro de clientes, geolocalización y telemetría de dispositivo"],
    ["Credit Card Fraud Detection (Kaggle, ULB)", "Etiqueta de fraude real con fuerte desbalance de clases", "Variables anonimizadas por PCA: impide construir features de negocio interpretables"],
    ["IEEE-CIS Fraud Detection (Kaggle)", "Señales de identidad y dispositivo", "Contexto estadounidense, sin dimensión geográfica ni normativa peruana"],
    ["Banco Central de Reserva del Perú — series estadísticas", "Tipo de cambio y volúmenes agregados del sistema de pagos", "Datos agregados, no transaccionales"],
    ["Instituto Nacional de Estadística e Informática — ubigeo", "Codificación oficial de departamento, provincia y distrito", "Catálogo de referencia, no dato transaccional"],
  ], [2400, 3200, 3400]));
cuerpo.push(CAP("Tabla 2. Fuentes públicas evaluadas y sus limitaciones."));

cuerpo.push(P("En consecuencia se adoptó una estrategia mixta: se construyó un generador de datos sintéticos, parametrizado con las distribuciones y los catálogos oficiales de las fuentes públicas anteriores, que produce las seis fuentes operacionales con la estructura, el volumen y —de manera deliberada— los defectos de calidad que presenta un entorno productivo real. El generador (archivo generar_fuentes.py) está versionado y utiliza una semilla fija, de modo que el conjunto de datos es íntegramente reproducible por terceros, condición que la mayoría de los conjuntos descargados no cumple."));
cuerpo.push(P("Los parámetros del generador se anclan en referencias verificables: el catálogo de ubigeo y los pesos poblacionales provienen del INEI; los códigos de categoría de comercio (MCC) siguen la norma ISO 18245; el tipo de cambio replica el rango observado en las series de la SBS; los feriados nacionales corresponden al calendario oficial peruano; y la tasa base de fraude se calibró en el orden de magnitud reportado por la literatura del sector para pagos digitales en mercados emergentes."));

cuerpo.push(H2("2.2 Inventario de las fuentes generadas"));
cuerpo.push(tabla(
  ["Sistema fuente", "Formato", "Registros", "Rol en el modelo"],
  [
    ["CRM comercial (más log CDC)", "CSV", "60 720 y 10 890", "Maestro de clientes y captura de cambios para la dimensión SCD2"],
    ["Core bancario", "CSV", "81 000", "Maestro de cuentas y productos"],
    ["Switch transaccional", "Parquet particionado por año y mes", "2 008 035", "Hecho central del modelo dimensional"],
    ["Aplicación móvil", "JSON Lines con estructuras anidadas", "400 000", "Telemetría de dispositivo y señales de identidad"],
    ["Sistema AML legado", "CSV", "25 000", "Hecho de alertas de cumplimiento"],
    ["Disputas y contracargos", "CSV", "12 437", "Etiqueta supervisada de fraude confirmado"],
    ["Catálogos de referencia", "CSV", "4 catálogos", "Ubigeo INEI, MCC ISO 18245, tipo de cambio, feriados"],
  ], [2500, 1900, 1500, 3100]));
cuerpo.push(CAP("Tabla 3. Inventario de fuentes del conjunto de datos, volumen total aproximado de 307 MB."));

cuerpo.push(H2("2.3 Defectos de calidad inyectados de forma controlada"));
cuerpo.push(P("Un conjunto de datos limpio no permite demostrar competencia en ingeniería de datos: la dificultad real del oficio está en el saneamiento. Por ello el generador inyecta defectos con una tasa conocida y documentada en el manifiesto de generación, lo que convierte el control de calidad en una prueba verificable —se conoce de antemano cuántos registros defectuosos debe detectar el pipeline."));
cuerpo.push(tabla(
  ["Defecto inyectado", "Tabla afectada", "Tasa", "Dimensión DAMA vulnerada"],
  [
    ["Registros duplicados exactos", "Clientes", "1.2 %", "Unicidad"],
    ["Reintentos del switch con el mismo identificador", "Transacciones", "0.4 %", "Unicidad"],
    ["Correo electrónico con formato inválido", "Clientes", "3.5 %", "Validez"],
    ["Documento de identidad con longitud incorrecta", "Clientes", "0.6 %", "Validez"],
    ["Fecha de nacimiento fuera de rango plausible", "Clientes", "0.4 %", "Exactitud"],
    ["Ingreso declarado nulo", "Clientes", "2.0 %", "Completitud"],
    ["Ubigeo inexistente en el catálogo INEI", "Clientes", "3.0 %", "Consistencia"],
    ["Código de moneda no normalizado (SOLES, S/, pen)", "Cuentas", "5.0 %", "Consistencia"],
    ["Saldo contable negativo", "Cuentas", "0.8 %", "Exactitud"],
    ["Clave foránea huérfana (cuenta sin cliente)", "Cuentas", "0.3 %", "Integridad"],
    ["Monto nulo o no positivo", "Transacciones", "0.35 %", "Completitud"],
    ["Evento con esquema incompleto (schema drift)", "Eventos de dispositivo", "3.0 %", "Completitud"],
  ], [3100, 2100, 1100, 2700]));
cuerpo.push(CAP("Tabla 4. Defectos inyectados y dimensión de calidad que cada uno vulnera."));

cuerpo.push(H2("2.4 Patrones de fraude embebidos en la señal"));
cuerpo.push(P("Para que el conjunto de datos tenga valor analítico, la etiqueta de fraude no se asignó al azar sino como función de una combinación de factores de riesgo, replicando la fenomenología documentada del fraude en pagos digitales. La probabilidad de fraude de cada transacción se multiplica por factores asociados a la operación internacional, al horario de madrugada, al canal web, al rubro de alto riesgo, al monto atípico, al nivel de riesgo KYC del cliente y —el factor de mayor peso— a la operación desde un dispositivo compartido por múltiples titulares, que es la firma característica de una red de cuentas mula."));
cuerpo.push(P("Se incorporó además un elemento que suele omitirse en los conjuntos didácticos y que es determinante en producción: el retardo de etiqueta. Solo el 72 % del fraude real llega a convertirse en una disputa registrada, y lo hace con un rezago de entre dos y setenta y cinco días. Esto significa que el conjunto de entrenamiento de cualquier modelo estará siempre incompleto y desfasado, restricción que el diseño del pipeline debe absorber mediante reprocesos periódicos de la etiqueta."));

cuerpo.push(new Paragraph({ children: [new PageBreak()] }));

// ---------- 3. ARQUITECTURA
cuerpo.push(H1("3. Descripción de la arquitectura"));

cuerpo.push(H2("3.1 Arquitectura lógica: patrón Lakehouse con capas medallón"));
cuerpo.push(P("Se adoptó una arquitectura lakehouse organizada en capas medallón (Bronze, Silver y Gold), complementada por un esquema transversal de gobierno. La elección responde a una tensión concreta del caso: el análisis de fraude requiere simultáneamente el dato crudo y de alta granularidad —para reconstruir la secuencia exacta de eventos de una investigación— y un modelo dimensional agregado y conformado para el tablero gerencial. Un data warehouse tradicional resuelve lo segundo y descarta lo primero; un data lake sin gobierno resuelve lo primero y degenera en un pantano de datos. El lakehouse conserva ambos con una sola copia física y un solo linaje."));
cuerpo.push(...CODE([
  "     FUENTES OPERACIONALES              LAKEHOUSE                     CONSUMO",
  " ┌───────────────────────────┐   ┌───────────────────────────┐  ┌────────────────┐",
  " │ CRM Salesforce   CSV+CDC  │──┐│ BRONZE  crudo, inmutable  │  │ Power BI       │",
  " │ Core bancario    CSV      │──┤│         parquet particion.│  │ tablero riesgo │",
  " │ Switch tx        PARQUET  │──┼│    │ ETL 01 quality gate  │  ├────────────────┤",
  " │ App movil        JSONL    │──┤│    ▼                      │  │ Motor decision │",
  " │ AML legado       CSV      │──┤│ SILVER  conformado, PII   │─▶│ APROBAR / OTP /│",
  " │ Disputas         CSV      │──┘│         tokenizada        │  │ BLOQUEAR       │",
  " └───────────────────────────┘   │    │ ETL 02 Kimball+SCD2  │  ├────────────────┤",
  " ┌───────────────────────────┐   │    ▼                      │  │ Modelos ML     │",
  " │ Kafka  tx.raw.v1          │──▶│ GOLD    modelo estrella   │  │ feature store  │",
  " │ Structured Streaming      │   │         + feature store   │  ├────────────────┤",
  " │ ventanas 5 min, watermark │   │    │ ETL 03 Spark         │  │ Reportes UIF   │",
  " └───────────────────────────┘   │ GOV  catalogo, reglas,    │  │ y SBS          │",
  "                                  │      linaje, cuarentena   │  └────────────────┘",
  "                                  └───────────────────────────┘",
  "                                    orquestacion: Apache Airflow",
]));
cuerpo.push(CAP("Figura 1. Arquitectura lógica del lakehouse RiskStream."));

cuerpo.push(H2("3.2 Responsabilidad de cada capa"));
cuerpo.push(tabla(
  ["Capa", "Contenido", "Garantía que ofrece"],
  [
    ["Bronze", "Copia fiel e inmutable del dato de origen, particionada por fecha", "Reproducibilidad: cualquier resultado puede recomputarse desde el origen"],
    ["Silver", "Dato conformado, deduplicado, tipado, con PII tokenizada y score de calidad por registro", "Confiabilidad: todo registro superó las reglas bloqueantes"],
    ["Gold", "Modelo dimensional Kimball, agregados y feature store", "Usabilidad: consultable por negocio sin conocer el origen"],
    ["Gov", "Catálogo, reglas, resultados de calidad, linaje, cuarentena y bitácora", "Auditabilidad: toda decisión es reconstruible"],
  ], [1100, 4200, 3700]));
cuerpo.push(CAP("Tabla 5. Responsabilidad y garantía de cada capa del lakehouse."));

cuerpo.push(H2("3.3 Arquitectura Lambda: convivencia de lote y flujo"));
cuerpo.push(P("El caso exige dos regímenes temporales incompatibles entre sí. El análisis histórico, el reentrenamiento y el reporte regulatorio requieren procesar el conjunto completo con exactitud, lo que toma minutos. El bloqueo de una transacción fraudulenta requiere una decisión en menos de tres segundos, porque después el dinero ya salió. La arquitectura Lambda resuelve la tensión ejecutando ambas ramas sobre el mismo origen:"));
cuerpo.push(LI("Rama batch. Job de Spark nocturno que recalcula la feature store completa con exactitud y sirve de base para el reentrenamiento y la analítica."));
cuerpo.push(LI("Rama de flujo. Job de Spark Structured Streaming permanente que consume el tópico de Kafka, calcula variables sobre ventanas de cinco minutos con marca de agua de dos minutos y emite la decisión operativa."));
cuerpo.push(P("La marca de agua es el mecanismo que hace viable la operación continua: permite a Spark descartar el estado más antiguo que el umbral, de modo que el consumo de memoria del job permanece acotado aunque el flujo sea infinito. Ambas ramas comparten la misma función de scoring, lo que evita la deriva entre el entorno de entrenamiento y el de producción —una de las causas más frecuentes de degradación silenciosa de modelos en operación."));

cuerpo.push(H2("3.4 Stack tecnológico y justificación de cada elección"));
cuerpo.push(tabla(
  ["Componente", "Tecnología", "Justificación de la elección"],
  [
    ["Almacenamiento", "Apache Parquet con compresión ZSTD, particionado por año y mes", "Formato abierto y columnar; el particionado permite poda de particiones y evita lecturas completas"],
    ["Motor del DWH", "DuckDB, portable a PostgreSQL o Snowflake", "Procesa dos millones de filas con unión temporal ASOF en 19 segundos en un solo nodo; el DDL es estándar y migrable"],
    ["Procesamiento distribuido", "Apache Spark 3.5", "Las ventanas deslizantes por cliente exigen redistribución por clave; el mismo código escala de un nodo a un clúster cambiando el master"],
    ["Ingesta en flujo", "Apache Kafka y Spark Structured Streaming", "Desacopla el switch del consumidor analítico y permite reprocesar desde el offset"],
    ["Orquestación", "Apache Airflow", "Permite modelar el control de calidad como tarea bloqueante y gestionar dependencias, reintentos y SLA por capa"],
    ["Visualización", "Microsoft Power BI", "Consume las vistas de la capa Gold y los conjuntos exportados del modelo semántico"],
  ], [1700, 2600, 4700]));
cuerpo.push(CAP("Tabla 6. Stack tecnológico y criterio de selección."));

cuerpo.push(new Paragraph({ children: [new PageBreak()] }));

// ---------- 4. MODELO DE DATOS Y ETL
cuerpo.push(H1("4. Modelo de datos y procesos ETL"));

cuerpo.push(H2("4.1 Modelo dimensional: esquema estrella según la metodología Kimball"));
cuerpo.push(P("La capa Gold implementa un esquema estrella con dos tablas de hechos, nueve dimensiones conformadas, una tabla de hechos agregada y una feature store. La declaración del grano precede a cualquier otra decisión de diseño, conforme al método de cuatro pasos de Kimball: seleccionar el proceso de negocio, declarar el grano, identificar las dimensiones y determinar los hechos."));
cuerpo.push(tabla(
  ["Tabla", "Tipo", "Grano declarado", "Filas cargadas"],
  [
    ["fact_transaccion", "Hecho transaccional", "Una fila por transacción financiera", "1 992 937"],
    ["fact_alerta_aml", "Hecho transaccional", "Una fila por alerta del motor AML", "25 000"],
    ["agg_cliente_mes", "Hecho agregado", "Una fila por cliente y periodo mensual", "709 594"],
    ["feature_store_tx", "Consumo analítico", "Una fila por transacción con 24 variables", "1 992 937"],
    ["dim_cliente", "Dimensión SCD tipo 2", "Una fila por versión histórica del cliente", "66 783"],
    ["dim_cuenta", "Dimensión SCD tipo 1", "Una fila por cuenta", "81 001"],
    ["dim_tiempo", "Dimensión de calendario", "Una fila por día", "730"],
    ["dim_hora", "Dimensión de calendario", "Una fila por hora del día", "24"],
    ["dim_geografia", "Dimensión conformada", "Una fila por ubigeo", "25"],
    ["dim_comercio", "Dimensión conformada", "Una fila por código MCC", "16"],
    ["dim_canal", "Dimensión conformada", "Una fila por canal de atención", "7"],
    ["dim_tipo_transaccion", "Dimensión conformada", "Una fila por tipo de operación", "8"],
    ["dim_dispositivo", "Dimensión conformada", "Una fila por dispositivo", "56 486"],
  ], [2400, 2000, 3200, 1400]));
cuerpo.push(CAP("Tabla 7. Tablas del modelo dimensional y volumen cargado."));

cuerpo.push(H3("4.1.1 Dimensión de cambio lento de tipo 2 y unión temporal ASOF"));
cuerpo.push(P("La dimensión de cliente se historiza mediante la técnica de cambio lento de tipo 2. Cinco atributos se consideran historizables porque su evolución tiene significado analítico: el segmento comercial, el nivel de riesgo KYC, la marca de persona expuesta políticamente, el estado del cliente y el ubigeo. La detección del cambio se realiza comparando un hash MD5 de la concatenación de esos atributos entre el registro vigente y el registro del log de captura de cambios; cuando difieren, se cierra la versión anterior asignándole como fecha de fin el día previo al cambio y se abre una nueva versión con una clave subrogada distinta."));
cuerpo.push(P("La consecuencia de diseño más relevante aparece al cargar la tabla de hechos. Si cada transacción se uniera a la versión vigente actual del cliente, un cliente que hoy figura como de riesgo alto aparecería como de riesgo alto también en transacciones de hace un año, cuando su perfil era distinto. Ese sesgo retrospectivo inflaría artificialmente la capacidad predictiva de cualquier modelo entrenado sobre la tabla, y el modelo fracasaría en producción. Para evitarlo se emplea una unión temporal ASOF, que asigna a cada transacción la versión del cliente vigente en la fecha de la operación:"));
cuerpo.push(...CODE([
  "FROM silver.transacciones t",
  "ASOF LEFT JOIN gold.dim_cliente dc",
  "     ON t.id_cliente = dc.id_cliente",
  "    AND t.fecha_tx  >= dc.fecha_inicio_vigencia",
]));
cuerpo.push(P("La carga generó 7 011 versiones históricas sobre 59 771 clientes. Se incorporó además el miembro desconocido con clave subrogada igual a menos uno, al que se dirigen las 7 413 transacciones cuyos clientes fueron retenidos en cuarentena: la tabla de hechos nunca pierde una fila por un problema de la dimensión, práctica estándar de tratamiento de dimensiones de llegada tardía."));

cuerpo.push(H2("4.2 Proceso ETL 01: de Bronze a Silver"));
cuerpo.push(P("El primer proceso concentra la responsabilidad de saneamiento y actúa como compuerta de calidad. Ejecuta siete funciones sobre las seis fuentes en aproximadamente veinte segundos:"));
cuerpo.push(LI("Ingesta de formatos heterogéneos: lectura de CSV con inferencia completa de tipos, Parquet particionado con reconocimiento del particionado Hive, y JSON Lines con aplanamiento de estructuras anidadas y unión de esquemas divergentes."));
cuerpo.push(LI("Deduplicación idempotente mediante función de ventana sobre la clave natural, conservando la versión más reciente. La consecuencia práctica es que el proceso puede reejecutarse sobre el mismo periodo sin duplicar filas, condición necesaria para los reprocesos y las cargas retroactivas."));
cuerpo.push(LI("Conformación de dominios: normalización de códigos de moneda al estándar ISO 4217, homogeneización de mayúsculas y validación contra los catálogos maestros."));
cuerpo.push(LI("Conversión monetaria a una moneda única mediante unión con el tipo de cambio del día de la operación, no con el tipo de cambio actual: el hecho debe reflejar el valor económico del momento en que ocurrió."));
cuerpo.push(LI("Tokenización de información personal en la frontera de entrada a Silver, aplicando SHA-256 con sal a los identificadores y conservando únicamente los cuatro últimos dígitos enmascarados para uso operativo."));
cuerpo.push(LI("Ejecución del motor de reglas de calidad, con asignación de un score de conformidad a cada registro y de una lista de reglas incumplidas."));
cuerpo.push(LI("Derivación de los registros no conformes a la tabla de cuarentena y escritura de la bitácora de ejecución con duración, filas leídas, escritas y retenidas."));

cuerpo.push(P("Resultados verificados de la ejecución:"));
cuerpo.push(tabla(
  ["Entidad", "Filas en origen", "Filas en Silver", "Observación"],
  [
    ["Clientes", "60 720", "59 769", "720 duplicados eliminados y 229 registros en cuarentena"],
    ["Cuentas", "81 000", "81 000", "568 claves foráneas huérfanas marcadas, no eliminadas"],
    ["Transacciones", "2 008 035", "1 992 937", "15 098 descartadas por duplicidad o monto no válido"],
    ["Eventos de dispositivo", "400 000", "400 000", "11 943 con esquema incompleto, imputados con valor por defecto"],
    ["Alertas AML", "25 000", "25 000", "Sin defectos detectados"],
    ["Disputas", "12 437", "12 437", "Unicidad por transacción forzada para evitar expansión en la unión"],
  ], [2000, 1700, 1700, 3600]));
cuerpo.push(CAP("Tabla 8. Resultados de la ejecución del proceso ETL 01."));

cuerpo.push(H2("4.3 Proceso ETL 02: de Silver a Gold"));
cuerpo.push(P("El segundo proceso construye el modelo dimensional en aproximadamente diecinueve segundos. Genera las dimensiones de calendario por expansión de series, las dimensiones de contexto a partir de los catálogos y de los valores distintos observados, la dimensión de dispositivo con el conteo de titulares asociados a cada equipo —variable que identifica redes de cuentas mula—, aplica la lógica de cambio lento de tipo 2 sobre la dimensión de cliente, carga la tabla de hechos con la unión temporal ASOF y construye la tabla de hechos agregada por cliente y periodo mensual, que ofrece una compresión de 2.8 veces respecto de la tabla de hechos y sostiene los visuales de alta concurrencia del tablero."));
cuerpo.push(P("El proceso registra además diez relaciones de linaje en el esquema de gobierno, que documentan la trayectoria de cada campo desde el sistema de origen hasta el indicador final."));

cuerpo.push(H2("4.4 Proceso ETL 03: feature store distribuida con tecnología Big Data"));
cuerpo.push(P("El tercer proceso constituye el componente de Big Data del trabajo. La justificación del uso de Spark no es la moda tecnológica sino la naturaleza del cálculo: obtener, para cada una de dos millones de transacciones, el número de operaciones y el monto acumulado del mismo cliente en la última hora, en las últimas veinticuatro horas, en los últimos siete días y en los últimos treinta días, exige ordenar y redistribuir el conjunto por cliente sobre el eje temporal. El costo es del orden de n log n con redistribución por partición. A dos millones de filas el problema ya requiere procesamiento distribuido, y al volumen real de un switch nacional —del orden de doscientos millones de transacciones— no existe alternativa viable en un solo nodo."));

cuerpo.push(H3("4.4.1 Las veinticuatro variables construidas"));
cuerpo.push(tabla(
  ["Familia", "Variables", "Fundamento de riesgo"],
  [
    ["Velocidad", "Transacciones en 1 h, 24 h y 7 días; monto acumulado en 24 h y 7 días", "El fraude por credenciales comprometidas se manifiesta como ráfaga de operaciones"],
    ["Desviación", "Media y desviación estándar móvil de 30 días, puntaje z del monto, razón respecto del promedio", "Un monto atípico respecto del propio historial del cliente, no del promedio global"],
    ["Geográficas", "Distancia haversine y velocidad implícita respecto de la operación anterior, marca de geo-imposibilidad", "Dos operaciones separadas por 800 km en veinte minutos implican un desplazamiento físicamente imposible"],
    ["Identidad", "Dispositivo nuevo, titulares por dispositivo, cambio de SIM en 72 h, equipo con root o emulador, intentos fallidos de acceso", "Firma característica de suplantación y de redes de cuentas mula"],
    ["Red", "Contraparte nueva, contrapartes distintas en 30 días", "La dispersión súbita de destinatarios indica extracción de fondos"],
  ], [1500, 3400, 4100]));
cuerpo.push(CAP("Tabla 9. Familias de variables de la feature store."));

cuerpo.push(H3("4.4.2 Prevención de la fuga de información futura"));
cuerpo.push(P("Todas las ventanas se definen con el límite superior en menos uno, es decir, excluyen la fila actual. Esta decisión, que puede parecer un detalle de implementación, es determinante. Si la ventana incluyera la transacción que se está evaluando, la variable contendría información que en producción no está disponible en el instante de la decisión, y el modelo aprendería una relación que no podrá reproducir. Es la causa más frecuente de que un modelo de fraude con excelente desempeño en desarrollo se degrade severamente al pasar a producción."));

cuerpo.push(H3("4.4.3 Estrategia de carga incremental"));
cuerpo.push(P("El job procesa un periodo mensual por iteración, leyendo adicionalmente los treinta y un días previos para que las ventanas de treinta días estén completas en la frontera del mes. El consumo de memoria queda acotado al tamaño de dos meses en lugar del histórico completo, lo que permite ejecutar exactamente el mismo código en un equipo personal y en un clúster, cambiando únicamente el grado de paralelismo. La ejecución completa de dieciocho periodos tomó 137 segundos en un entorno de un solo núcleo."));

cuerpo.push(H3("4.4.4 Score de riesgo como línea base explicable"));
cuerpo.push(P("Sobre las variables se calcula un score por reglas ponderadas que cumple dos funciones: constituir la línea base contra la cual se mide cualquier modelo futuro de aprendizaje automático, y servir de mecanismo de contingencia cuando el servicio de inferencia no responde, requisito de continuidad operativa del área de cumplimiento. El resultado obtenido fue el siguiente:"));
cuerpo.push(tabla(
  ["Banda de riesgo", "Transacciones", "Fraudes", "Tasa de fraude", "Pérdida asociada"],
  [
    ["CRÍTICO", "15 167", "514", "3.389 %", "S/ 105 506"],
    ["ALTO", "44 643", "955", "2.139 %", "S/ 170 647"],
    ["MEDIO", "263 302", "2 535", "0.963 %", "S/ 591 528"],
    ["BAJO", "1 669 825", "8 389", "0.502 %", "S/ 889 551"],
  ], [2000, 1900, 1400, 1800, 1900]));
cuerpo.push(CAP("Tabla 10. Poder discriminante del score de riesgo por banda."));
cuerpo.push(P("Aplicando fricción únicamente sobre el 3.0 % de las transacciones —las bandas ALTO y CRÍTICO— se captura el 11.9 % del fraude confirmado, lo que representa un factor de mejora de 3.9 veces respecto de una revisión aleatoria del mismo volumen. La banda CRÍTICO concentra una tasa de fraude 6.7 veces superior a la de la banda BAJO."));

cuerpo.push(H2("4.5 Capa de flujo: scoring en tiempo casi real"));
cuerpo.push(P("El componente de Spark Structured Streaming consume el tópico transaccional, calcula variables de velocidad sobre ventanas deslizantes de cinco minutos con marca de agua de dos minutos y las combina con el perfil histórico del cliente mediante una unión entre flujo y tabla estática. El resultado es una decisión graduada: aprobar, desafiar con segundo factor, monitorear o bloquear. La graduación es deliberada: solo la banda crítica bloquea, de modo que la fricción se aplica de forma proporcional al riesgo y no de manera uniforme."));

cuerpo.push(new Paragraph({ children: [new PageBreak()] }));

// ---------- 5. GESTIÓN DE DATOS
cuerpo.push(H1("5. Gestión y gobierno de datos"));

cuerpo.push(H2("5.1 Por qué el gobierno es el núcleo del proyecto y no un anexo"));
cuerpo.push(P("En un caso de fraude y prevención de lavado de activos, un dato mal gobernado no produce un reporte deficiente: produce una sanción. El marco de gobierno se construyó sobre DAMA-DMBOK versión 2 y se ancló en el marco normativo peruano aplicable, que incluye la Ley N.° 29733 de Protección de Datos Personales y su reglamento, la Ley N.° 26702 en lo relativo al secreto bancario, la Resolución SBS N.° 2660-2015 sobre gestión del riesgo de lavado de activos, la Circular SBS G-140-2009 sobre seguridad de la información y la Ley N.° 31814 sobre uso responsable de inteligencia artificial."));
cuerpo.push(tabla(
  ["Falla de gobierno", "Consecuencia concreta"],
  [
    ["Información personal expuesta en la capa analítica", "Multa de la Autoridad Nacional de Protección de Datos Personales de hasta 100 UIT"],
    ["Score de fraude sin trazabilidad ni derecho de revisión", "Incumplimiento del artículo 22 de la Ley N.° 29733 sobre decisiones automatizadas"],
    ["Etiqueta de fraude inconsistente entre sistemas", "Modelo entrenado con ruido y pérdidas por falsos negativos"],
    ["Alerta AML sin linaje auditable", "Observación en visita de inspección de la SBS"],
    ["Retención indefinida de geolocalización", "Incumplimiento del principio de proporcionalidad, artículo 6"],
  ], [3800, 5200]));
cuerpo.push(CAP("Tabla 11. Consecuencias regulatorias de las fallas de gobierno."));

cuerpo.push(H2("5.2 Estructura organizacional y matriz de responsabilidades"));
cuerpo.push(P("Se define un Comité de Gobierno de Datos de frecuencia mensual, integrado por la Gerencia General, el director de riesgos, el director de tecnología, el oficial de cumplimiento y el delegado de protección de datos, que aprueba políticas, excepciones y presupuesto. Bajo él opera la Oficina de Gobierno de Datos, responsable de mantener el catálogo, las reglas de calidad, el linaje y las métricas. La ejecución se reparte entre propietarios del dato, custodios, ingenieros y consumidores."));
cuerpo.push(tabla(
  ["Proceso", "Propietario", "Custodio", "Ingeniero", "Oficina", "Cumplimiento"],
  [
    ["Definir regla de calidad", "A", "R", "C", "C", "I"],
    ["Ejecutar el pipeline ETL", "I", "I", "R", "A", "I"],
    ["Aprobar acceso a dato restringido", "A", "C", "I", "R", "C"],
    ["Clasificar un nuevo activo", "A", "R", "C", "R", "C"],
    ["Resolver registro en cuarentena", "A", "R", "C", "I", "I"],
    ["Aprobar cambio de umbral del score", "C", "C", "R", "I", "A"],
    ["Atender solicitud ARCO del titular", "A", "R", "C", "R", "I"],
    ["Reportar incidente a la autoridad", "I", "C", "C", "R", "A"],
  ], [3000, 1300, 1300, 1300, 1050, 1050]));
cuerpo.push(CAP("Tabla 12. Matriz RACI (R responsable, A aprueba, C consultado, I informado)."));

cuerpo.push(H2("5.3 Motor de calidad sobre las seis dimensiones DAMA"));
cuerpo.push(P("Se implementaron dieciséis reglas declarativas, cada una con expresión evaluable, severidad, umbral de aceptación, acción automática y responsable. El motor las ejecuta en cada carga y persiste el resultado, lo que permite construir la serie histórica de conformidad y detectar la deriva de calidad antes de que afecte una decisión."));
cuerpo.push(tabla(
  ["Dimensión", "Reglas", "Ejemplo implementado", "Acción si falla"],
  [
    ["Completitud", "DQ003, DQ020, DQ030", "El monto de la transacción no puede ser nulo", "Rechazar"],
    ["Validez", "DQ001, DQ002, DQ006, DQ021, DQ023", "El nivel KYC solo admite bajo, medio o alto", "Rechazar"],
    ["Consistencia", "DQ005, DQ010, DQ022", "Moneda normalizada al estándar ISO 4217", "Corregir"],
    ["Exactitud", "DQ011, DQ024", "Coordenadas dentro del territorio nacional ampliado", "Alertar"],
    ["Unicidad", "DQ007", "Identificador de cliente único tras deduplicación", "Rechazar"],
    ["Integridad", "DQ012", "Toda cuenta referencia un cliente existente", "Cuarentena"],
    ["Oportunidad", "DQ031", "Latencia de ingesta dentro de la ventana de retención", "Alertar"],
  ], [1600, 2500, 3400, 1500]));
cuerpo.push(CAP("Tabla 13. Reglas de calidad por dimensión DAMA-DMBOK."));
cuerpo.push(P("La ejecución arrojó una conformidad promedio de 99.15 % con una regla en estado de falla: la de integridad referencial, que alcanzó 99.3 % frente a un umbral de 99.5 % por efecto de las 568 cuentas huérfanas inyectadas. El resultado es deseable en un trabajo de demostración, porque evidencia que la compuerta detecta y reporta en lugar de aprobar de forma automática."));
cuerpo.push(P("El escalamiento por severidad define cuatro niveles: las reglas bloqueantes impiden la promoción del lote y notifican al propietario en menos de quince minutos; las de severidad alta derivan los registros a cuarentena con un acuerdo de servicio de veinticuatro horas; las de severidad media marcan el registro y lo dejan pasar con un acuerdo de cinco días hábiles; y las de severidad baja se registran para el análisis de tendencia mensual."));

cuerpo.push(H2("5.4 Clasificación de la información y protección de datos personales"));
cuerpo.push(P("El catálogo de activos clasifica veintitrés campos en cuatro niveles, con técnica de protección obligatoria por nivel. Once de ellos contienen datos personales y diecinueve tienen alguna técnica de protección aplicada."));
cuerpo.push(tabla(
  ["Nivel", "Definición", "Técnica obligatoria", "Ejemplo en el modelo"],
  [
    ["Público", "Divulgable sin restricción", "Ninguna", "Catálogo MCC, ubigeo INEI"],
    ["Interno", "Uso interno, sin dato personal", "Control de acceso por rol", "Score de calidad, clave subrogada"],
    ["Confidencial", "Dato personal simple", "Enmascaramiento", "Documento enmascarado, correo electrónico"],
    ["Restringido", "Dato sensible, financiero o de investigación", "Tokenización, cifrado y doble control", "Documento completo, ingreso, marca PEP, score de riesgo"],
  ], [1400, 2600, 2200, 2800]));
cuerpo.push(CAP("Tabla 14. Niveles de clasificación de la información."));
cuerpo.push(P("La decisión de diseño más relevante es que la información personal nunca cruza a la capa analítica. La tokenización se aplica en la frontera entre Bronze y Silver, no en la de consumo. El documento completo permanece en Bronze, con cifrado en reposo y acceso restringido a cuentas de servicio; la capa Silver conserva un token SHA-256 con sal gestionada en un servicio de claves con rotación trimestral, y los cuatro últimos dígitos enmascarados. El token permite unir información entre sistemas y detectar duplicados sin posibilidad de reidentificación, que es precisamente la distinción entre anonimizar —irreversible, pero inutiliza el dato— y seudonimizar en los términos del artículo 2.17 de la ley."));
cuerpo.push(P("De forma equivalente, el ingreso declarado exacto se sustituye por una banda de ingreso en la dimensión de cliente. El analista comercial puede segmentar sin conocer la cifra del titular: minimización efectiva y no meramente declarativa."));

cuerpo.push(H2("5.5 Ciclo de vida y política de retención"));
cuerpo.push(tabla(
  ["Categoría de dato", "Retención", "Fundamento normativo"],
  [
    ["Identificación del cliente", "120 meses tras el cierre de la relación", "Ley N.° 26702, artículo 183"],
    ["Transacciones y alertas AML", "120 meses", "Resolución SBS N.° 2660-2015, artículo 55"],
    ["Geolocalización", "24 meses", "Principio de proporcionalidad, artículo 6 de la Ley N.° 29733"],
    ["Eventos de dispositivo y direcciones IP", "18 meses", "Interés legítimo acotado"],
    ["Score de riesgo", "60 meses", "Auditabilidad de la decisión automatizada"],
  ], [3000, 2600, 3400]));
cuerpo.push(CAP("Tabla 15. Política de retención por categoría de dato."));

cuerpo.push(H2("5.6 Linaje y trazabilidad extremo a extremo"));
cuerpo.push(P("El esquema de gobierno registra diez transformaciones con origen, destino, tipo y proceso responsable. Con ello se responde en segundos la pregunta que formula toda auditoría: de dónde salió cada componente del score que bloqueó una transacción determinada y quién aprobó la regla correspondiente."));
cuerpo.push(...CODE([
  "crm_clientes.numero_documento",
  "  └─[L01 tokenizacion SHA-256 con sal]→ silver.clientes.documento_token",
  "      └─[L05 SCD tipo 2 por hash]→ gold.dim_cliente.sk_cliente",
  "          └─[L06 union temporal ASOF]→ gold.fact_transaccion.sk_cliente",
  "              └─[L09 ventanas Spark]→ gold.feature_store_tx",
  "                  └─[L10 reglas ponderadas]→ score_riesgo → decision operativa",
]));
cuerpo.push(CAP("Figura 2. Linaje de un campo desde el origen hasta la decisión."));
cuerpo.push(P("Complementan el linaje dos bitácoras persistentes. La bitácora de ejecución deja huella de cada lote con duración, filas leídas, escritas y retenidas en cuarentena. La bitácora de resultados de calidad conserva el histórico de conformidad por regla y por lote, y constituye la base del tablero de tendencia de la Oficina de Gobierno de Datos."));

cuerpo.push(H2("5.7 Ética algorítmica y decisiones automatizadas"));
cuerpo.push(P("El artículo 22 de la Ley N.° 29733 y la Ley N.° 31814 exigen que una persona pueda impugnar una decisión automatizada que la afecte. El diseño lo soporta mediante tres controles. En primer lugar, el score es explicable por construcción, al ser una suma de reglas ponderadas y no un modelo opaco: ante un reclamo se reconstruye exactamente qué factores sumaron puntos y en qué magnitud. En segundo lugar, la automatización no bloquea de forma autónoma salvo en la banda crítica; las bandas intermedias desafían con segundo factor o solo monitorean. En tercer lugar, se establece una auditoría de sesgo trimestral que mide la tasa de bloqueo por departamento, rango etario y banda de ingreso; si un grupo supera en 1.3 veces la tasa promedio, la regla responsable se revisa en el Comité. El riesgo es real y concreto: las variables geográficas pueden penalizar de forma sistemática a usuarios de regiones con menor densidad de puntos de atención."));

cuerpo.push(H2("5.8 Indicadores de gobierno"));
cuerpo.push(tabla(
  ["Indicador", "Definición", "Meta", "Valor observado"],
  [
    ["Índice de calidad global", "Promedio ponderado de conformidad de las reglas", "≥ 97 %", "99.15 %"],
    ["Cobertura del catálogo", "Campos catalogados sobre campos totales de Gold", "100 %", "23 campos críticos"],
    ["Registros en cuarentena sin resolver", "Conteo con antigüedad mayor al acuerdo de servicio", "0", "229 pendientes"],
    ["Cobertura de linaje", "Activos Gold con trazabilidad hasta el origen", "100 %", "10 relaciones registradas"],
    ["Tiempo de atención de solicitudes ARCO", "Días desde la solicitud hasta la respuesta", "≤ 20 días hábiles", "Procedimiento definido"],
  ], [2500, 3200, 1600, 1700]));
cuerpo.push(CAP("Tabla 16. Indicadores del tablero mensual de gobierno de datos."));

cuerpo.push(new Paragraph({ children: [new PageBreak()] }));

// ---------- 6. CONCLUSIONES
cuerpo.push(H1("6. Conclusiones"));
cuerpo.push(P("El trabajo permitió construir y ejecutar de extremo a extremo un lakehouse analítico funcional que integra seis fuentes operacionales heterogéneas, procesa cerca de dos millones de transacciones y produce indicadores de negocio verificables. Las conclusiones se agrupan en tres planos."));

cuerpo.push(H2("6.1 Sobre el resultado de negocio"));
cuerpo.push(LI("La integración de fuentes revela señales que ninguna fuente contiene por sí sola. El hallazgo más significativo fue la identificación de 85 dispositivos operados por más de tres titulares distintos, patrón característico de redes de cuentas mula. Esa señal no existe en el sistema transaccional ni en el maestro de clientes por separado: emerge únicamente al cruzar la telemetría del dispositivo con la dimensión de cliente."));
cuerpo.push(LI("El score de línea base, construido solo con reglas ponderadas y sin aprendizaje automático, alcanza un factor de mejora de 3.9 veces sobre la revisión aleatoria: aplicando fricción al 3.0 % de las transacciones captura el 11.9 % del fraude confirmado. Es un piso, no un techo."));
cuerpo.push(LI("El análisis del motor AML legado cuantificó que el 77.8 % de sus alertas son falsos positivos, con un costo de investigación de S/ 330 820 en dieciocho meses destinado a alertas que se descartan. La recalibración de las reglas de menor precisión representa una oportunidad de ahorro inmediata y de bajo riesgo."));
cuerpo.push(LI("El escenario conservador de valorización estima un ahorro anualizado de S/ 187 653, suponiendo la interceptación del 60 % de la pérdida marcada en bandas alta y crítica y una reducción del 35 % en el costo de falsos positivos."));

cuerpo.push(H2("6.2 Sobre las técnicas de ingeniería de datos aplicadas"));
cuerpo.push(LI("La arquitectura por capas medallón demostró ser el compromiso adecuado entre la granularidad que exige una investigación de fraude y la agregación que exige el tablero gerencial, con una sola copia física y un solo linaje."));
cuerpo.push(LI("La dimensión de cambio lento de tipo 2 combinada con la unión temporal ASOF resultó indispensable. Sin ella, el análisis histórico atribuiría a transacciones antiguas el perfil de riesgo actual del cliente, sesgo que inflaría artificialmente cualquier medición de capacidad predictiva."));
cuerpo.push(LI("La prevención de la fuga de información futura mediante ventanas que excluyen la fila actual es una decisión de una línea de código con consecuencias determinantes sobre la validez del resultado."));
cuerpo.push(LI("La estrategia de carga incremental con ventana de reproceso permitió que el mismo código se ejecute sin modificación en un entorno de un solo núcleo y en un clúster, acotando la memoria al tamaño de dos periodos en lugar del histórico completo."));
cuerpo.push(LI("La compuerta de calidad implementada como tarea bloqueante de la orquestación materializa un principio operativo: un almacén que carga datos incorrectos con rapidez es peor que uno que carga datos correctos con retraso."));

cuerpo.push(H2("6.3 Sobre el gobierno de datos"));
cuerpo.push(LI("La tokenización en la frontera de entrada a la capa conformada, y no en la de consumo, convierte la minimización de datos en una propiedad estructural de la arquitectura en lugar de una declaración de política. La información personal completa nunca alcanza la capa analítica."));
cuerpo.push(LI("La elección de un score explicable por construcción no fue una limitación técnica sino una decisión de cumplimiento: el artículo 22 de la Ley N.° 29733 exige poder reconstruir y justificar una decisión automatizada ante el titular afectado."));
cuerpo.push(LI("La declaración de las reglas de calidad como configuración externa al código, con severidad, umbral y responsable explícitos, permite que el custodio del dominio ajuste el control sin intervención de ingeniería, lo que reduce el tiempo de respuesta ante un cambio normativo."));

cuerpo.push(H2("6.4 Limitaciones reconocidas"));
cuerpo.push(P("Los datos son sintéticos y reproducen la estructura y la dificultad del problema real, pero no sustituyen datos de producción. El score es una línea base por reglas y no un modelo entrenado. El componente de Kafka se demostró en modo archivo por restricciones del entorno de ejecución, aunque el código de producción está escrito y solo requiere cambiar el origen del flujo."));

cuerpo.push(new Paragraph({ children: [new PageBreak()] }));

// ---------- 7. RECOMENDACIONES
cuerpo.push(H1("7. Recomendaciones"));

cuerpo.push(H2("7.1 Recomendaciones para el negocio"));
cuerpo.push(LI("Recalibrar las reglas del motor AML con menor precisión antes de incorporar tecnología nueva. Es la intervención de mayor retorno sobre esfuerzo: no requiere desarrollo, solo ajuste de umbrales sobre la evidencia que el modelo dimensional ya expone."));
cuerpo.push(LI("Escalar las bandas alta y crítica a un flujo de revisión diferenciado. La banda crítica concentra una tasa de fraude 6.7 veces superior a la banda baja y representa menos del uno por ciento del volumen, por lo que admite revisión manual sin saturar al equipo."));
cuerpo.push(LI("Investigar de forma prioritaria los 85 dispositivos compartidos identificados. Cada uno agrupa hasta quince titulares distintos y constituye un caso presuntivo de red de cuentas mula, con implicancias tanto de fraude como de reporte a la Unidad de Inteligencia Financiera."));
cuerpo.push(LI("Instrumentar el costo real de la fricción. El proyecto midió el beneficio de interceptar fraude, pero no el costo de rechazar operaciones legítimas. Sin ese dato, la calibración de umbrales se apoya en un solo lado de la ecuación económica."));
cuerpo.push(LI("Formalizar el Comité de Gobierno de Datos con periodicidad mensual y acta. Sin una instancia que apruebe excepciones y arbitre entre dominios, el catálogo y las reglas se desactualizan en pocos meses."));

cuerpo.push(H2("7.2 Trabajos futuros"));
cuerpo.push(LI("Entrenar un modelo de aprendizaje supervisado sobre la feature store. El score por reglas alcanza un factor de mejora de 3.9 veces; un modelo de potenciación del gradiente sobre las mismas veinticuatro variables debería superarlo de forma apreciable, manteniendo el score de reglas como mecanismo de contingencia y como referencia de comparación."));
cuerpo.push(LI("Incorporar analítica de grafos sobre la red de contrapartes. El modelo actual detecta el dispositivo compartido, pero no reconstruye la topología completa de la red de transferencias. Un modelo de grafo permitiría identificar comunidades y nodos concentradores que las reglas tabulares no alcanzan."));
cuerpo.push(LI("Desplegar el componente de flujo sobre un clúster Kafka real y medir la latencia en percentil noventa y cinco frente al objetivo de tres segundos."));
cuerpo.push(LI("Implementar monitoreo de deriva de datos y de concepto sobre la feature store. El comportamiento del fraude cambia porque el defraudador se adapta; un modelo sin vigilancia de deriva se degrada de manera silenciosa."));
cuerpo.push(LI("Extender el catálogo de activos a la totalidad de los campos de la capa Gold e integrarlo con una herramienta especializada de gestión de metadatos que capture el linaje de forma automática a partir de los planes de ejecución."));
cuerpo.push(LI("Ejecutar la primera auditoría de sesgo del score conforme al procedimiento definido, con desagregación por departamento, rango etario y banda de ingreso."));

cuerpo.push(new Paragraph({ children: [new PageBreak()] }));

// ---------- 8. REFERENCIAS
cuerpo.push(H1("8. Referencias bibliográficas"));
const refs = [
  "Chambers, B., & Zaharia, M. (2018). Spark: The definitive guide. Big data processing made simple. O'Reilly Media.",
  "Congreso de la República del Perú. (2011). Ley N.° 29733, Ley de Protección de Datos Personales. Diario Oficial El Peruano.",
  "Congreso de la República del Perú. (2023). Ley N.° 31814, Ley que promueve el uso de la inteligencia artificial en favor del desarrollo económico y social del país. Diario Oficial El Peruano.",
  "DAMA International. (2017). DAMA-DMBOK: Data management body of knowledge (2.ª ed.). Technics Publications.",
  "Inmon, W. H. (2005). Building the data warehouse (4.ª ed.). John Wiley & Sons.",
  "Instituto Nacional de Estadística e Informática. (2024). Codificación de la división política administrativa del Perú: Ubigeo. INEI. https://www.inei.gob.pe",
  "Kimball, R., & Ross, M. (2013). The data warehouse toolkit: The definitive guide to dimensional modeling (3.ª ed.). John Wiley & Sons.",
  "Kleppmann, M. (2017). Designing data-intensive applications: The big ideas behind reliable, scalable, and maintainable systems. O'Reilly Media.",
  "Lopez-Rojas, E. A., Elmir, A., & Axelsson, S. (2016). PaySim: A financial mobile money simulator for fraud detection. En Proceedings of the 28th European Modeling and Simulation Symposium (pp. 249-255).",
  "Reis, J., & Housley, M. (2022). Fundamentals of data engineering: Plan and build robust data systems. O'Reilly Media.",
  "Superintendencia de Banca, Seguros y AFP. (2015). Resolución SBS N.° 2660-2015: Reglamento de gestión de riesgos de lavado de activos y del financiamiento del terrorismo. SBS.",
  "Superintendencia de Banca, Seguros y AFP. (2009). Circular G-140-2009: Gestión de la seguridad de la información. SBS.",
];
refs.forEach(r => cuerpo.push(new Paragraph({
  alignment: AlignmentType.JUSTIFIED,
  spacing: { after: 130, line: 300 },
  indent: { left: convertInchesToTwip(0.5), hanging: convertInchesToTwip(0.5) },
  children: [new TextRun({ text: r, size: 22, font: "Calibri" })]
})));

cuerpo.push(new Paragraph({ children: [new PageBreak()] }));

// ---------- 9. ANEXOS Y LINK
cuerpo.push(H1("9. Enlace de la exposición y anexos"));
cuerpo.push(H2("9.1 Enlace del video de exposición"));
cuerpo.push(P("Enlace: [PEGAR AQUÍ EL ENLACE DEL VIDEO — duración máxima de 15 minutos, con participación de todos los integrantes]", { bold: true }));
cuerpo.push(P("Distribución sugerida de la exposición, alineada a la estructura del informe y al peso de cada sección en la evaluación:"));
cuerpo.push(tabla(
  ["Bloque", "Contenido", "Duración", "Expositor"],
  [
    ["1", "Caso de uso, línea base cuantificada y objetivos", "2 min", "Integrante 1"],
    ["2", "Conjunto de datos, origen y defectos inyectados", "2 min", "Integrante 1"],
    ["3", "Arquitectura lakehouse y patrón Lambda", "2 min", "Integrante 2"],
    ["4", "Modelo dimensional, SCD tipo 2 y unión ASOF", "3 min", "Integrante 2"],
    ["5", "Procesos ETL y feature store distribuida en Spark", "3 min", "Integrante 3"],
    ["6", "Gobierno de datos, calidad, PII y ética algorítmica", "2 min", "Integrante 3"],
    ["7", "Resultados, conclusiones y recomendaciones", "1 min", "Todos"],
  ], [900, 4400, 1600, 2100]));
cuerpo.push(CAP("Tabla 17. Distribución de la exposición."));

cuerpo.push(H2("9.2 Contenido del archivo comprimido de desarrollo"));
cuerpo.push(...CODE([
  "tfp_riskstream/",
  "├── 01_generacion/    generar_fuentes.py            generador de las 6 fuentes",
  "├── 02_datalake/      bronze / silver / gold        datos y riskstream_dwh.duckdb",
  "├── 03_modelo/        ddl_lakehouse.sql             DDL de los 4 esquemas",
  "├── 04_etl/           etl_01_bronze_to_silver.py    ingesta, calidad, tokenizacion",
  "│                     etl_02_silver_to_gold.py      dimensiones, SCD2, hechos",
  "│                     etl_04_carga_feature_store.py",
  "├── 05_bigdata/       spark_feature_store.py        24 features, carga incremental",
  "│                     spark_streaming_scoring.py    scoring en tiempo casi real",
  "├── 06_gobierno/      reglas_calidad.json           16 reglas DAMA",
  "│                     catalogo_datos.py             clasificacion y PII",
  "│                     marco_gobierno_datos.md       RACI y politicas",
  "├── 07_analitica/     consultas_negocio.sql         9 consultas de negocio",
  "│                     kpis_negocio.py               ejecutor y exportacion",
  "└── 08_orquestacion/  dag_riskstream.py             DAG de Airflow",
]));

cuerpo.push(H2("9.3 Instrucciones de reproducción"));
cuerpo.push(...CODE([
  "pip install duckdb pyarrow pandas numpy pyspark==3.5.3",
  "",
  "cd 01_generacion   && python3 generar_fuentes.py --tx 2000000     # ~2 min",
  "cd ../04_etl       && python3 etl_01_bronze_to_silver.py          # ~20 s",
  "                      python3 etl_02_silver_to_gold.py            # ~19 s",
  "cd ../05_bigdata   && python3 spark_feature_store.py              # ~137 s",
  "cd ../04_etl       && python3 etl_04_carga_feature_store.py       # ~5 s",
  "cd ../06_gobierno  && python3 catalogo_datos.py",
  "cd ../07_analitica && python3 kpis_negocio.py",
]));

// ================================================================ DOC
const doc = new Document({
  creator: "II PEID - UNI FIEECS",
  title: "RiskStream - Trabajo de Fin de Programa",
  description: "Lakehouse analitico para deteccion de fraude y monitoreo AML",
  styles: {
    default: {
      document: { run: { font: "Calibri", size: 22 } },
    },
  },
  numbering: {
    config: [{
      reference: "vinetas",
      levels: [{ level: 0, format: LevelFormat.BULLET, text: "\u2022", alignment: AlignmentType.LEFT }],
    }],
  },
  sections: [{
    properties: {
      page: {
        margin: { top: 1440, right: 1440, bottom: 1440, left: 1440 },
      },
    },
    footers: {
      default: new Footer({
        children: [new Paragraph({
          alignment: AlignmentType.CENTER,
          children: [new TextRun({ children: [PageNumber.CURRENT], size: 18, font: "Calibri", color: "808080" })]
        })]
      })
    },
    children: [...portada, ...indice, ...cuerpo],
  }],
});

Packer.toBuffer(doc).then((buf) => {
  fs.writeFileSync("/mnt/user-data/outputs/TFP_APELLIDO1_APELLIDO2_APELLIDO3.docx", buf);
  console.log("OK -> TFP_APELLIDO1_APELLIDO2_APELLIDO3.docx");
});
