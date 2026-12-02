"""Convierte los notebooks de Databricks de RiskStream a notebooks de Microsoft Fabric (.ipynb).

Cambios que aplica:
- Widgets de Databricks  -> celda de parámetros de Fabric (etiqueta "parameters").
- Secretos dbutils       -> notebookutils.credentials.getSecret (Azure Key Vault) con valor demo.
- Rutas ADLS + Unity Catalog -> rutas OneLake del Lakehouse adjunto (Files/ y Tables/<esquema>/).
- CREATE TABLE ... LOCATION -> se elimina: Fabric registra solo las tablas Delta bajo Tables/.
- Tablas de gobierno gov_*  -> esquema propio gov.
- dbutils.notebook.exit   -> notebookutils.notebook.exit.
"""
import json, re, sys, pathlib

SRC = pathlib.Path(sys.argv[1])
DST = pathlib.Path(sys.argv[2])
DST.mkdir(parents=True, exist_ok=True)

PARAMS = {
    "01_bronze_to_silver": 'LAKEHOUSE = "lh_riskstream"   # Lakehouse con esquemas habilitados\n'
                           'PERIODO = ""                  # yyyyMM; vacío = todos los periodos\n'
                           'KEY_VAULT_URL = ""            # p. ej. https://<vault>.vault.azure.net/ ; vacío = sal de demo',
    "02_silver_to_gold": 'LAKEHOUSE = "lh_riskstream"',
    "03_feature_store": 'LAKEHOUSE = "lh_riskstream"\n'
                        'MODO = "incremental"           # incremental | full\n'
                        'LOOKBACK_DIAS = 31',
    "04_gobierno_kpis": 'LAKEHOUSE = "lh_riskstream"',
}

SETUP = '''# ---------------------------------------------------------------- rutas en OneLake
# El notebook trabaja sobre el Lakehouse "{LAKEHOUSE}" (esquemas habilitados).
# Toda tabla Delta escrita en Tables/<esquema>/<tabla> queda registrada sola en el
# Lakehouse y es visible para el SQL analytics endpoint y para Direct Lake.
try:
    BASE = notebookutils.lakehouse.getWithProperties(LAKEHOUSE)["properties"]["abfsPath"]
except Exception:
    raise RuntimeError(f"No se encontró el Lakehouse '{LAKEHOUSE}' en este workspace. "
                       "Créalo con 'Lakehouse schemas' habilitado o ajusta el parámetro LAKEHOUSE.")

BRONZE = f"{BASE}/Files/bronze"
SILVER = f"{BASE}/Tables/silver"
GOLD = f"{BASE}/Tables/gold"
GOV = f"{BASE}/Tables/gov"
print("Lakehouse:", BASE)

def ruta_tabla(nombre):
    """'silver.clientes' -> ruta OneLake de la tabla Delta."""
    esquema, tabla = nombre.split(".")
    return f"{BASE}/Tables/{esquema}/{tabla}"

# Escritura optimizada y V-Order: archivos Parquet compactos y ordenados que Direct Lake lee sin copiar datos
for k in ("spark.microsoft.delta.optimizeWrite.enabled", "spark.sql.parquet.vorder.default",
          "spark.sql.parquet.vorder.enabled"):
    try:
        spark.conf.set(k, "true")
    except Exception:
        pass
'''

SAL_BLOCK = '''
# Sal de tokenización de PII: en Fabric se lee de Azure Key Vault con la identidad del usuario
# o del workspace. Sin Key Vault se usa una sal de demostración (válida solo para datos sintéticos).
if KEY_VAULT_URL:
    SAL = notebookutils.credentials.getSecret(KEY_VAULT_URL, "sal-pii")
else:
    SAL = "demo-fabric-solo-datos-sinteticos"
    print("AVISO: usando sal de demostración. Configura KEY_VAULT_URL para un entorno real.")
'''

