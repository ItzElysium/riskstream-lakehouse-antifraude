const fs = require('fs');
const { imageSize } = (() => { try { return require('image-size'); } catch (e) { return {}; } })();
const {
  Document, Packer, Paragraph, TextRun, ImageRun, Table, TableRow, TableCell, WidthType, ShadingType,
  AlignmentType, HeadingLevel, LevelFormat, BorderStyle, PageBreak, Header, Footer, PageNumber,
  TableOfContents,
} = require('docx');

const EV = '/home/claude/ev/';
const AZUL = '1F3864', NAR = 'C55A11', GRIS = '595959';
const W = 9026; // A4 con márgenes de 1" -> ancho útil en DXA

function pngSize(f) {
  const b = fs.readFileSync(f);
  return { w: b.readUInt32BE(16), h: b.readUInt32BE(20) };
}
const R = (t, o = {}) => new TextRun({ text: t, font: 'Calibri', size: 22, ...o });
const P = (t, o = {}) => new Paragraph({ spacing: { after: 120, line: 276 }, alignment: AlignmentType.JUSTIFIED, children: Array.isArray(t) ? t : [R(t)], ...o });
const B = (t) => R(t, { bold: true });
const H1 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_1, pageBreakBefore: true, spacing: { before: 120, after: 200 }, children: [new TextRun({ text: t })] });
const H1n = (t) => new Paragraph({ heading: HeadingLevel.HEADING_1, spacing: { before: 240, after: 200 }, children: [new TextRun({ text: t })] });
const H2 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_2, spacing: { before: 240, after: 120 }, children: [new TextRun({ text: t })] });
const LI = (t, lvl = 0) => new Paragraph({ numbering: { reference: 'vi', level: lvl }, spacing: { after: 60 }, children: Array.isArray(t) ? t : [R(t)] });
const NUM = (t, ref = 'num') => new Paragraph({ numbering: { reference: ref, level: 0 }, spacing: { after: 60 }, children: Array.isArray(t) ? t : [R(t)] });
const CODE = (lines) => lines.map((l, i) => new Paragraph({
  shading: { type: ShadingType.CLEAR, fill: 'F2F2F2', color: 'auto' },
  spacing: { after: i === lines.length - 1 ? 160 : 0 },
  indent: { left: 200, right: 200 },
  children: [new TextRun({ text: l || ' ', font: 'Consolas', size: 18 })],
}));
let nFig = 0;
function IMG(file, caption, maxW = 600) {
  const s = pngSize(EV + file);
  const w = Math.min(maxW, s.w), h = Math.round(s.h * w / s.w);
  nFig++;
  return [
    new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 120, after: 60 }, keepNext: true,
      children: [new ImageRun({ type: 'png', data: fs.readFileSync(EV + file), transformation: { width: w, height: h },
        altText: { title: caption, description: caption, name: file } })] }),
    new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 200 },
      children: [R(`Figura ${nFig}. `, { bold: true, size: 18, color: AZUL }), R(caption, { italics: true, size: 18, color: GRIS })] }),
  ];
}
function MARCA(t) {
  nFig++;
  const brd = { style: BorderStyle.DASHED, size: 8, color: NAR };
  return [new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: [W], rows: [new TableRow({ children: [new TableCell({
    width: { size: W, type: WidthType.DXA }, borders: { top: brd, bottom: brd, left: brd, right: brd },
    shading: { type: ShadingType.CLEAR, fill: 'FDF2E9', color: 'auto' },
    margins: { top: 400, bottom: 400, left: 200, right: 200 },
    children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [R('[ PEGAR CAPTURA AQUÍ ]', { bold: true, color: NAR })] }),
      new Paragraph({ alignment: AlignmentType.CENTER, children: [R(t, { size: 20, color: GRIS })] })] })] })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 60, after: 200 },
    children: [R(`Figura ${nFig}. `, { bold: true, size: 18, color: AZUL }), R(t, { italics: true, size: 18, color: GRIS })] })];
}
function NOTA(t, fill = 'EAF1FB', color = AZUL) {
  const brd = { style: BorderStyle.SINGLE, size: 4, color: fill };
  return new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: [W], rows: [new TableRow({ children: [new TableCell({
    width: { size: W, type: WidthType.DXA }, borders: { top: brd, bottom: brd, right: brd, left: { style: BorderStyle.SINGLE, size: 24, color } },
    shading: { type: ShadingType.CLEAR, fill, color: 'auto' }, margins: { top: 100, bottom: 100, left: 180, right: 180 },
    children: (Array.isArray(t) ? t : [t]).map(x => new Paragraph({ spacing: { after: 40 }, children: typeof x === 'string' ? [R(x, { size: 20 })] : x })) })] })] });
}
function TABLA(head, rows, widths) {
  const tot = widths.reduce((a, b) => a + b, 0);
  const brd = { style: BorderStyle.SINGLE, size: 4, color: 'BFBFBF' };
  const borders = { top: brd, bottom: brd, left: brd, right: brd };
  const cell = (t, i, h, z) => new TableCell({ width: { size: widths[i], type: WidthType.DXA }, borders,
    shading: { type: ShadingType.CLEAR, fill: h ? AZUL : (z ? 'F2F6FC' : 'FFFFFF'), color: 'auto' },
    margins: { top: 60, bottom: 60, left: 100, right: 100 },
    children: String(t).split('|').map(x => new Paragraph({ children: [R(x, { size: 19, bold: h, color: h ? 'FFFFFF' : '000000' })] })) });
  return new Table({ width: { size: tot, type: WidthType.DXA }, columnWidths: widths, rows: [
    new TableRow({ tableHeader: true, children: head.map((t, i) => cell(t, i, true)) }),
    ...rows.map((r, k) => new TableRow({ cantSplit: true, children: r.map((t, i) => cell(t, i, false, k % 2)) }))] });
}
const SP = () => new Paragraph({ spacing: { after: 120 }, children: [] });

