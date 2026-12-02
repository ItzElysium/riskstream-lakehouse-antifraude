const pptxgen = require('pptxgenjs');
const fs = require('fs');
const EV = '/home/claude/ev/';

const NAVY = '0B1F3A', RED = 'E4572E', TEAL = '1C7293', ICE = 'E8EEF6', INK = '1F2937', MUTED = '5B6576', WHITE = 'FFFFFF', GOLD = 'D99A1E';
const HF = 'Cambria', BF = 'Calibri';

const pres = new pptxgen();
pres.layout = 'LAYOUT_WIDE'; // 13.33 x 7.5
pres.title = 'RiskStream — Trabajo de Fin de Programa';

function size(f) { const b = fs.readFileSync(EV + f); return { w: b.readUInt32BE(16), h: b.readUInt32BE(20) }; }
// fit image into box (x,y,w,h) preserving ratio, centered
function img(s, f, x, y, w, h, opts = {}) {
  const z = size(f); const r = z.w / z.h;
  let iw = w, ih = w / r; if (ih > h) { ih = h; iw = h * r; }
  s.addImage({ path: EV + f, x: x + (w - iw) / 2, y: y + (h - ih) / 2, w: iw, h: ih, ...opts });
  return { x: x + (w - iw) / 2, y: y + (h - ih) / 2, w: iw, h: ih };
}
function T(s, text, o) { s.addText(text, { isTextBox: true, fontFace: BF, color: INK, margin: 0, valign: 'top', ...o }); }
// consistent header: number badge + title + speaker pill
function header(s, n, title, quien, sub) {
  s.background = { color: WHITE };
  s.addShape(pres.shapes.OVAL, { x: 0.55, y: 0.45, w: 0.62, h: 0.62, fill: { color: quien === 'A' ? TEAL : RED } });
  T(s, String(n).padStart(2, '0'), { x: 0.55, y: 0.45, w: 0.62, h: 0.62, fontSize: 15, bold: true, color: WHITE, align: 'center', valign: 'middle' });
  T(s, title, { x: 1.35, y: 0.38, w: 9.6, h: 0.75, fontFace: HF, fontSize: 30, bold: true, color: NAVY, valign: 'middle', fit: 'shrink' });
  if (sub) T(s, sub, { x: 1.35, y: 1.08, w: 10, h: 0.4, fontSize: 14, color: MUTED, italic: true });
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 11.05, y: 0.52, w: 1.75, h: 0.46, rectRadius: 0.23, fill: { color: quien === 'A' ? 'DDEEF3' : 'FBE3DC' } });
  T(s, 'Expone ' + quien, { x: 11.05, y: 0.52, w: 1.75, h: 0.46, fontSize: 12, bold: true, color: quien === 'A' ? TEAL : RED, align: 'center', valign: 'middle' });
  T(s, 'RiskStream · TFP 2026-01 · II PEID UNI', { x: 0.55, y: 7.05, w: 6, h: 0.3, fontSize: 9, color: '9AA3B2' });
}
function card(s, x, y, w, h, fill = ICE) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.12, fill: { color: fill }, line: { color: fill } });
}
function caption(s, t, x, y, w) { T(s, t, { x, y, w, h: 0.3, fontSize: 10, color: MUTED, italic: true }); }

/* 1. Portada */
{
  const s = pres.addSlide(); s.background = { color: NAVY };
  T(s, 'UNIVERSIDAD NACIONAL DE INGENIERÍA · FIEECS', { x: 0.8, y: 0.7, w: 11, h: 0.4, fontSize: 14, color: 'A9B8D0', bold: true, charSpacing: 2 });
  T(s, 'II Programa de Especialización en Ingeniería de Datos · Trabajo de Fin de Programa 2026-01', { x: 0.8, y: 1.1, w: 11.5, h: 0.4, fontSize: 13, color: 'A9B8D0' });
  T(s, 'RiskStream', { x: 0.8, y: 2.2, w: 11, h: 1.2, fontFace: HF, fontSize: 66, bold: true, color: WHITE });
  T(s, 'Lakehouse antifraude y AML en Microsoft Azure', { x: 0.8, y: 3.4, w: 11, h: 0.6, fontSize: 26, color: RED, bold: true });
  T(s, 'Azure Data Lake Gen2 · Azure Databricks · Unity Catalog · Delta Lake · Power BI', { x: 0.8, y: 4.05, w: 11, h: 0.5, fontSize: 16, color: 'CFD8E6' });
  // stat strip
  const st = [['1.99 M', 'transacciones'], ['S/ 3.6 MM', 'fraude + costo AML'], ['3.9×', 'lift del score'], ['~10 min', 'pipeline en Azure']];
  st.forEach((v, i) => {
    const x = 0.8 + i * 3.0;
    T(s, v[0], { x, y: 5.1, w: 2.8, h: 0.6, fontSize: 28, bold: true, color: WHITE, fontFace: HF });
    T(s, v[1], { x, y: 5.7, w: 2.8, h: 0.35, fontSize: 13, color: 'A9B8D0' });
  });
  T(s, 'Integrante A: Apellido1, Nombres   ·   Integrante B: Apellido2, Nombres   ·   Lima, septiembre de 2026', { x: 0.8, y: 6.65, w: 11.8, h: 0.35, fontSize: 12, color: 'A9B8D0' });
  s.addNotes('EXPONE A (0:30)\n«Hola, somos el equipo de RiskStream, trabajo de fin del Programa de Especialización en Ingeniería de Datos de la UNI. Construimos en Azure un lakehouse que integra transacciones, clientes y alertas de lavado de activos para reducir el fraude y el costo del sistema AML. En los próximos 15 minutos les mostramos el problema, cómo construimos la plataforma y qué decisiones de negocio permite tomar.»');
}

