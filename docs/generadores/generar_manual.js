const fs = require('fs');
const d = require('docx');
const {
  Document, Packer, Paragraph, TextRun, HeadingLevel, AlignmentType,
  Table, TableRow, TableCell, WidthType, ShadingType, ImageRun,
  TableOfContents, PageBreak, Footer, PageNumber, convertInchesToTwip
} = d;

const FIG = "/home/claude/tfp_riskstream/00_docs/figuras";
const ANCHO = 9000;
const AZUL = "1F3864";
const NARANJA = "C55A11";
const ROJO = "B00020";
const VERDE = "2E7D32";

const P = (t, o = {}) => new Paragraph({
  alignment: o.align || AlignmentType.JUSTIFIED,
  spacing: { after: o.after ?? 140, line: 300 },
  children: [new TextRun({ text: t, size: o.size || 22, font: "Calibri",
                           bold: o.bold, italics: o.italics, color: o.color })]
});
const H1 = (t) => new Paragraph({
  heading: HeadingLevel.HEADING_1, spacing: { before: 320, after: 180 },
  children: [new TextRun({ text: t, size: 30, bold: true, color: AZUL, font: "Calibri" })] });
const H2 = (t) => new Paragraph({
  heading: HeadingLevel.HEADING_2, spacing: { before: 260, after: 140 },
  children: [new TextRun({ text: t, size: 25, bold: true, color: AZUL, font: "Calibri" })] });
const H3 = (t) => new Paragraph({
  heading: HeadingLevel.HEADING_3, spacing: { before: 200, after: 120 },
  children: [new TextRun({ text: t, size: 23, bold: true, color: "2E5496", font: "Calibri" })] });
const LI = (t) => new Paragraph({
  bullet: { level: 0 }, alignment: AlignmentType.JUSTIFIED, spacing: { after: 90, line: 290 },
  children: [new TextRun({ text: t, size: 22, font: "Calibri" })] });
const CODE = (ls) => ls.map(l => new Paragraph({
  spacing: { after: 0, line: 250 },
  shading: { type: ShadingType.CLEAR, fill: "F7F7F7" },
  children: [new TextRun({ text: l, size: 17, font: "Consolas" })] }));
const CAP = (t) => new Paragraph({
  alignment: AlignmentType.CENTER, spacing: { before: 60, after: 240 },
  children: [new TextRun({ text: t, size: 18, italics: true, color: "595959", font: "Calibri" })] });

// Imagen escalada a 6.5 pulgadas de ancho conservando proporción
function imagen(archivo, anchoPulg = 6.4) {
  const buf = fs.readFileSync(`${FIG}/${archivo}`);
  // dimensiones reales del PNG (cabecera IHDR)
  const w = buf.readUInt32BE(16), h = buf.readUInt32BE(20);
  const wpt = anchoPulg * 96;
  const hpt = Math.round(wpt * h / w);
  return new Paragraph({
    alignment: AlignmentType.CENTER, spacing: { before: 160, after: 40 },
    children: [new ImageRun({ data: buf, type: "png",
                              transformation: { width: Math.round(wpt), height: hpt } })]
  });
}

// Marcador visible para que el alumno inserte su propia captura real
function marcador(titulo, instruccion) {
  return new Table({
    width: { size: ANCHO, type: WidthType.DXA },
    columnWidths: [ANCHO],
    rows: [new TableRow({ children: [new TableCell({
      width: { size: ANCHO, type: WidthType.DXA },
      shading: { type: ShadingType.CLEAR, fill: "FFF8E7" },
      margins: { top: 180, bottom: 180, left: 200, right: 200 },
      children: [
        new Paragraph({ spacing: { after: 60 },
          children: [new TextRun({ text: `[ INSERTAR CAPTURA: ${titulo} ]`, size: 21, bold: true,
                                   color: NARANJA, font: "Calibri" })] }),
        new Paragraph({ spacing: { after: 0 },
          children: [new TextRun({ text: instruccion, size: 19, italics: true,
                                   color: "595959", font: "Calibri" })] })
      ]
    })] })]
  });
}

function tabla(enc, filas, anchos) {
  const w = anchos || enc.map(() => Math.floor(ANCHO / enc.length));
  const celda = (txt, i, head) => new TableCell({
    width: { size: w[i], type: WidthType.DXA },
    shading: { type: ShadingType.CLEAR, fill: head ? AZUL : "FFFFFF" },
    margins: { top: 60, bottom: 60, left: 90, right: 90 },
    children: [new Paragraph({ spacing: { after: 0, line: 260 },
      children: [new TextRun({ text: String(txt), size: 17, font: "Calibri",
                               bold: head, color: head ? "FFFFFF" : "000000" })] })]
  });
  return new Table({
    width: { size: ANCHO, type: WidthType.DXA }, columnWidths: w,
    rows: [new TableRow({ tableHeader: true, children: enc.map((h, i) => celda(h, i, true)) }),
           ...filas.map(f => new TableRow({ children: f.map((c, i) => celda(c, i, false)) }))]
  });
}