const estilos = {
  default: { document: { run: { font: 'Calibri', size: 22 } } },
  paragraphStyles: [
    { id: 'Heading1', name: 'Heading 1', basedOn: 'Normal', next: 'Normal', quickFormat: true,
      run: { size: 32, bold: true, font: 'Calibri', color: AZUL }, paragraph: { spacing: { before: 240, after: 200 }, outlineLevel: 0 } },
    { id: 'Heading2', name: 'Heading 2', basedOn: 'Normal', next: 'Normal', quickFormat: true,
      run: { size: 26, bold: true, font: 'Calibri', color: NAR }, paragraph: { spacing: { before: 200, after: 120 }, outlineLevel: 1 } },
  ],
};
const numeracion = { config: [
  { reference: 'vi', levels: [
    { level: 0, format: LevelFormat.BULLET, text: '•', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 270 } } } },
    { level: 1, format: LevelFormat.BULLET, text: '–', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 1080, hanging: 270 } } } }] },
  ...['num', 'num2', 'num3', 'num4', 'num5'].map(r => ({ reference: r, levels: [
    { level: 0, format: LevelFormat.DECIMAL, text: '%1.', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 300 } } } }] })),
] };
function seccion(titulo, children) {
  return {
    properties: { page: { size: { width: 11906, height: 16838 }, margin: { top: 1440, bottom: 1300, left: 1440, right: 1440 } } },
    headers: { default: new Header({ children: [new Paragraph({ alignment: AlignmentType.RIGHT,
      border: { bottom: { style: BorderStyle.SINGLE, size: 4, color: 'BFBFBF', space: 4 } },
      children: [R(titulo, { size: 16, color: GRIS })] })] }) },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER,
      children: [R('Página ', { size: 16, color: GRIS }), new TextRun({ children: [PageNumber.CURRENT], size: 16, color: GRIS })] })] }) },
    children,
  };
}
function portada(titulo, subtitulo, extra) {
  const c = (t, o) => new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 120 }, children: [R(t, o)] });
  return [
    new Paragraph({ spacing: { before: 1200 }, children: [] }),
    c('UNIVERSIDAD NACIONAL DE INGENIERÍA', { bold: true, size: 30, color: AZUL }),
    c('Facultad de Ingeniería Económica, Estadística y Ciencias Sociales (FIEECS)', { size: 22 }),
    c('II Programa de Especialización en Ingeniería de Datos', { size: 22 }),
    new Paragraph({ spacing: { before: 1000 }, children: [] }),
    c(titulo, { bold: true, size: 44, color: AZUL }),
    c(subtitulo, { size: 28, color: NAR }),
    new Paragraph({ spacing: { before: 200, after: 200 }, alignment: AlignmentType.CENTER,
      border: { bottom: { style: BorderStyle.SINGLE, size: 12, color: NAR, space: 6 } }, children: [] }),
    ...extra.map(t => c(t, { size: 22, color: GRIS })),
    new Paragraph({ spacing: { before: 2400 }, children: [] }),
    c('Integrantes: ______________________________   ______________________________', { size: 20 }),
    c('Lima, Perú — septiembre de 2026', { size: 22, bold: true }),
    new Paragraph({ children: [new PageBreak()] }),
  ];
}

/* =========================================================================
   DOCUMENTO 1: MANUAL DE IMPLEMENTACIÓN v2 CON EVIDENCIAS
   ========================================================================= */