/* 2. Problema */
{
  const s = pres.addSlide(); header(s, 2, 'El problema: el fraude cuesta por dos lados', 'A', 'Línea base medida sobre 18 meses de operación de una fintech de pagos peruana');
  const k = [['S/ 1.76 MM', 'pérdida por fraude', '12 393 casos confirmados · 53.5 pb del monto', RED],
             ['S/ 1.86 MM', 'costo de investigar alertas AML', '25 000 alertas revisadas por analistas', NAVY],
             ['77.8 %', 'de alertas AML son falsos positivos', 'S/ 330 820 gastados en ruido', GOLD],
             ['38 días', 'latencia media de detección', 'el fraude se detecta por reclamo o contracargo', TEAL]];
  k.forEach((v, i) => {
    const x = 0.6 + i * 3.08, y = 1.85;
    card(s, x, y, 2.88, 3.2);
    s.addShape(pres.shapes.OVAL, { x: x + 0.3, y: y + 0.3, w: 0.36, h: 0.36, fill: { color: v[3] } });
    T(s, v[0], { x: x + 0.3, y: y + 0.85, w: 2.5, h: 0.8, fontFace: HF, fontSize: 32, bold: true, color: v[3] });
    T(s, v[1], { x: x + 0.3, y: y + 1.7, w: 2.4, h: 0.6, fontSize: 15, bold: true });
    T(s, v[2], { x: x + 0.3, y: y + 2.35, w: 2.4, h: 0.7, fontSize: 12, color: MUTED });
  });
  T(s, [{ text: 'Causa raíz de ingeniería de datos: ', options: { bold: true, color: NAVY } },
        { text: 'la señal existe pero está repartida en seis sistemas que no conversan. El motor antifraude ve la transacción, no ve que el mismo celular opera 14 cuentas.' }],
    { x: 0.6, y: 5.45, w: 12.1, h: 0.9, fontSize: 16 });
  s.addNotes('EXPONE A (0:50)\n«El fraude y el lavado de activos cuestan dinero por dos lados. Uno es la pérdida directa: 1.76 millones de soles en 12 mil casos. El otro es el costo de revisar alertas AML: 1.86 millones, y el 78 % de esas alertas son falsas.\nPero el dato más grave es que el fraude se detecta en promedio 38 días después, cuando el cliente reclama.\nLa causa no es falta de datos: es que están repartidos en seis sistemas que no se integran. Ese es el problema de ingeniería de datos que resolvemos.»');
}

/* 3. Objetivos */
{
  const s = pres.addSlide(); header(s, 3, 'Objetivos del proyecto', 'A');
  card(s, 0.6, 1.5, 5.9, 4.9, 'FBE3DC');
  T(s, 'Objetivo de negocio', { x: 0.95, y: 1.75, w: 5.3, h: 0.5, fontFace: HF, fontSize: 22, bold: true, color: RED });
  T(s, 'Reducir la pérdida por fraude y el costo de investigación AML sin aumentar la fricción al cliente legítimo.', { x: 0.95, y: 2.35, w: 5.3, h: 1.2, fontSize: 17 });
  T(s, [{ text: 'Indicador rector', options: { bold: true, breakLine: true } }, { text: 'fraude interceptado vs. % de transacciones legítimas con fricción' }], { x: 0.95, y: 3.8, w: 5.3, h: 1.0, fontSize: 14, color: MUTED });
  card(s, 6.85, 1.5, 5.9, 4.9, 'DDEEF3');
  T(s, 'Objetivo de ingeniería de datos', { x: 7.2, y: 1.75, w: 5.3, h: 0.5, fontFace: HF, fontSize: 22, bold: true, color: TEAL });
  T(s, [
    { text: 'Integrar 6 fuentes heterogéneas (CSV, Parquet, JSON) en un modelo dimensional', options: { bullet: true, breakLine: true } },
    { text: 'Calidad automatizada sobre las 6 dimensiones DAMA', options: { bullet: true, breakLine: true } },
    { text: 'Historizar el riesgo del cliente con SCD tipo 2', options: { bullet: true, breakLine: true } },
    { text: '24 variables de comportamiento con Spark, sin fuga de futuro', options: { bullet: true, breakLine: true } },
    { text: 'Gobierno: catálogo, PII, linaje y retención (Ley 29733, SBS 2660-2015)', options: { bullet: true } },
  ], { x: 7.2, y: 2.35, w: 5.3, h: 3.8, fontSize: 15, paraSpaceAfter: 8 });
  s.addNotes('EXPONE A (0:30)\n«Tenemos dos objetivos. De negocio: reducir pérdida y costo AML sin castigar al cliente bueno; se puede bajar el fraude a cero bloqueando todo, y quebrar en el intento.\nDe ingeniería de datos: integrar seis fuentes, garantizar calidad y trazabilidad conforme a la Ley 29733 y a la SBS, e industrializar variables de comportamiento con tecnología Big Data.»');
}