const c = [];

// ======================================================== PORTADA
c.push(
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 1000, after: 60 },
    children: [new TextRun({ text: "UNIVERSIDAD NACIONAL DE INGENIERÍA", size: 30, bold: true, color: AZUL, font: "Calibri" })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 40 },
    children: [new TextRun({ text: "Facultad de Ingeniería Económica, Estadística y Ciencias Sociales", size: 22, font: "Calibri" })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 700 },
    children: [new TextRun({ text: "II Programa de Especialización en Ingeniería de Datos", size: 22, font: "Calibri" })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 140 },
    children: [new TextRun({ text: "MANUAL DE IMPLEMENTACIÓN", size: 40, bold: true, color: AZUL, font: "Calibri" })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 500 },
    children: [new TextRun({ text: "Proyecto RiskStream · Lakehouse antifraude y AML sobre Microsoft Azure", size: 24, italics: true, font: "Calibri" })] }),
  imagen("fig01_arquitectura_general.png", 5.6),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 500 },
    children: [new TextRun({ text: "Lima, Perú — septiembre de 2026", size: 22, font: "Calibri" })] }),
  new Paragraph({ children: [new PageBreak()] }),
);

// ======================================================== ÍNDICE
c.push(H1("Índice"),
  P("Nota: para poblar el índice, hacer clic derecho sobre él en Microsoft Word y seleccionar «Actualizar campos» → «Actualizar toda la tabla».", { italics: true, size: 19, color: "808080" }),
  new TableOfContents("Contenido", { hyperlink: true, headingStyleRange: "1-3" }),
  new Paragraph({ children: [new PageBreak()] }));

// ======================================================== 1. OBJETIVOS
c.push(H1("1. Objetivos del proyecto"));

c.push(H2("1.1 El problema en cifras"));
c.push(P("Una fintech de pagos peruana con cerca de 60 mil clientes activos y dos millones de transacciones en dieciocho meses enfrenta dos problemas que comparten la misma materia prima —el dato transaccional— y por tanto la misma solución de ingeniería. El fraude se materializa en segundos pero se detecta en promedio treinta y ocho días después, cuando llega el contracargo. En paralelo, el motor de prevención de lavado de activos genera alertas cuya gran mayoría se descarta tras la investigación, consumiendo horas de analista que no se dedican a los casos que sí importan."));
c.push(tabla(["Indicador de la línea base", "Valor observado (18 meses)"], [
  ["Transacciones procesadas", "1 992 937"],
  ["Monto transado", "S/ 328.3 millones"],
  ["Pérdida por fraude", "S/ 1 757 233 (53.53 puntos básicos)"],
  ["Latencia media de detección", "38 días"],
  ["Tasa de falsos positivos AML", "77.8 %"],
  ["Costo desperdiciado en alertas descartadas", "S/ 330 820"],
], [4600, 4400]));
c.push(CAP("Tabla 1. Línea base calculada sobre la capa Gold del lakehouse."));

c.push(H2("1.2 Objetivo de negocio"));
c.push(P("Reducir la pérdida económica por fraude transaccional y el costo de investigación de alertas de lavado de activos, sin incrementar la fricción sobre el cliente legítimo. La restricción es tan importante como el objetivo: una entidad puede llevar el fraude a cero bloqueando todo, y quebrar en el intento. El indicador que gobierna el proyecto no es la tasa de detección aislada, sino la relación entre el fraude interceptado y el porcentaje de transacciones legítimas sometidas a fricción."));

c.push(H2("1.3 Objetivo de ingeniería de datos"));
c.push(P("Diseñar, implementar y desplegar en la nube un lakehouse analítico que integre seis fuentes operacionales heterogéneas, garantice la calidad y la trazabilidad del dato conforme a la Ley N.° 29733 y a la Resolución SBS N.° 2660-2015, e industrialice una feature store transaccional capaz de alimentar tanto el análisis histórico en lote como el scoring en tiempo casi real."));