const m = [];
m.push(...portada('RISKSTREAM', 'Manual de implementación en Microsoft Azure — versión 2 con evidencias',
  ['Plataforma lakehouse de riesgo transaccional (fraude y AML) para banca retail',
   'Azure Databricks · ADLS Gen2 · Unity Catalog · Delta Lake · Power BI']));

m.push(H1n('Contenido'));
m.push(new TableOfContents('Contenido', { hyperlink: true, headingStyleRange: '1-2' }));
m.push(P([R('Si el índice aparece vacío: clic derecho sobre él → «Actualizar campos» → «Actualizar toda la tabla».', { italics: true, size: 18, color: GRIS })]));
m.push(SP());
m.push(TABLA(['Versión', 'Fecha', 'Cambio'], [
  ['1.0', 'Ago-2026', 'Manual inicial (diseño sobre Hive metastore, VM spot, eastus2).'],
  ['2.0', 'Sep-2026', 'Implementación real: centralus, Unity Catalog, Standard_D4s_v3, CLI Databricks v1.x, publicación CSV para Power BI, evidencias y lecciones aprendidas.'],
], [1200, 1400, 6426]));

/* 1. Resumen ejecutivo */
m.push(H1('1. Resumen ejecutivo'));
m.push(P('RiskStream es un lakehouse que integra las transacciones de una entidad financiera retail con su maestro de clientes, alertas AML y catálogos geográficos, para responder tres preguntas de negocio: ¿dónde y cuándo se concentra el fraude?, ¿cuánto cuesta el sistema de alertas AML y cuánto de ese costo es ruido (falsos positivos)?, y ¿qué clientes o redes deben priorizarse?'));
m.push(P('El proyecto se desplegó de extremo a extremo en una suscripción Azure for Students, completamente automatizado con Bicep y scripts Bash, y se validó con el job de Databricks en estado exitoso. Los resultados medidos son:'));
m.push(TABLA(['Indicador', 'Resultado', 'Lectura de negocio'], [
  ['Transacciones procesadas', '1,992,937', 'Volumen de un mes típico de un banco mediano.'],
  ['Monto transado', 'S/ 328.3 MM', 'Base para medir pérdida en puntos básicos.'],
  ['Fraudes confirmados', '12,393', 'Etiqueta disponible para entrenar modelos.'],
  ['Pérdida por fraude', 'S/ 1,757,233', 'Impacto directo en P&L.'],
  ['Costo operativo AML', 'S/ 1,859,150', 'Del cual S/ 330,820 corresponde a falsos positivos.'],
  ['% falsos positivos AML', '77.84 %', 'Ocho de cada diez alertas no aportan valor.'],
  ['Ahorro anualizado estimado', 'S/ 187,653', 'Al recalibrar las reglas AML menos eficientes.'],
  ['Lift del score de riesgo', '3.9×', 'La banda CRÍTICO concentra 3.9 veces más fraude que el promedio.'],
  ['Cambios SCD2 en clientes', '7,007', 'Historial de segmento con vigencias (66,780 filas en dim_cliente).'],
  ['Reglas de calidad', '13 (12 PASS, 1 FAIL)', 'DQ012 al 99.304 % frente a un umbral de 99.5 %: se documenta, no se oculta.'],
], [2600, 2000, 4426]));
m.push(SP());
m.push(NOTA([[B('Mensaje para la sustentación: '), R('la plataforma no solo mueve datos; cuantifica S/ 3.6 MM entre pérdida por fraude y costo AML y señala dónde recuperar valor (reglas AML con alta tasa de falsos positivos, franjas y canales críticos, redes de cuentas mula).', { size: 20 })]]));