/* 4. Datos */
{
  const s = pres.addSlide(); header(s, 4, 'Conjunto de datos: 6 fuentes, 307 MB', 'A', 'Generador sintético calibrado con fuentes públicas (PaySim/Kaggle, INEI, ISO 18245, SBS) · semilla fija, reproducible');
  const f = [['CRM + log CDC', 'CSV', '60 720 clientes'], ['Core bancario', 'CSV', '81 000 cuentas'], ['Switch transaccional', 'Parquet particionado', '2 008 035 tx'],
             ['App móvil', 'JSON Lines anidado', '400 000 eventos'], ['Sistema AML', 'CSV', '25 000 alertas'], ['Disputas', 'CSV', '12 437 etiquetas']];
  f.forEach((v, i) => {
    const x = 0.6 + (i % 3) * 2.62, y = 1.75 + Math.floor(i / 3) * 1.75;
    card(s, x, y, 2.45, 1.55);
    T(s, v[0], { x: x + 0.2, y: y + 0.15, w: 2.1, h: 0.4, fontSize: 15, bold: true, color: NAVY });
    T(s, v[1], { x: x + 0.2, y: y + 0.55, w: 2.1, h: 0.35, fontSize: 12, color: TEAL });
    T(s, v[2], { x: x + 0.2, y: y + 0.95, w: 2.1, h: 0.4, fontSize: 16, bold: true });
  });
  card(s, 8.65, 1.75, 4.1, 3.3, 'FBE3DC');
  T(s, '¿Por qué sintético?', { x: 8.9, y: 1.95, w: 3.7, h: 0.45, fontFace: HF, fontSize: 18, bold: true, color: RED });
  T(s, [
    { text: 'Secreto bancario (Ley 26702) y Ley 29733 impiden datos reales', options: { bullet: true, breakLine: true } },
    { text: 'Ningún dataset de Kaggle trae clientes + dispositivo + AML', options: { bullet: true, breakLine: true } },
    { text: '12 defectos de calidad inyectados a tasa conocida', options: { bullet: true, breakLine: true } },
    { text: 'Solo el 72 % del fraude llega a disputa (retardo de etiqueta)', options: { bullet: true } },
  ], { x: 8.9, y: 2.45, w: 3.7, h: 2.5, fontSize: 13, paraSpaceAfter: 6 });
  T(s, [{ text: 'Clave: ', options: { bold: true, color: NAVY } }, { text: 'como sabemos cuántos defectos inyectamos, el control de calidad se puede verificar y no solo declarar.' }], { x: 0.6, y: 5.45, w: 12.1, h: 0.6, fontSize: 15 });
  s.addNotes('EXPONE A (0:45)\n«Los datos bancarios reales están protegidos por secreto bancario, y ningún dataset público de Kaggle trae a la vez clientes, dispositivos y alertas AML. Por eso construimos un generador sintético calibrado con fuentes oficiales: ubigeo del INEI, códigos de comercio ISO y tipo de cambio de la SBS, con semilla fija para que sea reproducible.\nSon seis fuentes en tres formatos. Y lo más importante: inyectamos a propósito doce tipos de defectos con tasas conocidas, para poder demostrar que el control de calidad los encuentra.»');
}

/* 5. Arquitectura */
{
  const s = pres.addSlide(); header(s, 5, 'Arquitectura implementada en Azure', 'A', 'Lakehouse medallón · región centralus · todo desplegado con Bicep');
  img(s, 'fig_arq_v2.png', 0.6, 1.5, 8.6, 5.35);
  const d = [['Unity Catalog', 'permisos por capa, linaje y auditoría'], ['Sin claves', 'identidad administrada + Key Vault'], ['1 nodo D4s_v3', 'cuota de estudiante; 2 M filas en ~10 min'], ['Power BI al lago', 'CSV en gold, sin servidor encendido']];
  d.forEach((v, i) => {
    const y = 1.6 + i * 1.3;
    s.addShape(pres.shapes.OVAL, { x: 9.5, y: y + 0.08, w: 0.4, h: 0.4, fill: { color: TEAL } });
    T(s, String(i + 1), { x: 9.5, y: y + 0.08, w: 0.4, h: 0.4, fontSize: 13, bold: true, color: WHITE, align: 'center', valign: 'middle' });
    T(s, v[0], { x: 10.05, y, w: 2.8, h: 0.4, fontSize: 16, bold: true, color: NAVY });
    T(s, v[1], { x: 10.05, y: y + 0.42, w: 2.8, h: 0.65, fontSize: 12.5, color: MUTED });
  });
  s.addNotes('EXPONE A (1:20)\n«Esta es la arquitectura real desplegada. Los archivos crudos llegan al contenedor bronze de un Data Lake Gen2, tal como salen de los sistemas fuente. Databricks los procesa en capas Delta: silver limpia, valida y protege los datos personales, y gold expone el modelo estrella, el score y los indicadores.\nTomamos cuatro decisiones. Unity Catalog para gobierno: permisos por capa y linaje, algo que la SBS exige. Acceso sin claves: una identidad administrada y Key Vault para los secretos. Un solo nodo de 4 vCPU, porque es la cuota de la suscripción de estudiante, y aun así procesa dos millones de filas en diez minutos. Y Power BI lee directamente del lago, así no pagamos un servidor encendido.»');
}