c.push(H2("1.4 Objetivos específicos y su verificación"));
c.push(tabla(["Objetivo específico", "Cómo se verifica", "Resultado obtenido"], [
  ["Unificar 6 fuentes heterogéneas en un modelo conformado", "Conteo de filas por capa y bitácora de ejecución", "1 992 937 hechos cargados"],
  ["Control de calidad automatizado sobre 6 dimensiones DAMA", "Tabla gov.resultados_calidad por lote", "16 reglas · conformidad 99.15 %"],
  ["Historizar el perfil de riesgo del cliente", "Consulta de versiones en gold.dim_cliente", "7 011 versiones históricas"],
  ["Calcular 24 variables sin fuga de información futura", "Inspección de las ventanas del job Spark", "24 variables · lift 3.9×"],
  ["Marco de gobierno con catálogo, linaje y retención", "Tablas gov.catalogo_activos y gov.linaje", "23 campos · 10 relaciones"],
  ["Desplegar en Azure dentro del crédito estudiantil", "Consumo reportado por az consumption", "≈ USD 3 al mes"],
], [3300, 3100, 2600]));
c.push(CAP("Tabla 2. Objetivos específicos y evidencia de cumplimiento."));

c.push(new Paragraph({ children: [new PageBreak()] }));

// ======================================================== 2. ARQUITECTURA
c.push(H1("2. Cómo queda la arquitectura"));

c.push(H2("2.1 Arquitectura lógica: capas medallón y patrón Lambda"));
c.push(P("Se adoptó una arquitectura lakehouse organizada en capas medallón, complementada por un esquema transversal de gobierno. La elección responde a una tensión concreta del caso: el análisis de fraude requiere simultáneamente el dato crudo y de alta granularidad, para reconstruir la secuencia exacta de eventos de una investigación, y un modelo dimensional agregado para el tablero gerencial. Un data warehouse tradicional resuelve lo segundo y descarta lo primero; un data lake sin gobierno resuelve lo primero y degenera en un pantano de datos."));
c.push(imagen("fig01_arquitectura_general.png"));
c.push(CAP("Figura 1. Arquitectura lógica del lakehouse RiskStream."));
c.push(P("La rama de flujo no es un adorno. El caso exige dos regímenes temporales incompatibles: el reporte regulatorio necesita exactitud sobre el conjunto completo, lo que toma minutos; el bloqueo de una transacción fraudulenta necesita una decisión en menos de tres segundos, porque después el dinero ya salió. Ambas ramas comparten la misma función de scoring, lo que evita la deriva entre el entorno de entrenamiento y el de producción."));

c.push(H2("2.2 Responsabilidad de cada capa"));
c.push(tabla(["Capa", "Contenido", "Garantía que ofrece"], [
  ["Bronze", "Copia fiel e inmutable del origen, particionada por fecha", "Reproducibilidad: cualquier resultado puede recomputarse"],
  ["Silver", "Dato conformado, deduplicado, con PII tokenizada y score de calidad", "Confiabilidad: todo registro superó las reglas bloqueantes"],
  ["Gold", "Modelo dimensional Kimball, agregados y feature store", "Usabilidad: consultable sin conocer el origen"],
  ["Gov", "Catálogo, reglas, linaje, cuarentena y bitácora", "Auditabilidad: toda decisión es reconstruible"],
], [1100, 4300, 3600]));
c.push(CAP("Tabla 3. Responsabilidad y garantía de cada capa."));

c.push(H2("2.3 Arquitectura desplegada en Azure"));
c.push(P("El despliegue en Azure no es una traducción literal de la versión local. Cada componente se eligió por el par capacidad frente a costo por hora ociosa, porque la restricción real del proyecto es un crédito estudiantil de cien dólares que Azure no corta automáticamente al agotarse: solo envía alertas."));
c.push(imagen("fig02_arquitectura_azure.png"));
c.push(CAP("Figura 2. Despliegue sobre Microsoft Azure."));
c.push(P("La regla de diseño aplicada es que todo recurso con cargo fijo por hora está detrás de un interruptor y viene apagado por defecto. Event Hubs, Azure SQL y Data Factory solo se encienden el día de la demostración."));

c.push(H3("2.3.1 Equivalencias entre la versión local y la de Azure"));
c.push(tabla(["Componente local", "Equivalente en Azure", "Qué cambia en el código"], [
  ["Parquet en disco", "ADLS Gen2 con espacio jerárquico", "Rutas abfss://contenedor@cuenta.dfs.core.windows.net"],
  ["Tablas DuckDB", "Tablas Delta Lake", "MERGE INTO, OPTIMIZE ZORDER, time travel"],
  ["ASOF JOIN de DuckDB", "Unión de rango con hint(\"range_join\", 30)", "Spark no tiene ASOF; sin la sugerencia degenera en nested loop"],
  ["Sal en constante del código", "Ámbito de secretos sobre Key Vault", "dbutils.secrets.get(\"riskstream\", \"sal_pii\")"],
  ["Spark local[*]", "Job cluster de Databricks", "Mismo DAG, cambia el paralelismo"],
  ["DAG de Airflow", "Databricks Workflows", "Sin costo adicional de orquestación"],
], [2300, 2900, 3800]));
c.push(CAP("Tabla 4. Equivalencias entre entornos."));