/* 2. Arquitectura */
m.push(H1('2. Arquitectura implementada'));
m.push(...IMG('fig_arq_v2.png', 'Arquitectura desplegada en Azure (región centralus, prefijo rskupn02).', 620));
m.push(TABLA(['Recurso', 'Nombre real', 'Función'], [
  ['Grupo de recursos', 'rg-riskstream-rskupn02', 'Agrupa todo el proyecto; se elimina con un solo comando.'],
  ['ADLS Gen2', 'rskupn02lakehtgx', 'Contenedores bronze, silver, gold, checkpoints y scripts. Ciclo de vida a cool (30 d) y archive (365 d).'],
  ['Azure Databricks Premium', 'workspace rskupn02 (adb-7405616708329430)', 'Cómputo Spark, Unity Catalog y orquestación del job.'],
  ['Access Connector', 'identidad administrada', 'Da acceso al lake sin claves (rol Storage Blob Data Contributor).'],
  ['Key Vault', 'rskupn02-kv-htgx', 'Guarda la sal de seudonimización PII y secretos.'],
  ['Unity Catalog', 'rskupn02_lake_cred + 4 external locations', 'Gobierno: permisos por capa, linaje y auditoría.'],
  ['Job', 'riskstream (job_id 798687217230067)', '4 tareas encadenadas; cluster D4s_v3, DBR 15.4 LTS, single node.'],
  ['Presupuesto', 'alertas FinOps', 'Avisos por correo al 50/80/100 % del monto definido.'],
], [2000, 2900, 4126]));
m.push(SP());
m.push(H2('2.1 Decisiones de diseño y su porqué'));
m.push(LI([B('Unity Catalog en lugar de Hive metastore: '), R('las cuentas nuevas de Databricks ya no crean Hive metastore; además UC aporta linaje y permisos centralizados, un requisito real en banca (SBS).')]));
m.push(LI([B('Identidad administrada en lugar de claves: '), R('el Access Connector evita que una clave del storage viaje en notebooks o capturas.')]));
m.push(LI([B('Cluster de un solo nodo D4s_v3: '), R('la cuota de Azure for Students es de 4 vCPU; con 2 M de filas un nodo de 16 GB termina el pipeline en ~10 minutos.')]));
m.push(LI([B('Publicación CSV en gold para Power BI: '), R('Power BI Desktop lee el lake directamente sin mantener un SQL Warehouse encendido (costo cero cuando nadie consulta).')]));

/* 3. Prerrequisitos */
m.push(H1('3. Prerrequisitos y restricciones de la suscripción'));
m.push(TABLA(['Elemento', 'Valor verificado'], [
  ['Suscripción', 'Azure for Students (crédito USD 100, sin tarjeta)'],
  ['Regiones permitidas por política', 'canadacentral, centralus, chilecentral, eastus, mexicocentral'],
  ['Cuota vCPU familia DSv2', '4 vCPU (alcanza para un solo nodo de 4 vCPU)'],
  ['Herramienta de trabajo', 'Azure Cloud Shell (Bash) — no requiere instalar nada en la PC'],
  ['Databricks CLI', 'v1.17 (versión nueva; la antigua pip databricks-cli no es compatible)'],
  ['Power BI Desktop', 'Versión gratuita, conexión Azure Data Lake Storage Gen2 con cuenta organizacional'],
], [3200, 5826]));
m.push(SP());
m.push(NOTA([[B('Importante: '), R('la sesión de Cloud Shell es efímera. Si se cierra, hay que volver a subir riskstream_azure.zip y descomprimirlo; los recursos de Azure no se pierden.', { size: 20 })]], 'FDF2E9', NAR));

/* 4. Paso a paso */
m.push(H1('4. Implementación paso a paso con evidencias'));
m.push(H2('4.1 Paso 0 — Preparar el entorno'));
m.push(P('Se sube el paquete a Cloud Shell y se ejecuta el script de preparación. Instala la Databricks CLI, registra los proveedores y lee la política de regiones de la suscripción.'));
m.push(...CODE(['unzip -q riskstream_azure.zip', 'cd riskstream_azure/09_azure/scripts && chmod +x *.sh', 'export UBICACION=centralus', './00_preparar_entorno.sh centralus']));
m.push(...IMG('e01c.png', 'Primera ejecución: el script detecta que eastus2 no está permitida y lista las regiones válidas.', 520));
m.push(...IMG('e02_region_cuota.png', 'Validación de región permitida y cuota de vCPU.', 520));

m.push(H2('4.2 Paso 1 — Desplegar la infraestructura (Bicep)'));
m.push(P('Un único archivo main.bicep crea el storage, Key Vault, Databricks, Access Connector con su rol y el presupuesto. El despliegue es idempotente: se puede volver a ejecutar sin duplicar recursos.'));
m.push(...CODE(['./01_desplegar_infra.sh rskupn02 <correo-institucional>']));
m.push(...IMG('e03_despliegue.png', 'Despliegue completado en centralus; las salidas se guardan en salidas_despliegue.json.', 480));

m.push(H2('4.3 Paso 2 — Generar datos, configurar Unity Catalog y subir notebooks'));
m.push(P('El script genera los datos sintéticos, los sube al contenedor bronze, crea la credencial de almacenamiento y las cuatro external locations en Unity Catalog, guarda la sal en Key Vault e importa los notebooks al workspace.'));
m.push(...CODE(['./02_cargar_datos.sh', './03_crear_job.sh', './04_ejecutar_pipeline.sh --no-wait']));
m.push(...IMG('e04_carga_uc.png', 'Salida de los pasos 02, 03 y 04: Unity Catalog configurado, job creado y ejecución lanzada.', 560));