/* 6. Despliegue IaC */
{
  const s = pres.addSlide(); header(s, 6, 'Despliegue automatizado con IaC', 'A', 'Cinco scripts desde Azure Cloud Shell · ~20 minutos de cero a pipeline');
  const st = [['00', 'Preparar', 'CLI, regiones permitidas, cuota'], ['01', 'Infraestructura', 'Bicep: lago, Key Vault, Databricks'], ['02', 'Datos + UC', 'carga, credencial, external locations'], ['03', 'Job', '4 tareas, clúster de un nodo'], ['04', 'Ejecutar', 'lanza el pipeline']];
  st.forEach((v, i) => {
    const y = 1.65 + i * 0.98;
    s.addShape(pres.shapes.OVAL, { x: 0.6, y, w: 0.72, h: 0.72, fill: { color: i === 1 ? RED : NAVY } });
    T(s, v[0], { x: 0.6, y, w: 0.72, h: 0.72, fontSize: 15, bold: true, color: WHITE, align: 'center', valign: 'middle' });
    T(s, v[1], { x: 1.5, y: y + 0.02, w: 3.6, h: 0.38, fontSize: 16, bold: true, color: NAVY });
    T(s, v[2], { x: 1.5, y: y + 0.38, w: 3.6, h: 0.35, fontSize: 12.5, color: MUTED });
  });
  T(s, [{ text: '99_eliminar_todo.sh ', options: { bold: true, color: RED } }, { text: 'borra todo con un comando: el crédito deja de consumirse.' }], { x: 0.6, y: 6.55, w: 5, h: 0.4, fontSize: 12.5 });
  const b = img(s, 'e04_carga_uc.png', 5.7, 1.55, 7.0, 5.2);
  caption(s, 'Evidencia: salida real de los scripts 02, 03 y 04 en Cloud Shell', b.x, b.y + b.h + 0.05, b.w);
  s.addNotes('EXPONE A (1:15)\n«Todo el despliegue es código. El script 00 valida el entorno: de hecho detectó que la región que habíamos elegido no estaba permitida en nuestra suscripción y nos sugirió las válidas.\nEl 01 ejecuta un archivo Bicep que crea el lago, Key Vault, Databricks, la identidad administrada y un presupuesto con alertas. El 02 genera los datos, configura Unity Catalog y sube los notebooks; el 03 crea el job y el 04 lo lanza.\nA la derecha ven la salida real. Y al terminar, un solo script elimina todo para no seguir consumiendo crédito.»');
}

/* 7. Pipeline */
{
  const s = pres.addSlide(); header(s, 7, 'Pipeline medallón en Azure Databricks', 'A', 'Job riskstream: 4 tareas encadenadas · Delta Lake · Unity Catalog');
  const b = img(s, 'e07_pipeline_ok.png', 0.6, 1.55, 12.1, 3.6);
  caption(s, 'Evidencia: las cuatro tareas completadas (≈10 min)', b.x, b.y + b.h + 0.05, 6);
  const t = [['1', 'bronze → silver', 'deduplicación, tipado, PII tokenizada, reglas de calidad', 'B45309'], ['2', 'silver → gold', 'estrella y SCD2 con MERGE', '6B7280'], ['3', 'feature store', '24 variables Spark + score de riesgo', GOLD], ['4', 'gobierno y KPIs', 'catálogo, linaje, KPIs y publicación Power BI', TEAL]];
  t.forEach((v, i) => {
    const x = 0.6 + i * 3.08, y = 5.6;
    card(s, x, y, 2.9, 1.3);
    s.addShape(pres.shapes.OVAL, { x: x + 0.2, y: y + 0.2, w: 0.42, h: 0.42, fill: { color: v[3] } });
    T(s, v[0], { x: x + 0.2, y: y + 0.2, w: 0.42, h: 0.42, fontSize: 13, bold: true, color: WHITE, align: 'center', valign: 'middle' });
    T(s, v[1], { x: x + 0.75, y: y + 0.2, w: 2.05, h: 0.42, fontSize: 14, bold: true, color: NAVY, valign: 'middle' });
    T(s, v[2], { x: x + 0.2, y: y + 0.72, w: 2.6, h: 0.5, fontSize: 11.5, color: MUTED });
  });
  s.addNotes('EXPONE A (1:00) — puede mostrarse en vivo en Databricks → Jobs & Pipelines → riskstream\n«Este es el job en Databricks: cuatro tareas encadenadas. La primera lee los archivos crudos de bronze y los limpia, deduplica y tokeniza en silver; la segunda construye en gold el modelo estrella y la historia de clientes; la tercera calcula las 24 variables de comportamiento y el score; y la cuarta registra catálogo y linaje, calcula los indicadores y publica para Power BI.\nLas cuatro terminaron en verde en unos diez minutos. En el camino tuvimos incidentes reales que documentamos, como una tarea que quedó detenida 31 minutos por una optimización mal aplicada.\nCon la plataforma construida, mi compañero les mostrará por qué pueden confiar en estos datos y qué decisiones habilitan.»\n\n→ TRANSICIÓN: dejar esta diapositiva en pantalla; B empieza en la siguiente.');
}