c.push(H3("2.3.2 Servicios descartados y por qué"));
c.push(P("Declarar lo que no se usó es tan relevante como justificar lo que sí, porque es donde se demuestra criterio de arquitectura y no seguimiento de moda."));
c.push(tabla(["Servicio", "Motivo del descarte", "Alternativa adoptada"], [
  ["Microsoft Purview", "El Data Map se factura por unidad de capacidad y hora de forma continua, esté o no en uso: del orden de USD 250 al mes. Agotaría el crédito en menos de dos semanas", "Catálogo propio en tablas Delta más Unity Catalog, incluido en el tier Premium"],
  ["Synapse dedicated SQL pool", "El nivel más bajo cobra aunque no se consulte", "Databricks SQL sobre Delta, o Power BI leyendo Parquet"],
  ["Azure SQL provisionado", "Cargo continuo por vCore", "Azure SQL serverless con pausa automática, desactivado por defecto"],
  ["Event Hubs Standard", "Aproximadamente USD 22 al mes por unidad", "Event Hubs Basic, solo el día de la demostración"],
  ["Databricks Standard", "Microsoft bloqueó su creación el 1 de abril de 2026 y migra los existentes a Premium el 1 de octubre", "Premium, que además aporta Unity Catalog y logs de auditoría"],
], [2100, 4100, 2800]));
c.push(CAP("Tabla 5. Servicios evaluados y descartados."));

c.push(new Paragraph({ children: [new PageBreak()] }));

// ======================================================== 3. MODELO
c.push(H1("3. Cómo queda el modelo de datos"));

c.push(H2("3.1 Esquema estrella"));
c.push(P("La capa Gold implementa un esquema estrella con dos tablas de hechos, nueve dimensiones conformadas, una tabla de hechos agregada y una feature store. La declaración del grano precede a cualquier otra decisión de diseño: una fila por transacción financiera."));
c.push(imagen("fig03_modelo_estrella.png"));
c.push(CAP("Figura 3. Modelo dimensional según la metodología Kimball."));

c.push(H2("3.2 La decisión técnica que sostiene el modelo: SCD tipo 2 y unión temporal"));
c.push(P("La dimensión de cliente se historiza mediante cambio lento de tipo 2 sobre cinco atributos cuya evolución tiene significado analítico: segmento comercial, nivel de riesgo KYC, marca de persona expuesta políticamente, estado del cliente y ubigeo. La detección del cambio se realiza comparando un hash de esos atributos entre la versión vigente y el registro del log de captura de cambios."));
c.push(P("La consecuencia más relevante aparece al cargar la tabla de hechos. Si cada transacción se uniera a la versión vigente actual del cliente, un cliente que hoy figura como de riesgo alto aparecería como tal también en transacciones de hace un año, cuando su perfil era distinto. Ese sesgo retrospectivo inflaría artificialmente la capacidad predictiva de cualquier modelo entrenado sobre la tabla, y el modelo fracasaría en producción."));
c.push(imagen("fig05_scd2.png"));
c.push(CAP("Figura 5. Historización del cliente y asignación temporal de la clave subrogada."));
c.push(P("En DuckDB esto se resuelve con una unión ASOF nativa. En Spark no existe ese operador, por lo que se emplea una unión de rango con la sugerencia RANGE_JOIN de Databricks, que reparte el rango de vigencia en cubos y evita el producto cartesiano. Sin la sugerencia, unir dos millones de hechos contra sesenta y siete mil versiones degenera en un nested loop join y el job no termina."));

c.push(new Paragraph({ children: [new PageBreak()] }));

// ======================================================== 4. ETL
c.push(H1("4. Cómo queda el pipeline"));

c.push(H2("4.1 Flujo y compuerta de calidad"));
c.push(P("El primer proceso concentra la responsabilidad de saneamiento y actúa como compuerta: la promoción a Gold no ocurre si falla una regla declarada como bloqueante. El principio operativo es que un almacén que carga datos incorrectos con rapidez es peor que uno que carga datos correctos con retraso."));
c.push(imagen("fig04_flujo_calidad.png"));
c.push(CAP("Figura 4. Flujo del pipeline con compuerta de calidad y cuarentena."));
c.push(tabla(["Entidad", "Filas en origen", "Filas en Silver", "Observación"], [
  ["Clientes", "60 720", "59 769", "720 duplicados y 229 registros en cuarentena"],
  ["Cuentas", "81 000", "81 000", "568 claves foráneas huérfanas marcadas"],
  ["Transacciones", "2 008 035", "1 992 937", "15 098 descartadas por duplicidad o monto inválido"],
  ["Eventos de dispositivo", "400 000", "400 000", "11 943 con esquema incompleto, imputados"],
  ["Disputas", "12 437", "12 437", "Unicidad por transacción forzada"],
], [2000, 1700, 1700, 3600]));
c.push(CAP("Tabla 6. Resultados verificados de la ejecución del ETL 01."));