FABRIC_NOTE = {
    "01_bronze_to_silver": "Ingesta, calidad y tokenización de PII. **Versión Microsoft Fabric** del notebook de Azure Databricks.",
    "02_silver_to_gold": "Modelo dimensional Kimball con SCD tipo 2. **Versión Microsoft Fabric**.",
    "03_feature_store": "Feature store de 24 variables con ventanas deslizantes. **Versión Microsoft Fabric**.",
    "04_gobierno_kpis": "Catálogo, linaje, KPIs y publicación para Power BI. **Versión Microsoft Fabric**.",
}
NOTE_TAIL = """

| Databricks (original) | Microsoft Fabric (esta versión) |
|---|---|
| ADLS Gen2 + Unity Catalog (`abfss://silver@cuenta…`) | OneLake: Lakehouse `lh_riskstream` con esquemas (`Tables/silver`, `Tables/gold`, `Tables/gov`) |
| `CREATE TABLE … LOCATION` | Registro automático de toda tabla Delta escrita en `Tables/<esquema>/` |
| `dbutils.widgets` | Celda de **parámetros** (la sobrescribe el pipeline de Data Factory) |
| `dbutils.secrets` (ámbito respaldado por Key Vault) | `notebookutils.credentials.getSecret(<Key Vault>, …)` |
| Workflows de Databricks | Pipeline de **Data Factory** en Fabric |
| Databricks SQL / exportación CSV | SQL analytics endpoint + modelo semántico **Direct Lake** |
"""


def cells_of(text):
    parts = text.replace("# Databricks notebook source\n", "", 1).split("# COMMAND ----------")
    out = []
    for p in parts:
        p = p.strip("\n")
        if not p.strip():
            continue
        lines = p.split("\n")
        if lines[0].startswith("# MAGIC %md"):
            md = []
            for ln in lines:
                ln = re.sub(r"^# MAGIC ?", "", ln)
                ln = re.sub(r"^%md ?", "", ln)
                md.append(ln)
            out.append(("markdown", "\n".join(md).strip("\n")))
        else:
            out.append(("code", p))
    return out