m.push(H2('4.4 Paso 3 — Ejecutar el pipeline medallion'));
m.push(P('El job encadena cuatro notebooks: 01 bronze→silver (limpieza, tipado, tokenización y calidad), 02 silver→gold (modelo estrella y SCD2), 03 feature store (24 variables y score de riesgo) y 04 gobierno y KPIs (catálogo, linaje, indicadores y publicación para Power BI).'));
m.push(...IMG('e05_job_running.png', 'Job en ejecución en Databricks (Jobs & Pipelines → riskstream).', 600));
m.push(...IMG('e06_bronze_ok.png', 'Primera tarea completada (bronze → silver).', 600));
m.push(...IMG('e07_pipeline_ok.png', 'Las cuatro tareas en verde: pipeline completo en ~10 minutos.', 600));

m.push(H2('4.5 Paso 4 — Validar resultados en Databricks'));
m.push(P('Cada evidencia responde una pregunta del jurado: ¿los números son correctos?, ¿los datos son confiables?, ¿se conserva la historia?, ¿se protege la información personal?'));
m.push(...IMG('e08_resumen_c.png', 'Resumen ejecutivo: transacciones, monto, fraudes, pérdida y costo AML.', 600));
m.push(...IMG('e09_calidad_c.png', 'Tablero de calidad: 13 reglas, solo DQ012 por debajo del umbral (99.304 % vs 99.5 %).', 600));
m.push(...IMG('e10_scd2_c.png', 'SCD2: el cliente 100884 pasa de MASIVO a EMERGENTE el 2025-09-08, conservando ambas versiones.', 600));
m.push(...IMG('e11_timetravel_c.png', 'Time travel de Delta Lake: 1,992,937 filas hoy frente a 0 en la versión 0.', 600));
m.push(...IMG('e12_score_c.png', 'Bandas del score de riesgo: CRÍTICO 3.389 %, ALTO 2.139 %, MEDIO 0.963 %, BAJO 0.502 %.', 600));
m.push(...IMG('e13_pii_c.png', 'Protección de datos personales: tarjeta enmascarada (****4300) y token SHA-256 con sal.', 600));

m.push(H2('4.6 Paso 5 — Tablero en Power BI'));
m.push(P('Power BI Desktop se conecta a Azure Data Lake Storage Gen2 con la cuenta institucional. Una función M (fnLeer) lee cada carpeta de gold/publicacion_powerbi_csv y tipa las columnas numéricas automáticamente.'));
m.push(...CODE([
  '(conjunto as text) =>',
  'let',
  '    Cuenta = "rskupn02lakehtgx",',
  '    Origen = AzureStorage.DataLake("https://" & Cuenta & ".dfs.core.windows.net/gold/publicacion_powerbi_csv/" & conjunto),',
  '    Csv    = Table.SelectRows(Origen, each [Extension] = ".csv"),',
  '    Tabla  = Table.PromoteHeaders(Csv.Document(Csv{0}[Content], [Delimiter=",", Encoding=65001]), [PromoteAllScalars=true])',
  'in  Tabla   // (versión completa con tipado automático en el archivo .pbix)',
]));
m.push(...IMG('e14_powerquery.png', 'Power Query: consulta CanalHora cargada desde el lake mediante fnLeer.', 600));
m.push(TABLA(['Visual', 'Fuente', 'Pregunta que responde'], [
  ['Tarjetas KPI', 'Medidas DAX', '¿Cuánto volumen, fraude, pérdida y ruido AML hay?'],
  ['Línea mensual', 'q01_evolucion_mensual', '¿La pérdida sube o baja? ¿hay estacionalidad?'],
  ['Matriz canal × franja horaria', 'q02_matriz_canal_hora', '¿Dónde y cuándo reforzar controles?'],
  ['Barras costo AML por regla', 'q03_eficiencia_aml', '¿Qué reglas recalibrar primero?'],
  ['Barras por departamento', 'q07_geografia', '¿Qué regiones concentran el riesgo?'],
  ['Tabla redes mula', 'q06_redes_mulas', '¿Qué cuentas investigar hoy?'],
], [2600, 2600, 3826]));
m.push(SP());
m.push(...MARCA('Tablero final de Power BI («Trabajo power bi.pbix»): Archivo → Exportar → PDF, o Win+Shift+S sobre la página completa.'));