c.push(H2("4.2 Feature store distribuida y prevención de fuga de información"));
c.push(P("El tercer proceso constituye el componente de Big Data. La justificación del uso de Spark no es la moda tecnológica sino la naturaleza del cálculo: obtener, para cada una de dos millones de transacciones, el comportamiento del mismo cliente en las últimas horas y días exige ordenar y redistribuir el conjunto por cliente sobre el eje temporal."));
c.push(imagen("fig06_ventanas_features.png"));
c.push(CAP("Figura 6. Ventanas deslizantes y zona prohibida de información futura."));
c.push(P("Todas las ventanas se definen excluyendo la fila actual. Esta decisión, que puede parecer un detalle de implementación, es determinante: si la ventana incluyera la transacción evaluada, la variable contendría información que en producción no está disponible en el instante de la decisión, y el modelo aprendería una relación que no podrá reproducir."));

c.push(new Paragraph({ children: [new PageBreak()] }));

// ======================================================== 5. GOBIERNO
c.push(H1("5. Cómo queda el gobierno de datos"));
c.push(P("En un caso de fraude y prevención de lavado de activos, un dato mal gobernado no produce un reporte deficiente: produce una sanción. El marco se construyó sobre DAMA-DMBOK versión 2 y se ancló en la Ley N.° 29733, la Ley N.° 26702 en lo relativo al secreto bancario, la Resolución SBS N.° 2660-2015 y la Ley N.° 31814 sobre uso responsable de inteligencia artificial."));
c.push(imagen("fig07_gobierno_pii.png"));
c.push(CAP("Figura 7. Protección de datos personales, clasificación y retención."));
c.push(P("La decisión de diseño más relevante es que la información personal nunca cruza a la capa analítica. La tokenización se aplica en la frontera entre Bronze y Silver, no en la de consumo: el documento completo permanece en Bronze con acceso restringido, y la capa Silver conserva un token con sal gestionada en Key Vault más los cuatro últimos dígitos enmascarados. El token permite unir información entre sistemas y detectar duplicados sin posibilidad de reidentificación."));

c.push(H2("5.1 Linaje extremo a extremo"));
c.push(P("El esquema de gobierno registra diez transformaciones con origen, destino, tipo y proceso responsable. Con ello se responde en segundos la pregunta que formula toda auditoría: de dónde salió cada componente del score que bloqueó una transacción determinada."));
c.push(imagen("fig11_linaje.png"));
c.push(CAP("Figura 11. Linaje de un campo desde el sistema de origen hasta la decisión operativa."));

c.push(new Paragraph({ children: [new PageBreak()] }));

// ======================================================== 6. IMPLEMENTACIÓN
c.push(H1("6. Implementación paso a paso en Azure"));
c.push(P("Esta sección es el procedimiento reproducible. Las figuras muestran la secuencia y los resultados esperados; los recuadros marcados indican dónde debe insertarse la captura de pantalla del propio despliegue, que es la evidencia de que el trabajo se ejecutó y no solo se diseñó."));
c.push(imagen("fig08_secuencia_despliegue.png"));
c.push(CAP("Figura 8. Secuencia completa de implementación."));

c.push(H2("6.1 Paso 0 — Requisitos previos"));
c.push(...CODE([
  "# Azure CLI",
  "curl -sL https://aka.ms/InstallAzureCLIDeb | sudo bash      # Debian/Ubuntu",
  "# macOS:   brew install azure-cli",
  "# Windows: winget install Microsoft.AzureCLI",
  "",
  "pip install databricks-cli",
  "sudo apt-get install -y jq            # macOS: brew install jq",
  "",
  "az login",
  "az account show --query name -o tsv   # confirmar 'Azure for Students'",
]));
c.push(marcador("Portal de Azure — suscripción activa",
  "Portal → Suscripciones. Debe verse el nombre «Azure for Students» y el crédito restante. Es la evidencia del punto de partida."));
c.push(P(""));

