"""
Genera los diagramas tecnicos del proyecto RiskStream en PNG (200 dpi),
listos para insertarse en el informe y en la presentacion.
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Rectangle
import matplotlib.patheffects as pe

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "figuras")
os.makedirs(OUT, exist_ok=True)

AZUL = "#1F3864"
AZUL2 = "#2E5496"
AZUL3 = "#8FAADC"
NARANJA = "#C55A11"
VERDE = "#2E7D32"
ROJO = "#B00020"
GRIS = "#5A5A5A"
GRISC = "#F2F2F2"
BRONZE = "#B87333"
SILVER = "#9AA5B1"
GOLD = "#D4A017"

plt.rcParams["font.family"] = "DejaVu Sans"


def caja(ax, x, y, w, h, texto, fc="white", ec=AZUL, tc="black", fs=8.5, bold=False, lw=1.4, alpha=1.0):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.012,rounding_size=0.02",
                                fc=fc, ec=ec, lw=lw, alpha=alpha, zorder=2))
    ax.text(x + w / 2, y + h / 2, texto, ha="center", va="center", fontsize=fs,
            color=tc, fontweight="bold" if bold else "normal", zorder=3, linespacing=1.45)


def flecha(ax, p1, p2, color=AZUL2, lw=1.6, estilo="-|>", curva=0.0, ls="-"):
    ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle=estilo, mutation_scale=13,
                                 color=color, lw=lw, linestyle=ls, zorder=1,
                                 connectionstyle=f"arc3,rad={curva}"))


def lienzo(w=13, h=7.2, titulo=None, sub=None):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(0, 100); ax.set_ylim(0, 100); ax.axis("off")
    if titulo:
        ax.text(50, 97, titulo, ha="center", va="top", fontsize=15, fontweight="bold", color=AZUL)
    if sub:
        ax.text(50, 92.5, sub, ha="center", va="top", fontsize=9.5, color=GRIS, style="italic")
    return fig, ax


def guardar(fig, nombre):
    fig.savefig(os.path.join(OUT, nombre), dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("  ->", nombre)


# ===========================================================================
# FIG 01 — Arquitectura general (medallón + Lambda)
# ===========================================================================
fig, ax = lienzo(titulo="Figura 1. Arquitectura lógica del lakehouse RiskStream",
                 sub="Capas medallón con rama batch y rama de flujo (patrón Lambda)")

ax.add_patch(Rectangle((2, 18), 22, 66, fc="#FAFAFA", ec="#DDDDDD", lw=1))
ax.text(13, 86, "FUENTES OPERACIONALES", ha="center", fontsize=9, fontweight="bold", color=GRIS)
fuentes = [("CRM Salesforce\nCSV + log CDC", 76), ("Core bancario T24\nCSV", 66),
           ("Switch transaccional\nPARQUET particionado", 56), ("App móvil\nJSON Lines", 46),
           ("AML legado\nCSV", 36), ("Disputas / chargebacks\nCSV", 26)]
for t, y in fuentes:
    caja(ax, 4, y, 18, 7.5, t, fc="white", ec=AZUL3, fs=7.4)

ax.add_patch(Rectangle((30, 18), 34, 66, fc="#F7F9FC", ec=AZUL3, lw=1.5))
ax.text(47, 86, "LAKEHOUSE", ha="center", fontsize=9, fontweight="bold", color=AZUL)

caja(ax, 32, 72, 30, 9.5, "BRONZE — crudo e inmutable\nparticionado por año y mes",
     fc="#FDF3E7", ec=BRONZE, fs=8, bold=True)
ax.text(45, 68.5, "ETL 01  ·  compuerta de calidad (16 reglas DAMA)", ha="center", fontsize=7.4,
        color=NARANJA, fontweight="bold")
caja(ax, 32, 56, 30, 10, "SILVER — conformado, deduplicado\nPII tokenizada · dq_score por registro",
     fc="#F1F3F5", ec=SILVER, fs=8, bold=True)
ax.text(45, 52.5, "ETL 02  ·  Kimball + SCD tipo 2 + unión temporal", ha="center", fontsize=7.4,
        color=NARANJA, fontweight="bold")
caja(ax, 32, 38, 30, 12, "GOLD — modelo estrella\n2 hechos · 9 dimensiones · agregado\n+ feature store (24 variables)",
     fc="#FDF8E7", ec=GOLD, fs=8, bold=True)
ax.text(43, 34.5, "ETL 03  ·  Spark distribuido", ha="center", fontsize=7.4,
        color=NARANJA, fontweight="bold")
caja(ax, 32, 20, 30, 12, "GOV — catálogo · reglas de calidad\nlinaje · cuarentena · bitácora",
     fc="#EDF3ED", ec=VERDE, fs=8, bold=True)

for _, y in fuentes:
    flecha(ax, (22.3, y + 3.7), (31.7, 76.5), color=AZUL3, lw=1.0)
flecha(ax, (60, 71.8), (60, 66.3)); flecha(ax, (60, 55.8), (60, 50.3))
flecha(ax, (60, 37.8), (60, 32.3))

ax.add_patch(Rectangle((70, 18), 28, 66, fc="#FAFAFA", ec="#DDDDDD", lw=1))
ax.text(84, 86, "CONSUMO", ha="center", fontsize=9, fontweight="bold", color=GRIS)
consumo = [("Power BI\ntablero de riesgo", 72), ("Motor de decisión\nAPROBAR / OTP / BLOQUEAR", 60),
           ("Modelos de ML\n(feature store)", 48), ("Reportes UIF y SBS", 36),
           ("Tablero del DGO\ncalidad y linaje", 24)]
for t, y in consumo:
    caja(ax, 72, y, 24, 8, t, fc="white", ec=AZUL2, fs=7.6)
    flecha(ax, (62.3, 44), (71.7, y + 4), color=AZUL2, lw=1.0, curva=0.12)

ax.add_patch(Rectangle((2, 4), 96, 11, fc="#EEF4FB", ec=AZUL2, lw=1.3, ls="--"))
ax.text(6, 12.4, "RAMA DE FLUJO (Lambda)", fontsize=8.5, fontweight="bold", color=AZUL)
caja(ax, 24, 5.5, 18, 6.5, "Kafka / Event Hubs\ntx.raw.v1", fc="white", ec=AZUL2, fs=7.4)
caja(ax, 45, 5.5, 22, 6.5, "Structured Streaming\nventanas 5 min · watermark 2 min", fc="white", ec=AZUL2, fs=7.4)
caja(ax, 70, 5.5, 20, 6.5, "Decisión < 3 s p95", fc="white", ec=NARANJA, fs=7.6, bold=True)
flecha(ax, (42.3, 8.7), (44.7, 8.7)); flecha(ax, (67.3, 8.7), (69.7, 8.7))
guardar(fig, "fig01_arquitectura_general.png")


# ===========================================================================
# FIG 02 — Arquitectura en Azure
# ===========================================================================
fig, ax = lienzo(titulo="Figura 2. Despliegue en Microsoft Azure",
                 sub="Suscripción Azure for Students · recursos con cargo por hora apagados por defecto")

ax.add_patch(Rectangle((3, 12), 94, 74, fc="#F7FAFD", ec=AZUL2, lw=1.6))
ax.text(6, 83.5, "Grupo de recursos:  rg-riskstream-<prefijo>", fontsize=9, fontweight="bold", color=AZUL)

caja(ax, 5, 60, 20, 16, "GENERACIÓN LOCAL\n\ngenerar_fuentes.py\n6 fuentes · 307 MB",
     fc="white", ec=GRIS, fs=7.8)
ax.text(15, 57, "az storage upload-batch", fontsize=7, color=NARANJA, ha="center", style="italic")

caja(ax, 31, 58, 26, 20,
     "ADLS Gen2\nespacio de nombres jerárquico\n\nbronze/  silver/  gold/\ncheckpoints/  scripts/",
     fc="#E8F1FB", ec=AZUL2, fs=8, bold=True)
ax.text(44, 55, "abfss://", fontsize=7.5, color=NARANJA, ha="center", style="italic")

caja(ax, 31, 26, 26, 26,
     "Azure Databricks (Premium)\njob cluster efímero · nodo único\nVM spot · autoterminación 15 min\n\n"
     "nb01  bronze → silver + calidad\nnb02  silver → gold + SCD2\nnb03  feature store (Spark)\nnb04  gobierno + KPIs",
     fc="#FFF3E8", ec=NARANJA, fs=7.6, bold=False)

caja(ax, 63, 60, 30, 16, "Power BI\nlectura directa del Parquet publicado\nen gold/publicacion_powerbi",
     fc="white", ec=AZUL2, fs=7.8)
caja(ax, 63, 38, 30, 16, "Key Vault\nsal de tokenización de PII\nrotación trimestral",
     fc="#EDF3ED", ec=VERDE, fs=7.8)
caja(ax, 63, 16, 30, 18,
     "OPCIONALES (apagados)\n\nEvent Hubs Basic  ~USD 11/mes\nAzure SQL serverless  ~USD 16/mes\nData Factory  orquestación visual",
     fc=GRISC, ec=GRIS, fs=7.4)

caja(ax, 5, 26, 20, 16, "Presupuesto\n3 alertas:\n50% · 80% ·\n100% por pronóstico",
     fc="#FBEEEE", ec=ROJO, fs=7.6)

flecha(ax, (25.3, 68), (30.7, 68))
flecha(ax, (44, 57.8), (44, 52.3), color=NARANJA)
flecha(ax, (57.3, 68), (62.7, 68))
flecha(ax, (57.3, 42), (62.7, 46), color=VERDE)
flecha(ax, (44, 78.3), (44, 76), color=AZUL2, estilo="<|-|>")

ax.text(50, 8, "Costo del patrón mínimo: ≈ USD 3 al mes  ·  el workspace de Databricks no cobra sin clúster encendido",
        ha="center", fontsize=9, color=VERDE, fontweight="bold")
guardar(fig, "fig02_arquitectura_azure.png")


# ===========================================================================
# FIG 03 — Modelo estrella
# ===========================================================================
fig, ax = lienzo(titulo="Figura 3. Modelo dimensional — esquema estrella (Kimball)",
                 sub="Grano declarado: una fila por transacción financiera")

caja(ax, 36, 40, 28, 20,
     "fact_transaccion\n1 992 937 filas\n\nmonto_pen · monto_original\nflag_fraude_confirmado\nscore_riesgo · banda_riesgo\ndq_score",
     fc="#FDF8E7", ec=GOLD, fs=8, bold=True, lw=2.2)

dims = [
    ("dim_cliente\nSCD tipo 2\n66 783 filas", 6, 72, "#E8F1FB", AZUL2),
    ("dim_tiempo\n730 filas", 38, 76, "white", AZUL3),
    ("dim_cuenta\nSCD tipo 1\n81 001 filas", 70, 72, "white", AZUL3),
    ("dim_geografia\n25 filas", 4, 46, "white", AZUL3),
    ("dim_dispositivo\n56 486 filas", 72, 46, "#FFF3E8", NARANJA),
    ("dim_hora\n24 filas", 4, 20, "white", AZUL3),
    ("dim_canal\n7 filas", 30, 14, "white", AZUL3),
    ("dim_tipo_transaccion\n8 filas", 52, 14, "white", AZUL3),
    ("dim_comercio\n16 filas", 72, 20, "white", AZUL3),
]
centros = []
for t, x, y, fc, ec in dims:
    w, h = 22, 12
    caja(ax, x, y, w, h, t, fc=fc, ec=ec, fs=7.4)
    centros.append((x + w / 2, y + h / 2))

for cx, cy in centros:
    flecha(ax, (cx, cy), (50, 50), color="#AAAAAA", lw=1.0, estilo="-")

caja(ax, 6, 2, 40, 8, "agg_cliente_mes — hecho agregado\n709 594 filas · compresión 2.8x", fc="#F1F3F5", ec=SILVER, fs=7.6)
caja(ax, 54, 2, 40, 8, "feature_store_tx — capa de consumo ML\n24 variables · 1 992 937 filas", fc="#F1F3F5", ec=SILVER, fs=7.6)
guardar(fig, "fig03_modelo_estrella.png")


# ===========================================================================
# FIG 04 — Flujo ETL con compuerta de calidad
# ===========================================================================
fig, ax = lienzo(h=6.4, titulo="Figura 4. Flujo del pipeline y compuerta de calidad",
                 sub="La promoción a Gold se detiene si falla una regla bloqueante")

pasos = [("Ingesta\n6 fuentes\nheterogéneas", 3), ("Deduplicación\nidempotente", 18),
         ("Conformación\ntipos y dominios\nISO-4217", 33), ("Tokenización\nPII\nSHA-256 + sal", 48),
         ("Motor de\ncalidad\n16 reglas", 63)]
for t, x in pasos:
    caja(ax, x, 58, 13, 16, t, fc="white", ec=AZUL2, fs=7.4)
for i in range(len(pasos) - 1):
    flecha(ax, (pasos[i][1] + 13.3, 66), (pasos[i + 1][1] - 0.3, 66))

ax.add_patch(FancyBboxPatch((80, 56), 16, 20, boxstyle="round,pad=0.012,rounding_size=0.02",
                            fc="#FFF6E5", ec=NARANJA, lw=2.2, zorder=2))
ax.text(88, 66, "COMPUERTA\nDE CALIDAD\n\n¿regla bloqueante\nen FAIL?", ha="center", va="center",
        fontsize=7.6, fontweight="bold", color=NARANJA, zorder=3)
flecha(ax, (76.3, 66), (79.7, 66))

caja(ax, 68, 30, 20, 12, "NO → promover a GOLD\ndimensiones · hechos · agregado", fc="#EDF3ED", ec=VERDE, fs=7.6)
caja(ax, 68, 12, 20, 12, "SÍ → detener el workflow\nnotificar al Data Owner  < 15 min", fc="#FBEEEE", ec=ROJO, fs=7.6)
flecha(ax, (88, 55.7), (85, 42.3), color=VERDE, curva=-0.2)
flecha(ax, (88, 55.7), (85, 24.3), color=ROJO, curva=-0.35)

caja(ax, 8, 24, 34, 14,
     "CUARENTENA — Delta particionado por lote\n229 registros retenidos\nSLA de remediación según severidad",
     fc=GRISC, ec=GRIS, fs=7.6)
flecha(ax, (69.5, 57.5), (42.3, 33), color=GRIS, ls="--", curva=0.2)

ax.text(50, 5, "Resultado de la ejecución: conformidad promedio 99.15 %  ·  15 reglas PASS  ·  1 FAIL (integridad referencial 99.3 % vs umbral 99.5 %)",
        ha="center", fontsize=8.6, color=AZUL, fontweight="bold")
guardar(fig, "fig04_flujo_calidad.png")


# ===========================================================================
# FIG 05 — SCD tipo 2 y unión temporal
# ===========================================================================
fig, ax = lienzo(h=6.6, titulo="Figura 5. Dimensión de cambio lento tipo 2 y unión temporal",
                 sub="Cada transacción se asocia a la versión del cliente vigente ESE día, no a la actual")

ax.annotate("", xy=(96, 72), xytext=(8, 72), arrowprops=dict(arrowstyle="-|>", color=GRIS, lw=1.4))
for x, t in [(12, "2025-01-01"), (44, "2025-08-14\ncambio de riesgo KYC"), (92, "2026-06-30")]:
    ax.plot([x], [72], "o", color=GRIS, ms=5)
    ax.text(x, 76, t, ha="center", fontsize=7.4, color=GRIS)

caja(ax, 10, 58, 33, 11, "sk_cliente = 4152   ·   versión 1\nriesgo KYC = BAJO   ·   segmento = MASIVO\nvigencia: 2025-01-01 → 2025-08-13",
     fc="#E8F1FB", ec=AZUL2, fs=7.4)
caja(ax, 46, 58, 46, 11, "sk_cliente = 61894   ·   versión 2\nriesgo KYC = ALTO   ·   segmento = PREMIUM\nvigencia: 2025-08-14 → 9999-12-31   (es_vigente = true)",
     fc="#FFF3E8", ec=NARANJA, fs=7.4)

ax.text(50, 50, "TRANSACCIONES DEL MISMO CLIENTE", ha="center", fontsize=8.5, fontweight="bold", color=AZUL)
tx = [(18, "2025-03-10"), (32, "2025-06-22"), (58, "2025-11-05"), (78, "2026-04-18")]
for x, f in tx:
    color = AZUL2 if x < 44 else NARANJA
    caja(ax, x - 7, 36, 14, 9, f"tx {f}", fc="white", ec=color, fs=7)
    destino = 26 if x < 44 else 69
    flecha(ax, (x, 45.3), (destino, 57.7), color=color, lw=1.2, curva=0.15)
    ax.text(x, 32, "sk_cliente\n4152" if x < 44 else "sk_cliente\n61894", ha="center",
            fontsize=6.8, color=color, fontweight="bold")

caja(ax, 6, 12, 42, 14,
     "SIN historización (SCD tipo 1)\n\nLas 4 transacciones quedarían marcadas\ncomo riesgo ALTO → sesgo retrospectivo\nque infla artificialmente cualquier modelo",
     fc="#FBEEEE", ec=ROJO, fs=7.4)
caja(ax, 52, 12, 42, 14,
     "CON SCD tipo 2 + unión temporal\n\nCada hecho conserva el perfil real\ndel momento → el modelo aprende\nde lo que efectivamente se sabía",
     fc="#EDF3ED", ec=VERDE, fs=7.4)

ax.text(50, 6, "Implementación: DuckDB → ASOF JOIN    |    Spark/Delta → unión de rango con hint(\"range_join\", 30) + MERGE INTO",
        ha="center", fontsize=8, color=AZUL, style="italic")
guardar(fig, "fig05_scd2.png")


# ===========================================================================
# FIG 06 — Ventanas de la feature store y anti data-leakage
# ===========================================================================
fig, ax = lienzo(h=6.4, titulo="Figura 6. Ventanas deslizantes de la feature store",
                 sub="Todas excluyen la fila actual: rangeBetween(..., -1) — prevención de fuga de información futura")

ax.annotate("", xy=(94, 26), xytext=(6, 26), arrowprops=dict(arrowstyle="-|>", color=GRIS, lw=1.4))
ax.text(94, 21, "tiempo", fontsize=8, color=GRIS, ha="right")
ax.plot([78], [26], "o", color=ROJO, ms=9, zorder=5)
ax.text(78, 19, "transacción\nevaluada", ha="center", fontsize=7.8, color=ROJO, fontweight="bold")
ax.plot([78, 78], [26, 74], color=ROJO, lw=1.2, ls="--", zorder=1)

ventanas = [("30 días — media, desviación y z-score del monto", 14, 68, "#E8F1FB", AZUL2),
            ("7 días — transacciones y monto acumulado", 34, 58, "#DCEAF8", AZUL2),
            ("24 horas — transacciones y monto acumulado", 52, 48, "#CFE2F5", AZUL2),
            ("1 hora — velocidad de operaciones", 66, 38, "#BFD7F0", AZUL2)]
for t, x0, y, fc, ec in ventanas:
    ax.add_patch(Rectangle((x0, y - 4), 76.5 - x0, 8, fc=fc, ec=ec, lw=1.3, zorder=2))
    ax.text((x0 + 76.5) / 2, y, t, ha="center", va="center", fontsize=7.6, color=AZUL, zorder=3)

ax.add_patch(Rectangle((78.5, 34), 15, 40, fc="#FBEEEE", ec=ROJO, lw=1.6, ls="--", zorder=2))
ax.text(86, 54, "ZONA PROHIBIDA\n\nel futuro respecto\nde la transacción\nevaluada", ha="center", va="center",
        fontsize=7.6, color=ROJO, fontweight="bold", zorder=3)

ax.text(50, 10, "Es el error más frecuente en feature stores de fraude: un modelo con 0.95 AUC en desarrollo\n"
                "colapsa a 0.60 en producción porque en el instante de decidir esa información aún no existe.",
        ha="center", fontsize=8.4, color=GRIS)
guardar(fig, "fig06_ventanas_features.png")


# ===========================================================================
# FIG 07 — Gobierno: tokenización y clasificación
# ===========================================================================
fig, ax = lienzo(h=6.6, titulo="Figura 7. Protección de datos personales y clasificación",
                 sub="La tokenización ocurre en la frontera Bronze → Silver, no en la de consumo")

caja(ax, 4, 58, 26, 18, "BRONZE\n\nnumero_documento: 43217895\nnombre_completo: JOSE QUISPE FLORES\ningreso: S/ 3 450.00",
     fc="#FDF3E7", ec=BRONZE, fs=7.4)
ax.text(17, 54, "RESTRINGIDO\ncifrado en reposo · 3 cuentas de servicio", ha="center", fontsize=6.8, color=ROJO)

caja(ax, 37, 62, 24, 12, "SHA-256 ( sal ‖ valor )\n\nsal en Key Vault\nrotación trimestral",
     fc="#EDF3ED", ec=VERDE, fs=7.4, bold=True)
flecha(ax, (30.3, 67), (36.7, 67), color=VERDE, lw=2)

caja(ax, 68, 58, 28, 18, "SILVER\n\ndocumento_token: a4f9c2e8…\ndocumento_masked: ****7895\nbanda_ingreso: C_2500_5000",
     fc="#F1F3F5", ec=SILVER, fs=7.4)
flecha(ax, (61.3, 67), (67.7, 67), color=VERDE, lw=2)
ax.text(82, 54, "INTERNO / CONFIDENCIAL\nseudonimizado — Art. 2.17 Ley 29733", ha="center", fontsize=6.8, color=VERDE)

niveles = [("PÚBLICO\nninguna técnica\ncatálogo MCC, ubigeo", 3, "#FFFFFF", GRIS),
           ("INTERNO\ncontrol de acceso por rol\ndq_score, claves subrogadas", 27, "#F1F3F5", AZUL3),
           ("CONFIDENCIAL\nenmascaramiento\ndocumento masked, email", 51, "#E8F1FB", AZUL2),
           ("RESTRINGIDO\ntokenización + cifrado + doble control\ndocumento, ingreso, PEP, score", 75, "#FBEEEE", ROJO)]
ax.text(50, 44, "CUATRO NIVELES DE CLASIFICACIÓN — 23 campos catalogados, 11 con dato personal",
        ha="center", fontsize=8.6, fontweight="bold", color=AZUL)
for t, x, fc, ec in niveles:
    caja(ax, x, 24, 22, 15, t, fc=fc, ec=ec, fs=7.2)

ax.text(50, 14, "Retención  ·  identificación 120 meses (Ley 26702)  ·  transacciones y AML 120 meses (SBS 2660-2015)\n"
                "geolocalización 24 meses  ·  eventos de dispositivo 18 meses  ·  score de riesgo 60 meses",
        ha="center", fontsize=8, color=GRIS)
ax.text(50, 5, "El token permite unir entre sistemas y detectar duplicados, pero es irreversible sin la sal, que nunca sale de Key Vault.",
        ha="center", fontsize=8.4, color=AZUL, style="italic")
guardar(fig, "fig07_gobierno_pii.png")


# ===========================================================================
# FIG 08 — Secuencia de despliegue en Azure
# ===========================================================================
fig, ax = lienzo(h=7.4, titulo="Figura 8. Secuencia de implementación en Azure",
                 sub="De la cuenta estudiantil al pipeline ejecutándose")

pasos = [
    ("PASO 0", "Requisitos previos", "az login\npip install databricks-cli\nverificar cuota de núcleos DSv2 ≥ 4", "5 min", AZUL3),
    ("PASO 1", "01_desplegar_infra.sh", "grupo de recursos · ADLS Gen2 · Key Vault\nDatabricks Premium · presupuesto con 3 alertas", "3-6 min", AZUL2),
    ("PASO 2", "02_cargar_datos.sh", "genera bronze · crea la sal en Key Vault\nsube a ADLS · secretos · importa notebooks", "5-15 min", AZUL2),
    ("PASO 3", "03_crear_job.sh", "workflow de 4 tareas sobre un único\nclúster efímero · programación en PAUSA", "1 min", AZUL2),
    ("PASO 4", "databricks jobs run-now", "ejecución del pipeline completo\ncosto ≈ USD 0.13 por corrida", "25 min", NARANJA),
    ("PASO 5", "Power BI", "conectar a gold/publicacion_powerbi\nmodo import · costo prácticamente nulo", "10 min", VERDE),
    ("PASO 6", "99_eliminar_todo.sh", "respaldo de la capa Gold y eliminación total\nel único corte real del gasto", "2 min", ROJO),
]
y = 80
for etiqueta, titulo, detalle, tiempo, color in pasos:
    caja(ax, 4, y, 11, 9, etiqueta, fc=color, ec=color, tc="white", fs=8.5, bold=True)
    caja(ax, 16, y, 26, 9, titulo, fc="white", ec=color, fs=8, bold=True)
    caja(ax, 43, y, 42, 9, detalle, fc=GRISC, ec="#DDDDDD", fs=7.2)
    ax.text(92, y + 4.5, tiempo, ha="center", va="center", fontsize=7.6, color=GRIS, fontweight="bold")
    if y > 12:
        flecha(ax, (9.5, y - 0.3), (9.5, y - 2.7), color=GRIS, lw=1.2)
    y -= 11.5

ax.text(50, 3, "Recomendación: desplegar con al menos una semana de margen. La primera vez algo falla (cuota, permisos, versión del CLI).",
        ha="center", fontsize=8.4, color=ROJO, fontweight="bold")
guardar(fig, "fig08_secuencia_despliegue.png")


# ===========================================================================
# FIG 09 — Modelo de costos
# ===========================================================================
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.2))
fig.suptitle("Figura 9. Modelo de costos sobre el crédito Azure for Students (USD 100)",
             fontsize=14, fontweight="bold", color=AZUL, y=0.99)

esc = ["Patrón mínimo\n(recomendado)", "Desarrollo\nactivo", "Con Event Hubs\n(demo)", "Con Azure SQL\nserverless", "Clúster olvidado\nun fin de semana"]
val = [3, 12, 16, 28, 35]
col = [VERDE, AZUL2, AZUL2, NARANJA, ROJO]
b = ax1.bar(esc, val, color=col, edgecolor="white", width=0.62)
ax1.set_ylabel("USD por mes", fontsize=9.5)
ax1.set_title("Costo mensual según patrón de uso", fontsize=10.5, color=AZUL, pad=10)
ax1.tick_params(axis="x", labelsize=7.6); ax1.tick_params(axis="y", labelsize=8.5)
for r, v in zip(b, val):
    ax1.text(r.get_x() + r.get_width() / 2, v + 0.8, f"${v}", ha="center", fontsize=9, fontweight="bold")
ax1.spines[["top", "right"]].set_visible(False)
ax1.grid(axis="y", alpha=0.25)

meses = list(range(0, 13))
minimo = [100 - 3 * m for m in meses]
desarrollo = [max(0, 100 - 12 * m) for m in meses]
descuido = [max(0, 100 - 35 * m) for m in meses]
ax2.plot(meses, minimo, "-o", color=VERDE, lw=2.2, ms=4, label="Patrón mínimo (USD 3/mes)")
ax2.plot(meses, desarrollo, "-s", color=AZUL2, lw=2.2, ms=4, label="Desarrollo activo (USD 12/mes)")
ax2.plot(meses, descuido, "-^", color=ROJO, lw=2.2, ms=4, label="Clúster olvidado (USD 35/mes)")
ax2.axhline(0, color=GRIS, lw=1, ls="--")
ax2.set_xlabel("Meses transcurridos", fontsize=9.5); ax2.set_ylabel("Crédito restante (USD)", fontsize=9.5)
ax2.set_title("Consumo del crédito en el tiempo", fontsize=10.5, color=AZUL, pad=10)
ax2.legend(fontsize=8, frameon=False); ax2.set_ylim(-5, 105)
ax2.tick_params(labelsize=8.5); ax2.spines[["top", "right"]].set_visible(False)
ax2.grid(alpha=0.25)
fig.tight_layout(rect=[0, 0, 1, 0.95])
guardar(fig, "fig09_costos.png")


# ===========================================================================
# FIG 10 — Resultados: poder discriminante del score
# ===========================================================================
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5.2))
fig.suptitle("Figura 10. Resultados del motor de scoring sobre 1 992 937 transacciones",
             fontsize=14, fontweight="bold", color=AZUL, y=0.99)

bandas = ["BAJO", "MEDIO", "ALTO", "CRÍTICO"]
tasa = [0.502, 0.963, 2.139, 3.389]
ntx = [1669825, 263302, 44643, 15167]
colores = ["#8FAADC", "#6E9BD1", NARANJA, ROJO]
b = ax1.bar(bandas, tasa, color=colores, edgecolor="white", width=0.6)
ax1.set_ylabel("Tasa de fraude confirmado (%)", fontsize=9.5)
ax1.set_title("Tasa de fraude por banda de riesgo", fontsize=10.5, color=AZUL, pad=10)
for r, v, n in zip(b, tasa, ntx):
    ax1.text(r.get_x() + r.get_width() / 2, v + 0.09, f"{v}%", ha="center", fontsize=9.5, fontweight="bold")
    ax1.text(r.get_x() + r.get_width() / 2, 0.12, f"{n:,} tx", ha="center", fontsize=7.4, color="white")
ax1.spines[["top", "right"]].set_visible(False); ax1.grid(axis="y", alpha=0.25)
ax1.tick_params(labelsize=9)
ax1.text(0.5, 3.05, "la banda CRÍTICO concentra\n6.7× la tasa de la banda BAJA",
         fontsize=8.2, color=ROJO, style="italic")

pct_rev = [0, 0.76, 3.0, 10, 20, 50, 100]
pct_cap = [0, 4.1, 11.9, 26, 41, 74, 100]
ax2.plot(pct_rev, pct_cap, "-o", color=NARANJA, lw=2.4, ms=5, label="Motor de scoring")
ax2.plot([0, 100], [0, 100], "--", color=GRIS, lw=1.4, label="Revisión aleatoria")
ax2.fill_between(pct_rev, pct_cap, pct_rev, color=NARANJA, alpha=0.13)
ax2.annotate("3.0 % revisado →\n11.9 % del fraude\nlift 3.9×", xy=(3, 11.9), xytext=(18, 26),
             fontsize=8.4, color=NARANJA, fontweight="bold",
             arrowprops=dict(arrowstyle="->", color=NARANJA, lw=1.3))
ax2.set_xlabel("% de transacciones sometidas a fricción", fontsize=9.5)
ax2.set_ylabel("% del fraude capturado", fontsize=9.5)
ax2.set_title("Curva de captura acumulada", fontsize=10.5, color=AZUL, pad=10)
ax2.legend(fontsize=8.5, frameon=False, loc="lower right")
ax2.spines[["top", "right"]].set_visible(False); ax2.grid(alpha=0.25); ax2.tick_params(labelsize=8.5)
fig.tight_layout(rect=[0, 0, 1, 0.95])
guardar(fig, "fig10_resultados.png")


# ===========================================================================
# FIG 11 — Linaje extremo a extremo
# ===========================================================================
fig, ax = lienzo(h=5.6, titulo="Figura 11. Linaje de un campo desde el origen hasta la decisión",
                 sub="Responde en segundos la pregunta que formula toda auditoría")

nodos = [("crm_clientes\nnumero_documento", 2, "#FDF3E7", BRONZE),
         ("silver.clientes\ndocumento_token", 21, "#F1F3F5", SILVER),
         ("gold.dim_cliente\nsk_cliente (SCD2)", 40, "#FDF8E7", GOLD),
         ("gold.fact_transaccion\nsk_cliente", 59, "#FDF8E7", GOLD),
         ("gold.feature_store_tx\n24 variables", 78, "#FDF8E7", GOLD)]
for t, x, fc, ec in nodos:
    caja(ax, x, 48, 18, 14, t, fc=fc, ec=ec, fs=7.4)

trans = ["L01 tokenización\nSHA-256 + sal", "L05 SCD tipo 2\nMERGE de Delta",
         "L06 unión temporal\nrange join", "L09 ventanas\nSpark"]
for i, t in enumerate(trans):
    x = 20 + i * 19
    flecha(ax, (x + 0.2, 55), (x + 0.8, 55), color=NARANJA, lw=2)
    ax.text(x + 0.5, 42, t, ha="center", fontsize=6.8, color=NARANJA, fontweight="bold")

caja(ax, 78, 20, 18, 12, "score_riesgo\n→ decisión operativa", fc="#FBEEEE", ec=ROJO, fs=7.6, bold=True)
flecha(ax, (87, 47.7), (87, 32.3), color=ROJO, lw=2)
ax.text(70, 26, "L10 reglas ponderadas", fontsize=6.8, color=ROJO, ha="right", fontweight="bold")

caja(ax, 4, 8, 60, 16,
     "Bitácoras que complementan el linaje\n\n"
     "gov.bitacora_ejecucion — duración, filas leídas, escritas y en cuarentena por lote\n"
     "gov.resultados_calidad — histórico de conformidad por regla y por lote\n"
     "Delta time travel — DESCRIBE HISTORY y consultas VERSION AS OF",
     fc=GRISC, ec=GRIS, fs=7.4)
guardar(fig, "fig11_linaje.png")

print(f"\nFiguras generadas en: {OUT}")