/* 5. Incidentes */
m.push(H1('5. Incidentes y lecciones aprendidas'));
m.push(P('Documentar los problemas reales es parte del valor del proyecto: son los mismos que aparecen en un despliegue empresarial.'));
m.push(TABLA(['#', 'Incidente', 'Causa raíz', 'Solución aplicada'], [
  ['1', 'Región eastus2 rechazada', 'Política de regiones permitidas de Azure for Students', 'El script 00 lee la política y sugiere regiones válidas.'],
  ['2', 'SkuNotAvailable (DS3_v2 en eastus)', 'SKU sin capacidad para suscripciones de estudiante', 'Redespliegue en centralus con Standard_D4s_v3.'],
  ['3', 'InvalidAuthenticationTokenTenant', 'Proveedor Databricks aún limpiando un despliegue previo', 'Esperar la eliminación, re-registrar el proveedor y reintentar.'],
  ['4', 'silver_to_gold detenido 31 min', 'Hint range_join con fecha 9999-12-31 multiplicaba rangos', 'Se retiró el hint; reparación del run en 10 min.'],
  ['5', 'Ubigeo sin ceros a la izquierda', 'Inferencia de tipos numérica en CSV', 'Lectura forzada como texto (leer_csv).'],
  ['6', 'MERGE SCD2 sin filas nuevas', 'El MERGE invalidaba el DataFrame en caché', 'Tabla Delta de staging antes del MERGE.'],
  ['7', 'Parquet TIMESTAMP(NANOS)', 'pandas escribe nanosegundos; Spark lee microsegundos', 'coerce_timestamps="us" en el generador.'],
  ['8', 'Colaborador externo rechazado', 'Tenant UPN no admite invitados de otros dominios', 'Usar correos @upn.pe o compartir exportaciones.'],
], [400, 2400, 3000, 3226]));
m.push(SP());
m.push(NOTA([[B('Lección clave: '), R('en la nube el código rara vez es el problema principal; lo son las cuotas, políticas, regiones e identidades. Por eso los scripts validan esas condiciones antes de gastar crédito.', { size: 20 })]]));
m.push(SP());
m.push(...IMG('p1_sku.png', 'Incidente 2: error SkuNotAvailable al crear el cluster.', 560));
m.push(...IMG('p2_trabado.png', 'Incidente 4: tarea silver_to_gold detenida por el hint de range join.', 600));
m.push(...IMG('p3_tenant.png', 'Incidente 3: error de token de tenant al crear el workspace.', 560));

/* 6. Costos */
m.push(H1('6. Costos y FinOps'));
m.push(P('Azure no detiene el consumo al agotar el presupuesto: solo alerta. Las medidas de control aplicadas fueron:'));
m.push(LI('Cluster de job efímero: existe solo mientras corre el pipeline (~10 min).'));
m.push(LI('Cluster interactivo con autoterminación a los 15 minutos y sin Photon.'));
m.push(LI('Presupuesto con alertas por correo y ciclo de vida del lake (cool / archive).'));
m.push(LI('Power BI lee archivos CSV del lake: no hay SQL Warehouse encendido.'));
m.push(LI('Script 99_eliminar_todo.sh para borrar todo al terminar, incluidos los objetos de Unity Catalog y el Key Vault purgado.'));
m.push(SP());
m.push(TABLA(['Concepto', 'Gasto real (USD)', 'Fuente'], [
  ['Azure Databricks (DBU)', '________', 'Cost Management → Análisis de costos → agrupar por servicio'],
  ['Máquinas virtuales (nodos del cluster)', '________', 'ídem'],
  ['Storage + Key Vault + otros', '________', 'ídem'],
  ['Total del proyecto', '________', 'Crédito restante: Portal → Suscripción → Información general'],
], [3400, 1800, 3826]));
m.push(SP());
m.push(...MARCA('Cost Management → Análisis de costos del grupo rg-riskstream-rskupn02, agrupado por nombre de servicio.'));

/* 7. Seguridad */
m.push(H1('7. Seguridad, gobierno y cumplimiento'));
m.push(TABLA(['Control', 'Implementación', 'Relación normativa'], [
  ['Datos personales seudonimizados', 'Tarjeta enmascarada y token SHA-256 con sal en Key Vault', 'Ley 29733 de Protección de Datos Personales'],
  ['Acceso sin claves', 'Identidad administrada (Access Connector) y token AAD en la CLI', 'Buenas prácticas de ciberseguridad SBS'],
  ['Gobierno por capa', 'Unity Catalog: external locations por contenedor, permisos por grupo', 'Trazabilidad y linaje de reportes regulatorios'],
  ['Historia auditable', 'Delta time travel y SCD2 con vigencias', 'Reconstrucción del estado a una fecha'],
  ['Calidad documentada', '13 reglas con umbral y resultado persistido', 'Gestión de calidad de datos para reportes'],
], [2600, 3600, 2826]));
m.push(SP());
m.push(NOTA([[B('Cuidado con las evidencias: '), R('nunca incluir en el informe ni en el video capturas donde aparezcan claves de acceso del storage, tokens o correos personales de terceros. Si una clave se expuso, rotarla en Portal → Storage account → Claves de acceso → Rotar.', { size: 20 })]], 'FDF2E9', NAR));