c.push(H3("6.1.1 Verificación de la cuota de núcleos"));
c.push(P("Este es el punto donde más despliegues fallan, y el error que devuelve Databricks no menciona la cuota: el clúster simplemente nunca arranca. Se necesitan al menos cuatro núcleos de la familia DSv2."));
c.push(...CODE([
  "az vm list-usage --location eastus2 \\",
  "  --query \"[?contains(localName,'Standard DSv2 Family')].{limite:limit,uso:currentValue}\" -o table",
]));
c.push(P("Si el límite es menor: Portal → Suscripción → Uso + cuotas → filtrar por Compute → solicitar aumento. En suscripciones académicas suele aprobarse en minutos. La alternativa es cambiar de región."));
c.push(marcador("Uso + cuotas — familia DSv2",
  "Portal → Suscripción → Uso + cuotas, filtrado por «Standard DSv2 Family». Debe mostrar un límite igual o superior a 4."));
c.push(P(""));

c.push(H2("6.2 Paso 1 — Despliegue de la infraestructura"));
c.push(...CODE([
  "cd 09_azure/scripts",
  "./01_desplegar_infra.sh rskuni01 tucorreo@uni.edu.pe        # 3 a 6 minutos",
]));
c.push(P("El script valida la suscripción y la cuota, crea el grupo de recursos y despliega la plantilla Bicep con el lake, Key Vault, el workspace de Databricks, el Access Connector y el presupuesto con tres alertas. Las salidas quedan guardadas en salidas_despliegue.json para los pasos siguientes."));
c.push(marcador("Grupo de recursos desplegado",
  "Portal → Grupos de recursos → rg-riskstream-<prefijo>. Debe listar la cuenta de almacenamiento, el Key Vault, el workspace de Databricks y el Access Connector."));
c.push(P(""));
c.push(marcador("Presupuesto con las tres alertas",
  "Portal → Grupo de recursos → Presupuestos. Evidencia el control de costo: alertas al 50 %, al 80 % y al 100 % por pronóstico."));
c.push(P(""));

c.push(H2("6.3 Paso 2 — Carga de datos y configuración"));
c.push(...CODE([
  "./02_cargar_datos.sh rskuni01                               # 5 a 15 minutos",
]));
c.push(P("Genera la capa bronze si no existe, crea la sal de tokenización en Key Vault, sube los datos a ADLS Gen2, configura el ámbito de secretos de Databricks, importa los cuatro notebooks y crea la política de clúster."));
c.push(marcador("Explorador de almacenamiento — contenedor bronze",
  "Portal → Cuenta de almacenamiento → Explorador de almacenamiento → contenedor bronze. Debe verse la estructura de carpetas con transacciones particionadas por año y mes."));
c.push(P(""));
c.push(marcador("Key Vault — secreto de tokenización",
  "Portal → Key Vault → Secretos. Debe aparecer «sal-tokenizacion-pii». No mostrar el valor en la captura."));
c.push(P(""));

c.push(H2("6.4 Paso 3 — Creación del workflow"));
c.push(...CODE([
  "./03_crear_job.sh rskuni01 tucorreo@uni.edu.pe",
  "databricks jobs run-now --job-id <JOB_ID>",
]));
c.push(P("El workflow encadena las cuatro tareas sobre un único clúster efímero. Arrancar un clúster por tarea multiplicaría por cuatro el tiempo de arranque facturado. La programación viene en pausa: se ejecuta bajo demanda."));
c.push(marcador("Databricks Workflows — grafo de tareas",
  "Workspace → Workflows → riskstream_lakehouse_batch. Capturar el grafo con las cuatro tareas y sus dependencias, y una ejecución completada en verde."));
c.push(P(""));
c.push(marcador("Resultado del motor de calidad (notebook 01)",
  "Capturar la salida de la celda que muestra el semáforo por regla, con la columna resultado en PASS o FAIL."));
c.push(P(""));
c.push(marcador("SCD tipo 2 en funcionamiento (notebook 02)",
  "Ejecutar SELECT * FROM gold.dim_cliente WHERE id_cliente = <uno con dos versiones> ORDER BY version. Debe verse la versión 1 cerrada y la versión 2 vigente."));
c.push(P(""));
c.push(marcador("Delta time travel",
  "Ejecutar DESCRIBE HISTORY gold.fact_transaccion. Es la prueba de auditabilidad que ningún data lake sin Delta puede ofrecer."));
c.push(P(""));

c.push(H2("6.5 Paso 4 — Resultados del pipeline"));
c.push(P("La ejecución completa produce los siguientes resultados, que son los que deben coincidir con las capturas del propio despliegue."));
c.push(imagen("fig10_resultados.png"));
c.push(CAP("Figura 10. Poder discriminante del motor de scoring."));
c.push(P("Aplicando fricción únicamente sobre el tres por ciento de las transacciones se captura el 11.9 % del fraude confirmado, lo que representa un factor de mejora de 3.9 veces respecto de una revisión aleatoria del mismo volumen. La banda crítica concentra una tasa de fraude 6.7 veces superior a la banda baja."));