def transform_code(src, name, first):
    s = src
    if first:
        # quitar el bloque de configuración de Databricks (widgets, secretos, catálogo y rutas ADLS)
        s = re.sub(r"dbutils\.widgets\.(text|dropdown)\([^\n]*\n", "", s)
        s = re.sub(r"(PERIODO|MODO) = dbutils\.widgets\.get\([^\n]*\n", "", s)
        s = re.sub(r"LOOKBACK = int\(dbutils\.widgets\.get\([^\n]*\n", "LOOKBACK = int(LOOKBACK_DIAS)\n", s)
        s = re.sub(r"CUENTA = dbutils\.secrets\.get\([^\n]*\n", "", s)
        s = re.sub(r"\n# Acceso al lake\.[\s\S]*?print\(\"Acceso al lake via Unity Catalog \(external locations\)\"\)\n", "\n", s)
        s = re.sub(r"\n# Catalogo de trabajo:[\s\S]*?print\(\"catalogo activo:\"[^\n]*\n", "\n", s)
        s = re.sub(r"SAL = dbutils\.secrets\.get\([^\n]*\n", "", s)
        s = re.sub(r"(BRONZE|SILVER|GOLD) = f\"abfss://[^\n]*\n", "", s)
        s = re.sub(r"\n# Optimizaciones de Delta[\s\S]*?pass  # computo[^\n]*\n(try:\n[\s\S]*?pass  # computo[^\n]*\n)?", "\n", s)
        s = re.sub(r"try:\n    spark\.conf\.set\(\"spark\.databricks\.delta\.optimizeWrite\.enabled\", \"true\"\)\nexcept Exception:\n    pass[^\n]*\n", "", s)
        s = re.sub(r"\n# -{10,} parámetros\n", "\n", s)
        setup = SETUP + (SAL_BLOCK if name.startswith("01") else "")
        # insertar el setup después de los imports
        lines = s.split("\n")
        idx = 0
        for i, ln in enumerate(lines):
            if ln.startswith(("import ", "from ")) or (ln.strip() == "" and i < 8):
                idx = i + 1
            elif ln.strip():
                break
        lines = lines[:idx] + [setup] + lines[idx:]
        s = "\n".join(lines)
        s = s.replace('PUBLIC = f"{GOLD}/publicacion_powerbi"', 'PUBLIC = f"{BASE}/Tables/pbi"')
        if "PUBLIC" in s:
            s = s.replace('spark.sql("CREATE SCHEMA IF NOT EXISTS gov")',
                          'spark.sql("CREATE SCHEMA IF NOT EXISTS gov")\nspark.sql("CREATE SCHEMA IF NOT EXISTS pbi")')
        if name.startswith(("02", "03")) and 'CREATE SCHEMA IF NOT EXISTS gold' not in s:
            pass
    # tablas de gobierno -> esquema gov
    s = s.replace('f"{SILVER}/gov_cuarentena"', 'f"{GOV}/cuarentena"')
    s = s.replace('f"{SILVER}/gov_resultados_calidad"', 'f"{GOV}/resultados_calidad"')
    s = s.replace('f"{GOLD}/gov_catalogo"', 'f"{GOV}/catalogo_activos"')
    s = s.replace('f"{GOLD}/gov_linaje"', 'f"{GOV}/linaje"')
    # staging del SCD2 fuera de Tables/
    s = s.replace('ruta_stg = f"{GOLD}/_stg_scd2_cambios"', 'ruta_stg = f"{BASE}/Files/_staging/scd2_cambios"')
    # CSV para Power BI en Files/
    s = s.replace('.csv(f"{PUBLIC}_csv/{nombre}")', '.csv(f"{BASE}/Files/publicacion_powerbi_csv/{nombre}")')
    # CREATE TABLE ... LOCATION -> no necesario en Fabric
    s = re.sub(r"spark\.sql\(f\"CREATE TABLE IF NOT EXISTS ([\w.]+) USING DELTA LOCATION '[^']*'\"\)",
               r"# \1: Fabric la registra automáticamente (Delta en Tables/<esquema>/)", s)
    # motor de reglas: leer por ruta
    s = s.replace("spark.table(tabla)", 'spark.read.format("delta").load(ruta_tabla(tabla))')
    s = re.sub(r"REGLAS = json\.loads\(dbutils\.fs\.head\([^\n]*\n[^\n]*if False else None\n", "", s)
    s = s.replace("# Las reglas se leen del contenedor 'scripts'; si no está cargado, se usa el\n# conjunto embebido para que el notebook sea autosuficiente.",
                  "# Reglas embebidas para que el notebook sea autosuficiente (fuente: 06_gobierno/reglas_calidad.json).")
    s = s.replace("dbutils.notebook.exit", "notebookutils.notebook.exit").replace("RiskStream en Azure", "RiskStream en Microsoft Fabric")
    s = s.replace("# Salida del notebook en celda propia: en una ejecucion de job, dbutils.notebook.exit",
                  "# Salida del notebook en celda propia: en una ejecución de pipeline, notebookutils.notebook.exit")
    return s


for f in sorted(SRC.glob("0*.py")):
    name = f.stem
    cells = cells_of(f.read_text(encoding="utf-8"))
    nb_cells = []
    first_code_done = False
    for kind, txt in cells:
        if kind == "markdown":
            if not nb_cells:  # primera celda: título + nota Fabric
                txt = txt + "\n\n> " + FABRIC_NOTE[name] + NOTE_TAIL
            nb_cells.append({"cell_type": "markdown", "metadata": {}, "source": txt.splitlines(True)})
        else:
            if not first_code_done:
                nb_cells.append({"cell_type": "code", "metadata": {"tags": ["parameters"]}, "execution_count": None,
                                 "outputs": [], "source": ("# Parámetros (el pipeline de Data Factory los puede sobrescribir)\n" + PARAMS[name]).splitlines(True)})
            code = transform_code(txt, name, not first_code_done)
            first_code_done = True
            nb_cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
                             "source": code.splitlines(True)})
    nb = {"cells": nb_cells,
          "metadata": {"kernel_info": {"name": "synapse_pyspark"},
                       "kernelspec": {"name": "synapse_pyspark", "display_name": "Synapse PySpark", "language": "Python"},
                       "language_info": {"name": "python"},
                       "microsoft": {"language": "python", "language_group": "synapse_pyspark"}},
          "nbformat": 4, "nbformat_minor": 5}
    out = DST / f"{name}.ipynb"
    out.write_text(json.dumps(nb, ensure_ascii=False, indent=1), encoding="utf-8")
    print("ok", out)