/* 8. Eliminación */
m.push(H1('8. Eliminación de recursos'));
m.push(P('Al terminar la sustentación se ejecuta el script de eliminación. Ofrece descargar antes la publicación de Power BI como respaldo.'));
m.push(...CODE(['./99_eliminar_todo.sh rskupn02      # escribir ELIMINAR para confirmar', 'az group list -o table              # verificar que ya no aparece el grupo']));

/* 9. Próximos pasos */
m.push(H1('9. Próximos pasos y escalamiento'));
m.push(TABLA(['Horizonte', 'Iniciativa', 'Valor esperado'], [
  ['Corto plazo', 'Modelo de ML (gradient boosting) sobre el feature store con MLflow', 'Superar el lift 3.9× del score por reglas; reducir fricción del 3 %.'],
  ['Corto plazo', 'Recalibrar las reglas AML con mayor tasa de falsos positivos', 'Capturar el ahorro estimado de S/ 187,653 al año.'],
  ['Mediano plazo', 'Streaming con Auto Loader / Structured Streaming', 'Detección casi en tiempo real en canales digitales.'],
  ['Mediano plazo', 'Orquestación CI/CD con Databricks Asset Bundles y GitHub Actions', 'Despliegues repetibles entre ambientes dev/qa/prod.'],
  ['Largo plazo', 'Producto replicable para cooperativas y cajas municipales', 'Plantilla de lakehouse de riesgo como servicio gestionado.'],
], [1700, 3900, 3426]));

/* Anexo */
m.push(H1('Anexo A. Secuencia completa de comandos'));
m.push(...CODE([
  '# Cloud Shell (Bash)',
  'unzip -q riskstream_azure.zip && cd riskstream_azure/09_azure/scripts && chmod +x *.sh',
  'export UBICACION=centralus',
  './00_preparar_entorno.sh centralus',
  './01_desplegar_infra.sh rskupn02 <correo-institucional>',
  './02_cargar_datos.sh',
  './03_crear_job.sh',
  './04_ejecutar_pipeline.sh --no-wait',
  '# ... validar en Databricks y Power BI ...',
  './99_eliminar_todo.sh rskupn02',
]));

/* =========================================================================
   DOCUMENTO 2: GUION DE VIDEO Y PLAN DE DIVISIÓN
   ========================================================================= */
const g = [];
g.push(...portada('RISKSTREAM', 'Guion de video y plan de división para dos integrantes',
  ['Duración objetivo: 13.5 minutos (A: 6 min · B: 7.5 min) con la presentación Presentacion_RiskStream.pptx', 'Formato: voz + pantalla compartida, 1920×1080']));

const NOTAS = JSON.parse(fs.readFileSync('/home/claude/ev/notas.json', 'utf8'));
const TIT = (o) => o.n === 1 ? 'Portada' : (o.n === 16 ? 'Cierre' : o.texts[1]);
const META = (o) => { const m = o.notes.match(/^(EXPONE [AB]|AMBOS) \((\d+:\d+)\)/); return m ? [m[1].replace('EXPONE ', ''), m[2]] : ['', '']; };
g.push(H1n('1. Plan de división'));
g.push(P('La presentación de 16 diapositivas (Presentacion_RiskStream.pptx) sigue la lógica «construir → demostrar valor». El Integrante A cuenta el problema y cómo se construyó la plataforma (diapositivas 1 a 7); el Integrante B demuestra que los datos son confiables y qué decisiones de negocio habilitan (8 a 16). Duración total estimada: 13 min 35 s, dentro del máximo de 15 minutos. El texto de cada diapositiva también está en las notas del orador de la PPT.'));
g.push(TABLA(['Diap.', 'Contenido', 'Expone', 'Tiempo'], NOTAS.map(o => [String(o.n), TIT(o), META(o)[0], META(o)[1]]), [900, 5726, 1200, 1200]));
g.push(SP());
g.push(NOTA([[B('Regla de oro: '), R('cada integrante muestra en pantalla lo que dice. En la diapositiva 7 (A) y 12 (B) pueden cambiar a Databricks y a Power BI en vivo para mostrar la solución funcionando.', { size: 20 })]]));
g.push(H2('1.1 Preparación antes de grabar (ambos)'));
g.push(NUM('Encender el cluster interactivo 5 minutos antes y dejar el notebook 04 con resultados ya ejecutados (no esperar en cámara).', 'num'));
g.push(NUM('Abrir las pestañas en orden: portal Azure (grupo de recursos), Databricks Jobs, notebook 04, Power BI, Cost Management.', 'num'));
g.push(NUM('Cerrar correo, WhatsApp y notificaciones; ocultar marcadores del navegador.', 'num'));
g.push(NUM('Verificar que ninguna pestaña muestre claves de acceso del storage, tokens ni correos personales.', 'num'));
g.push(NUM('Grabar en 1080p con OBS Studio, Teams («Grabar») o PowerPoint → Grabar. Micrófono a 15–20 cm.', 'num'));
g.push(NUM('Grabar cada bloque por separado; si hay error, repetir solo ese bloque.', 'num'));
g.push(NUM('Unir en Clipchamp (incluido en Windows) o CapCut; exportar MP4 1080p.', 'num'));