/* 8. Modelo + SCD2 */
{
  const s = pres.addSlide(); header(s, 8, 'Modelo dimensional e historia del cliente', 'B', 'Esquema estrella Kimball · SCD tipo 2 con MERGE en Delta Lake');
  const b1 = img(s, 'fig03_modelo_estrella_c.png', 0.6, 1.55, 6.6, 3.6);
  caption(s, '2 hechos · 9 dimensiones · agregado mensual · feature store', b1.x, b1.y + b1.h + 0.05, 6.5);
  card(s, 7.5, 1.55, 5.25, 3.9, 'FBE3DC');
  T(s, 'SCD tipo 2: no se sobrescribe la historia', { x: 7.75, y: 1.75, w: 4.8, h: 0.45, fontSize: 16, bold: true, color: RED });
  T(s, [
    { text: '7 007 cambios de segmento o riesgo historizados', options: { bullet: true, breakLine: true } },
    { text: 'Cada transacción se une a la versión vigente en su fecha', options: { bullet: true, breakLine: true } },
    { text: 'Evita el sesgo retrospectivo que infla cualquier modelo', options: { bullet: true } },
  ], { x: 7.75, y: 2.25, w: 4.8, h: 1.5, fontSize: 13, paraSpaceAfter: 5 });
  img(s, 's_scd2.png', 7.7, 3.8, 4.85, 1.55);
  T(s, [{ text: 'Evidencia: ', options: { bold: true, color: NAVY } }, { text: 'el cliente 100884 pasa de MASIVO a EMERGENTE el 2025-09-08 y conserva ambas versiones con sus fechas de vigencia.' }], { x: 0.6, y: 5.7, w: 12.1, h: 0.7, fontSize: 14 });
  s.addNotes('EXPONE B (1:00)\n«Gracias. En gold modelamos un esquema estrella: la tabla de hechos de transacciones al centro, con dimensiones de cliente, tiempo, canal, comercio, geografía y dispositivo.\nLa dimensión de cliente es de cambio lento tipo 2: si un cliente cambia de segmento no sobrescribimos, creamos una nueva versión con fechas. Aquí el cliente 100884 pasó de MASIVO a EMERGENTE el 8 de septiembre y conservamos las dos versiones. Registramos más de siete mil cambios.\n¿Por qué importa? Porque cada transacción se une al perfil que el cliente tenía ese día, no al de hoy; de lo contrario cualquier modelo parecería mejor de lo que es.»');
}

/* 9. Calidad */
{
  const s = pres.addSlide(); header(s, 9, 'Calidad de datos: una compuerta, no un reporte', 'B', 'Reglas declarativas sobre las 6 dimensiones DAMA-DMBOK');
  const b = img(s, 's_calidad.png', 0.6, 1.55, 5.6, 5.0);
  caption(s, 'Evidencia: gov.resultados_calidad en Databricks', b.x, b.y + b.h + 0.05, 5);
  T(s, '12 / 13', { x: 6.7, y: 1.6, w: 3, h: 1.0, fontFace: HF, fontSize: 54, bold: true, color: TEAL });
  T(s, 'reglas superan su umbral', { x: 6.7, y: 2.6, w: 3, h: 0.4, fontSize: 15, color: MUTED });
  T(s, '99.30 %', { x: 9.8, y: 1.6, w: 3, h: 1.0, fontFace: HF, fontSize: 54, bold: true, color: RED });
  T(s, 'DQ012 integridad (umbral 99.5 %)', { x: 9.8, y: 2.6, w: 3, h: 0.4, fontSize: 15, color: MUTED });
  card(s, 6.7, 3.4, 6.05, 3.0);
  T(s, [
    { text: 'Detecta los defectos inyectados: 720 duplicados, 568 cuentas huérfanas, 11 943 eventos con esquema incompleto', options: { bullet: true, breakLine: true } },
    { text: 'Acción por severidad: rechazar, cuarentena, corregir o alertar', options: { bullet: true, breakLine: true } },
    { text: 'La regla que falla no se oculta: queda registrada para que el dueño del dato decida', options: { bullet: true } },
  ], { x: 6.95, y: 3.6, w: 5.6, h: 2.7, fontSize: 14, paraSpaceAfter: 8 });
  s.addNotes('EXPONE B (0:50)\n«Un dato que no es confiable no sirve para decidir. El pipeline evalúa reglas de calidad sobre las seis dimensiones DAMA y guarda el resultado en cada carga.\nDoce de trece reglas pasan. Una, la DQ012 de integridad referencial, queda en 99.3 % frente a un umbral de 99.5 %, por las cuentas huérfanas que inyectamos. No la ocultamos: la compuerta la detecta y la reporta, que es exactamente lo que debe hacer.»');
}