c.push(H2("6.6 Paso 5 — Conexión de Power BI"));
c.push(P("La opción recomendada por costo es leer directamente el Parquet publicado por el notebook 04. Power BI Desktop → Obtener datos → Azure Data Lake Storage Gen2 → URL del contenedor gold, carpeta publicacion_powerbi, en modo importación. Los cinco conjuntos ya vienen agregados y pesan pocos megabytes."));
c.push(P("La alternativa con conexión viva usa el conector de Azure Databricks, que requiere un SQL Warehouse encendido. Solo tiene sentido si se necesita DirectQuery."));
c.push(marcador("Tablero de Power BI",
  "Capturar el tablero terminado mostrando la evolución mensual de la pérdida, la matriz de riesgo por canal y hora, y la eficiencia del motor AML."));
c.push(P(""));

c.push(H2("6.7 Paso 6 — Eliminación de los recursos"));
c.push(P("Azure no corta el gasto al agotarse el presupuesto: solo envía alertas. El script de eliminación es la única garantía real de que el crédito deja de consumirse, y por eso forma parte del entregable y no es un extra."));
c.push(...CODE([
  "./99_eliminar_todo.sh rskuni01",
  "# ofrece respaldar la capa de publicación antes de eliminar",
  "",
  "az group list -o table                    # verificar la eliminación",
  "az consumption usage list --top 5 -o table  # confirmar que el gasto se detuvo",
]));

c.push(new Paragraph({ children: [new PageBreak()] }));

// ======================================================== 7. COSTOS
c.push(H1("7. Modelo de costos y controles"));
c.push(P("El crédito de Azure for Students es de cien dólares por doce meses, renovable mientras se mantenga la condición de estudiante. La disciplina de costos no es un detalle administrativo: es parte del diseño de la solución."));
c.push(imagen("fig09_costos.png"));
c.push(CAP("Figura 9. Costo mensual por escenario y consumo del crédito en el tiempo."));

c.push(H2("7.1 Costo de una ejecución completa"));
c.push(tabla(["Concepto", "Cálculo", "Costo"], [
  ["DBU (Jobs Compute, Premium)", "0.75 DBU × USD 0.30 por DBU-hora × 0.42 h", "≈ USD 0.09"],
  ["Máquina virtual Standard_DS3_v2 spot", "≈ USD 0.07 por hora × 0.42 h", "≈ USD 0.03"],
  ["Operaciones sobre ADLS Gen2", "Aproximadamente 50 000 operaciones", "≈ USD 0.01"],
  ["Total por corrida completa", "Unos 25 minutos de clúster", "≈ USD 0.13"],
], [3400, 3800, 1800]));
c.push(CAP("Tabla 7. Desglose del costo por ejecución."));
c.push(P("Con el patrón mínimo —almacenamiento siempre encendido más ocho ejecuciones manuales al mes— el crédito alcanza para más de dos años. El único riesgo real es el clúster interactivo olvidado, que puede consumir treinta y cinco dólares en un fin de semana."));

c.push(H2("7.2 Controles implementados"));
c.push(tabla(["Control", "Dónde está", "Qué evita"], [
  ["Política de clúster con nodo único", "politica_cluster_estudiante.json", "Crear por error un clúster multinodo"],
  ["Autoterminación obligatoria de 10 a 30 minutos", "Misma política", "El clúster olvidado encendido"],
  ["Máquina virtual spot con reserva de respaldo", "Política y definición del job", "Reduce el costo de cómputo entre 60 % y 80 %"],
  ["Un solo clúster efímero para las cuatro tareas", "job_riskstream.json", "Pagar cuatro arranques en vez de uno"],
  ["Programación en pausa por defecto", "job_riskstream.json", "Ejecuciones nocturnas no deseadas"],
  ["Alerta de presupuesto por pronóstico", "main.bicep", "Avisa antes de gastar, no después"],
  ["Recursos costosos apagados por defecto", "Parámetros del Bicep", "Event Hubs, SQL y ADF solo si se activan"],
  ["Política de ciclo de vida del almacenamiento", "main.bicep", "Crecimiento indefinido del lake"],
  ["Script de eliminación total", "99_eliminar_todo.sh", "El único corte real del gasto"],
], [3100, 2900, 3000]));
c.push(CAP("Tabla 8. Controles de costo implementados en el código."));