/* Guion por diapositiva */
g.push(H1('2. Guion por diapositiva'));
NOTAS.forEach(o => {
  const [q, t] = META(o);
  const lines = o.notes.split('\n');
  const head = lines[0];
  const extra = head.includes('—') ? head.split('—').slice(1).join('—').trim() : '';
  g.push(H2(`Diapositiva ${o.n} · ${TIT(o)} (${q === 'AMBOS' ? 'ambos' : 'Integrante ' + q}, ${t})`));
  if (extra) g.push(new Paragraph({ spacing: { after: 80 }, children: [R('Acción: ', { bold: true, color: NAR }), R(extra, { italics: true })] }));
  const body = lines.slice(1).filter(x => x.trim());
  g.push(NOTA(body.map(x => [R(x, { size: 21, bold: x.startsWith('→') })]), q === 'B' ? 'FDF2E9' : 'F7F9FC', q === 'B' ? NAR : AZUL));
  g.push(SP());
});

/* Preguntas jurado */
g.push(H1('3. Preguntas probables del jurado'));
g.push(TABLA(['Pregunta', 'Respuesta sugerida', 'Quién'], [
  ['¿Por qué Databricks y no Synapse o Fabric?', 'Delta Lake nativo, Unity Catalog para gobierno y el mismo código corre en cualquier nube; Fabric sería la alternativa si todo el banco estuviera en Microsoft 365.', 'A'],
  ['¿Los datos son reales?', 'Son sintéticos, generados con distribuciones realistas (horarios, canales, montos, ubigeos del INEI); así evitamos exponer datos personales.', 'A'],
  ['¿Cómo escala a 100 M de transacciones?', 'Mismo código: se agregan nodos, se particiona por fecha y se activa Auto Loader para ingesta incremental.', 'A'],
  ['¿Por qué falla DQ012 y qué harían?', 'El umbral es estricto a propósito; se deriva al dueño del dato y se decide si corregir en origen o ajustar el umbral.', 'B'],
  ['¿Cómo se calcula el ahorro AML?', 'Costo unitario de revisión por alertas falsas de las reglas menos eficientes, anualizado sobre el mes observado.', 'B'],
  ['¿El score es un modelo de ML?', 'Es un score por reglas ponderadas y explicable; el siguiente paso es un modelo supervisado usando el feature store.', 'B'],
  ['¿Cuánto costó?', 'Leer el total de Cost Management (sección 6 del manual).', 'B'],
], [2800, 5226, 1000]));

g.push(H1n('4. Checklist final del video'));
[
  'Duración entre 12 y 15 minutos; cada integrante aparece en cámara al menos al inicio de su parte.',
  'Ninguna clave, token ni correo personal visible en pantalla.',
  'Cifras dichas iguales a las del informe (1,992,937 tx; S/ 1.76 MM; 77.84 %; 3.9×).',
  'Audio sin eco; volumen similar entre los dos integrantes.',
  'Transición A → B con la misma pantalla (job en verde).',
  'Video exportado en MP4 1080p y subido antes de ejecutar 99_eliminar_todo.sh.',
].forEach(t => g.push(NUM(t, 'num2')));

(async () => {
  const d1 = new Document({ creator: 'Equipo RiskStream', title: 'Manual de implementación RiskStream v2', styles: estilos, numbering: numeracion,
    features: { updateFields: true }, sections: [seccion('RiskStream — Manual de implementación en Azure v2', m)] });
  const d2 = new Document({ creator: 'Equipo RiskStream', title: 'Guion de video RiskStream', styles: estilos, numbering: numeracion,
    sections: [seccion('RiskStream — Guion de video y plan de división', g)] });
  fs.mkdirSync('/mnt/user-data/outputs', { recursive: true });
  fs.writeFileSync('/mnt/user-data/outputs/Manual_Implementacion_RiskStream_Azure_v2.docx', await Packer.toBuffer(d1));
  fs.writeFileSync('/mnt/user-data/outputs/Guion_Video_RiskStream.docx', await Packer.toBuffer(d2));
  console.log('ok', nFig);
})();