/* 10. Gobierno */
{
  const s = pres.addSlide(); header(s, 10, 'Gobierno y protección de datos personales', 'B', 'DAMA-DMBOK · Ley 29733 · Resolución SBS 2660-2015');
  const b = img(s, 'fig07_gobierno_pii_c.png', 0.6, 1.55, 7.4, 3.4);
  const b2 = img(s, 's_pii.png', 0.6, 5.05, 4.4, 1.85);
  caption(s, 'Evidencia: silver.clientes', b2.x + b2.w + 0.15, 6.5, 2.8);
  const g = [['Seudonimización en la frontera', 'SHA-256 + sal en Key Vault; la PII nunca llega a gold'], ['Unity Catalog', 'permisos por external location, linaje y auditoría'], ['RACI + comité mensual', 'propietario, custodio, oficina de gobierno'], ['Retención por norma', '120 meses tx/AML · 24 meses geolocalización'], ['Score explicable', 'art. 22 Ley 29733: toda decisión se puede justificar']];
  g.forEach((v, i) => {
    const y = 1.6 + i * 1.02;
    s.addShape(pres.shapes.OVAL, { x: 8.35, y: y + 0.05, w: 0.36, h: 0.36, fill: { color: RED } });
    T(s, v[0], { x: 8.85, y, w: 3.9, h: 0.38, fontSize: 14.5, bold: true, color: NAVY });
    T(s, v[1], { x: 8.85, y: y + 0.38, w: 3.9, h: 0.55, fontSize: 12, color: MUTED });
  });
  s.addNotes('EXPONE B (1:10)\n«El gobierno es el núcleo del proyecto, no un anexo: en banca un dato mal gobernado produce una sanción.\nLa decisión más importante es que los datos personales se seudonimizan al entrar a silver: el documento se reemplaza por un token SHA-256 con una sal que vive en Key Vault, y solo quedan los cuatro últimos dígitos. Los analistas trabajan sin ver datos sensibles.\nAdemás, Unity Catalog controla permisos por capa y registra el linaje, definimos una matriz RACI con comité mensual, políticas de retención según la norma y un score explicable, porque la Ley 29733 da derecho a impugnar decisiones automatizadas.»');
}

/* 11. Score */
{
  const s = pres.addSlide(); header(s, 11, 'Score de riesgo: revisar donde está el fraude', 'B', 'Reglas ponderadas sobre 24 variables de comportamiento calculadas con Spark');
  s.addChart(pres.charts.BAR, [{ name: 'Tasa de fraude (%)', labels: ['BAJO', 'MEDIO', 'ALTO', 'CRÍTICO'], values: [0.502, 0.963, 2.139, 3.389] }], {
    x: 0.6, y: 1.6, w: 7.2, h: 5.0, barDir: 'col', chartColors: ['9AA3B2', 'D99A1E', 'E98B6D', RED], varyColors: true,
    showValue: true, dataLabelPosition: 'outEnd', dataLabelFormatCode: '0.00"%"', dataLabelFontSize: 14, dataLabelColor: INK,
    showTitle: true, title: 'Tasa de fraude por banda de riesgo (%)', titleFontSize: 14, titleColor: NAVY,
    catAxisLabelColor: INK, catAxisLabelFontSize: 13, valAxisHidden: true, valGridLine: { style: 'none' }, catGridLine: { style: 'none' }, showLegend: false, barGapWidthPct: 60,
  });
  T(s, '3.9×', { x: 8.3, y: 1.7, w: 4.4, h: 1.2, fontFace: HF, fontSize: 72, bold: true, color: RED });
  T(s, 'más fraude que una revisión aleatoria del mismo volumen', { x: 8.3, y: 2.9, w: 4.4, h: 0.7, fontSize: 15, color: MUTED });
  card(s, 8.3, 3.85, 4.45, 2.75);
  T(s, [
    { text: 'Fricción solo al 3 % de las transacciones (ALTO + CRÍTICO)', options: { bullet: true, breakLine: true } },
    { text: 'CRÍTICO: 6.7× la tasa de la banda BAJO', options: { bullet: true, breakLine: true } },
    { text: 'Ventanas de 1 h a 30 días que excluyen la transacción evaluada: sin fuga de futuro', options: { bullet: true } },
  ], { x: 8.55, y: 4.05, w: 4.0, h: 2.4, fontSize: 13.5, paraSpaceAfter: 8 });
  s.addNotes('EXPONE B (0:50)\n«Con Spark calculamos 24 variables de comportamiento por transacción: velocidad, desviación del monto, distancia geográfica, dispositivo compartido. Todas las ventanas excluyen la transacción que se evalúa, para no usar información que en producción no existe.\nSobre ellas, un score por reglas clasifica en cuatro bandas. La banda crítica tiene 3.4 % de fraude, casi siete veces la banda baja. Aplicando fricción solo al 3 % de las transacciones capturamos 3.9 veces más fraude que revisando al azar. Y es explicable: ante un reclamo sabemos exactamente qué factores sumaron puntos.»');
}