c.push(H2("7.3 Concesiones de seguridad declaradas"));
c.push(P("Este es un entorno académico y algunas decisiones se apartan de lo que se haría en producción. Conviene declararlo antes de que lo pregunte el jurado."));
c.push(tabla(["Decisión tomada", "Lo correcto en producción", "Por qué se hizo así"], [
  ["Acceso al lake con clave de cuenta en ámbito de secretos", "Access Connector con identidad administrada más Unity Catalog", "Las suscripciones académicas suelen carecer del permiso para asignar roles. El Bicep sí crea el Access Connector; si falla, la ruta por clave funciona"],
  ["Acceso público de red habilitado en el lake", "Private Endpoint con acción por defecto Denegar", "Un Private Endpoint cuesta cerca de USD 7.30 al mes y exige VNet injection en Databricks"],
  ["Databricks con IP pública", "VNet injection con IP privada", "Requiere una red virtual dedicada y más cuota de la disponible"],
  ["Sal sin rotación automática", "Rotación trimestral automatizada", "El procedimiento está documentado; automatizarlo excede el alcance"],
], [2700, 2900, 3400]));
c.push(CAP("Tabla 9. Concesiones respecto de un entorno productivo."));
c.push(P("La decisión que no se relajó: la información personal sigue tokenizada en la frontera Bronze a Silver, y la sal vive en Key Vault, nunca en el código ni en el lake. Es el control que protege al titular del dato y es innegociable independientemente del presupuesto."));

c.push(new Paragraph({ children: [new PageBreak()] }));

// ======================================================== 8. PROBLEMAS
c.push(H1("8. Solución de problemas frecuentes"));
c.push(tabla(["Síntoma", "Causa probable", "Solución"], [
  ["El clúster queda en Pending y luego falla", "Cuota de núcleos insuficiente", "Verificar con az vm list-usage; solicitar aumento o cambiar de región"],
  ["QuotaExceeded al desplegar Databricks", "Cuota regional agotada", "Cambiar la ubicación a eastus o centralus"],
  ["AuthorizationFailed en la asignación de rol", "La suscripción no permite asignar roles", "Es esperado: continuar, el script usa la ruta por clave de cuenta"],
  ["Forbidden al leer el lake", "Secreto storage_key desactualizado", "Reejecutar 02_cargar_datos.sh"],
  ["El notebook 02 tarda más de una hora", "Falta la sugerencia range_join", "Verificar que hint(\"range_join\", 30) esté en la unión con dim_cliente"],
  ["El clúster arranca en 8 a 10 minutos", "Normal en la primera ejecución", "Las siguientes arrancan en 3 a 5 minutos por caché de imagen"],
  ["El crédito baja más rápido de lo previsto", "Clúster interactivo encendido", "Ejecutar databricks clusters list y terminar los activos"],
  ["El presupuesto no envía alertas", "La fecha de inicio es anterior a hoy", "Ajustar startDate en el recurso presupuesto del Bicep"],
], [2900, 2700, 3400]));
c.push(CAP("Tabla 10. Diagnóstico de incidencias frecuentes."));

c.push(H2("8.1 Qué demostrar el día de la sustentación"));
c.push(P("Un recorrido de cinco minutos que evidencia el trabajo real:"));
c.push(LI("Portal de Azure: el grupo de recursos desplegado y el presupuesto con las tres alertas configuradas."));
c.push(LI("Databricks Workflows: ejecutar el job y mostrar el grafo de las cuatro tareas, incluyendo cómo la compuerta de calidad aborta el pipeline si falla una regla bloqueante."));
c.push(LI("Notebook 01: la tabla de resultados de calidad con el semáforo por regla."));
c.push(LI("Notebook 02: consultar dim_cliente filtrando un cliente con dos versiones, para mostrar el SCD tipo 2 funcionando sobre Delta."));
c.push(LI("Delta time travel: DESCRIBE HISTORY y una consulta VERSION AS OF, que es la prueba de auditabilidad que ningún data lake sin Delta puede ofrecer."));
c.push(LI("Power BI: el tablero leyendo la publicación desde el lake."));
c.push(P("Terminar ejecutando el script de eliminación frente al jurado es un buen cierre: demuestra que se entiende que la disciplina de costos forma parte de la ingeniería."));

// ======================================================== DOC
const doc = new Document({
  creator: "II PEID - UNI FIEECS",
  title: "Manual de Implementación - RiskStream en Azure",
  styles: { default: { document: { run: { font: "Calibri", size: 22 } } } },
  sections: [{
    properties: { page: { margin: { top: 1440, right: 1440, bottom: 1440, left: 1440 } } },
    footers: { default: new Footer({ children: [new Paragraph({
      alignment: AlignmentType.CENTER,
      children: [new TextRun({ children: [PageNumber.CURRENT], size: 18, font: "Calibri", color: "808080" })] })] }) },
    children: c,
  }],
});

Packer.toBuffer(doc).then((buf) => {
  fs.writeFileSync("/mnt/user-data/outputs/Manual_Implementacion_RiskStream_Azure.docx", buf);
  console.log("OK -> Manual_Implementacion_RiskStream_Azure.docx");
});