/* 12. Power BI */
{
  const s = pres.addSlide(); header(s, 12, 'Tablero en Power BI para el comité de riesgos', 'B', 'Power BI Desktop conectado a ADLS Gen2 · función M fnLeer · medidas DAX');
  const b = img(s, 'e15_dashboard.png', 0.6, 1.5, 12.1, 5.45, { shadow: { type: 'outer', color: '000000', opacity: 0.18, blur: 6, offset: 2, angle: 90 } });
  s.addNotes('EXPONE B (1:30) — idealmente cambiar a Power BI Desktop en vivo y pasar el cursor por los visuales\n«Este es el tablero para el comité de riesgos. Arriba, los indicadores: dos millones de transacciones, 12 mil fraudes, 1.76 millones de pérdida y 78 % de falsos positivos AML.\nLa línea muestra que la pérdida mensual casi se duplicó en 18 meses. La matriz cruza canal y franja horaria: la celda más roja es WEB de madrugada, con 2.27 %, el doble que cualquier otra; ahí conviene exigir segundo factor.\nAbajo, el costo AML por regla: cripto de alto riesgo y estructuración son las más caras y las primeras a recalibrar. Luego la tasa por departamento, con Puno y Cajamarca arriba, y la lista de dispositivos operados por hasta 15 titulares: presuntas redes de mulas para investigar hoy.»');
}

/* 13. Impacto */
{
  const s = pres.addSlide(); header(s, 13, 'Del dato a la decisión: impacto de negocio', 'B');
  const r = [['WEB de madrugada: 2.27 % de fraude', 'Segundo factor obligatorio entre 00:00 y 06:00 en canal WEB', RED],
             ['77.8 % de alertas AML son ruido', 'Recalibrar R07 (cripto) y R01 (estructuración) primero', GOLD],
             ['85 dispositivos con más de 3 titulares', 'Investigación prioritaria y reporte a la UIF', NAVY],
             ['Banda CRÍTICO: 3.4 % de fraude', 'Revisión manual diferenciada (< 1 % del volumen)', TEAL]];
  T(s, 'Hallazgo', { x: 0.9, y: 1.4, w: 5, h: 0.35, fontSize: 13, bold: true, color: MUTED });
  T(s, 'Decisión', { x: 6.35, y: 1.4, w: 5, h: 0.35, fontSize: 13, bold: true, color: MUTED });
  r.forEach((v, i) => {
    const y = 1.85 + i * 0.95;
    card(s, 0.6, y, 12.15, 0.8);
    s.addShape(pres.shapes.OVAL, { x: 0.8, y: y + 0.22, w: 0.36, h: 0.36, fill: { color: v[2] } });
    T(s, v[0], { x: 1.35, y, w: 4.8, h: 0.8, fontSize: 15, bold: true, color: NAVY, valign: 'middle' });
    T(s, '→  ' + v[1], { x: 6.35, y, w: 6.2, h: 0.8, fontSize: 15, valign: 'middle' });
  });
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.6, y: 5.8, w: 12.15, h: 1.05, rectRadius: 0.12, fill: { color: NAVY } });
  T(s, [{ text: 'S/ 187 653 ', options: { fontSize: 30, bold: true, color: WHITE, fontFace: HF } }, { text: '  ahorro anualizado estimado (escenario conservador: 60 % de la pérdida marcada interceptada y 35 % menos costo de falsos positivos)', options: { fontSize: 14, color: 'CFD8E6' } }],
    { x: 0.95, y: 5.8, w: 11.6, h: 1.05, valign: 'middle' });
  s.addNotes('EXPONE B (0:45)\n«Cada visual se traduce en una decisión. Segundo factor en WEB de madrugada. Recalibrar primero las reglas AML de cripto y estructuración. Investigar los 85 dispositivos compartidos. Y revisión manual solo para la banda crítica, que es menos del 1 % del volumen.\nEn un escenario conservador, esto representa un ahorro de unos 188 mil soles al año, sin comprar tecnología nueva: solo usando mejor el dato que ya se tenía.»');
}

/* 14. Lecciones */
{
  const s = pres.addSlide(); header(s, 14, 'Lecciones aprendidas en la nube', 'B', 'El reto no fue el código: fueron cuotas, regiones e identidades');
  const l = [['Región no permitida', 'eastus2 bloqueada por política', 'El script 00 valida regiones y cuota antes de gastar'],
             ['SkuNotAvailable', 'sin capacidad para la máquina elegida', 'Redespliegue en centralus con D4s_v3'],
             ['Tarea detenida 31 min', 'optimización range_join con fecha 9999-12-31', 'Se retiró; ejecución en 10 min'],
             ['MERGE SCD2 vacío', 'caché invalidada al cambiar la tabla', 'Tabla Delta de staging antes del MERGE']];
  l.forEach((v, i) => {
    const x = 0.6 + (i % 2) * 6.15, y = 1.7 + Math.floor(i / 2) * 2.35;
    card(s, x, y, 5.95, 2.15);
    T(s, v[0], { x: x + 0.3, y: y + 0.2, w: 5.4, h: 0.45, fontSize: 18, bold: true, color: RED });
    T(s, [{ text: 'Causa: ', options: { bold: true } }, { text: v[1] }], { x: x + 0.3, y: y + 0.75, w: 5.4, h: 0.5, fontSize: 13.5 });
    T(s, [{ text: 'Solución: ', options: { bold: true, color: TEAL } }, { text: v[2] }], { x: x + 0.3, y: y + 1.3, w: 5.4, h: 0.6, fontSize: 13.5 });
  });
  s.addNotes('EXPONE B (0:40)\n«La principal lección: en la nube el reto no fue el código, sino la plataforma. Nuestra región inicial no estaba permitida, la primera máquina no tenía capacidad disponible, una optimización mal aplicada detuvo una tarea 31 minutos y la historización falló por la caché de Spark. Cada incidente está documentado con su causa y su solución, y los scripts ahora validan esas condiciones antes de consumir crédito. Todo el proyecto se ejecutó dentro del crédito de estudiante, con clústeres que se apagan solos y presupuesto con alertas.»');
}

/* 15. Conclusiones */
{
  const s = pres.addSlide(); header(s, 15, 'Conclusiones y recomendaciones', 'B');
  T(s, 'Conclusiones', { x: 0.6, y: 1.4, w: 6, h: 0.5, fontFace: HF, fontSize: 22, bold: true, color: NAVY });
  T(s, [
    { text: 'Integrar fuentes revela señales que ninguna tiene sola: redes de mulas por dispositivo', options: { bullet: true, breakLine: true } },
    { text: 'SCD2 + unión temporal y ventanas sin fuga son decisiones de una línea con impacto decisivo', options: { bullet: true, breakLine: true } },
    { text: 'La PII seudonimizada en la frontera hace del cumplimiento una propiedad de la arquitectura', options: { bullet: true, breakLine: true } },
    { text: 'La misma solución corre local y en Azure: portable y replicable con IaC', options: { bullet: true } },
  ], { x: 0.6, y: 2.0, w: 5.9, h: 4.4, fontSize: 15, paraSpaceAfter: 10 });
  card(s, 6.85, 1.4, 5.9, 5.3, 'DDEEF3');
  T(s, 'Próximos pasos', { x: 7.15, y: 1.6, w: 5.3, h: 0.5, fontFace: HF, fontSize: 22, bold: true, color: TEAL });
  const n = [['Modelo ML con MLflow', 'gradient boosting sobre la feature store para superar el 3.9×'], ['Streaming real', 'Auto Loader / Kafka con latencia < 3 s'], ['CI/CD', 'Databricks Asset Bundles + GitHub Actions'], ['Producto replicable', 'plantilla para cooperativas y cajas municipales']];
  n.forEach((v, i) => {
    const y = 2.25 + i * 1.08;
    s.addShape(pres.shapes.OVAL, { x: 7.15, y: y + 0.05, w: 0.38, h: 0.38, fill: { color: TEAL } });
    T(s, String(i + 1), { x: 7.15, y: y + 0.05, w: 0.38, h: 0.38, fontSize: 12, bold: true, color: WHITE, align: 'center', valign: 'middle' });
    T(s, v[0], { x: 7.7, y, w: 4.8, h: 0.4, fontSize: 15, bold: true, color: NAVY });
    T(s, v[1], { x: 7.7, y: y + 0.4, w: 4.8, h: 0.5, fontSize: 12.5, color: MUTED });
  });
  s.addNotes('EXPONE B (0:40)\n«Concluimos que integrar fuentes revela señales que ninguna tiene por separado; que decisiones técnicas pequeñas, como la historización o excluir la fila actual de las ventanas, determinan si un resultado es válido; y que proteger los datos personales desde la arquitectura convierte el cumplimiento en algo estructural.\nComo siguientes pasos proponemos un modelo de machine learning con MLflow, streaming real, CI/CD, y convertir la plataforma en un producto replicable para cooperativas y cajas municipales.»');
}

/* 16. Cierre */
{
  const s = pres.addSlide(); s.background = { color: NAVY };
  T(s, 'Gracias', { x: 0.8, y: 2.2, w: 11, h: 1.2, fontFace: HF, fontSize: 60, bold: true, color: WHITE });
  T(s, 'RiskStream: del dato fragmentado a decisiones de riesgo gobernadas', { x: 0.8, y: 3.45, w: 11.5, h: 0.6, fontSize: 22, color: RED, bold: true });
  T(s, 'Informe, código, notebooks, infraestructura Bicep, tablero Power BI y evidencias en TFP_APELLIDO1_APELLIDO2.zip', { x: 0.8, y: 4.3, w: 11.5, h: 0.5, fontSize: 15, color: 'CFD8E6' });
  T(s, 'Integrante A: Apellido1, Nombres   ·   Integrante B: Apellido2, Nombres', { x: 0.8, y: 6.5, w: 11.5, h: 0.4, fontSize: 13, color: 'A9B8D0' });
  s.addNotes('AMBOS (0:10)\n«Muchas gracias.» (Cada integrante se despide en cámara.)');
}

pres.writeFile({ fileName: '/mnt/user-data/outputs/Presentacion_RiskStream.pptx' }).then(() => console.log('ok'));
