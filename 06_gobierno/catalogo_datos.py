"""
================================================================================
 RISKSTREAM | GOBIERNO DE DATOS : CATALOGO DE ACTIVOS DE INFORMACION
================================================================================
Puebla gov.catalogo_activos con la clasificacion de cada campo sensible del
lakehouse segun:
  - Ley N.o 29733 (Proteccion de Datos Personales, Peru) y su Reglamento D.S. 003-2013-JUS
  - Resolucion SBS N.o 2660-2015 (Gestion de riesgos de LA/FT)
  - Circular SBS G-140-2009 (Seguridad de la informacion)
  - DAMA-DMBOK v2, area de conocimiento "Data Security" y "Metadata Management"

Niveles de clasificacion:
  PUBLICO      informacion divulgable sin restriccion
  INTERNO      uso interno, sin dato personal
  CONFIDENCIAL dato personal simple -> requiere consentimiento y minimizacion
  RESTRINGIDO  dato sensible o financiero -> tokenizacion + cifrado + doble control

Ejecucion:  python3 catalogo_datos.py
================================================================================
"""
import os, csv
import duckdb

BASE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DB = os.path.join(BASE, "02_datalake", "riskstream_dwh.duckdb")
OUT = os.path.dirname(os.path.abspath(__file__))

# id, capa, tabla, campo, tipo, descripcion, clasificacion, pii, base_legal,
# tecnica, owner, steward, origen, criticidad, retencion_meses
CATALOGO = [
    # ---------------------------------------------------------------- BRONZE
    ("BR-CLI-001", "BRONZE", "crm_clientes", "numero_documento", "VARCHAR",
     "Numero de documento de identidad del titular", "RESTRINGIDO", True,
     "Art. 14.5 - ejecucion de relacion contractual", "CIFRADO_EN_REPOSO",
     "Gerencia de Riesgos", "Steward Clientes", "CRM_SALESFORCE", "ALTA", 120),
    ("BR-CLI-002", "BRONZE", "crm_clientes", "nombre_completo", "VARCHAR",
     "Nombres y apellidos del titular", "CONFIDENCIAL", True,
     "Art. 14.5 - ejecucion de relacion contractual", "CIFRADO_EN_REPOSO",
     "Gerencia de Riesgos", "Steward Clientes", "CRM_SALESFORCE", "ALTA", 120),
    ("BR-CLI-003", "BRONZE", "crm_clientes", "email", "VARCHAR",
     "Correo electronico de contacto", "CONFIDENCIAL", True,
     "Art. 5 - consentimiento del titular", "MASKING",
     "Gerencia Comercial", "Steward Clientes", "CRM_SALESFORCE", "MEDIA", 60),
    ("BR-CLI-004", "BRONZE", "crm_clientes", "telefono", "VARCHAR",
     "Numero de telefono movil, usado tambien como segundo factor", "CONFIDENCIAL", True,
     "Art. 5 - consentimiento del titular", "MASKING",
     "Gerencia Comercial", "Steward Clientes", "CRM_SALESFORCE", "ALTA", 60),
    ("BR-CLI-005", "BRONZE", "crm_clientes", "ingreso_declarado_pen", "DECIMAL",
     "Ingreso mensual declarado en el proceso de onboarding", "RESTRINGIDO", True,
     "Art. 14.5 + Res. SBS 2660-2015 (perfil transaccional)", "AGREGACION_EN_BANDAS",
     "Oficial de Cumplimiento", "Steward Clientes", "CRM_SALESFORCE", "ALTA", 120),
    ("BR-CLI-006", "BRONZE", "crm_clientes", "flag_pep", "BOOLEAN",
     "Marca de Persona Expuesta Politicamente", "RESTRINGIDO", True,
     "Res. SBS 2660-2015 Art. 32 - debida diligencia reforzada", "CONTROL_DE_ACCESO",
     "Oficial de Cumplimiento", "Steward Cumplimiento", "CRM_SALESFORCE", "ALTA", 120),
    ("BR-TX-001", "BRONZE", "transacciones", "monto", "DECIMAL",
     "Importe de la operacion en la moneda de origen", "RESTRINGIDO", False,
     "Secreto bancario - Ley 26702 Art. 140", "CONTROL_DE_ACCESO",
     "Gerencia de Operaciones", "Steward Transaccional", "SWITCH", "ALTA", 120),
    ("BR-TX-002", "BRONZE", "transacciones", "latitud/longitud", "DOUBLE",
     "Geolocalizacion del punto de operacion", "CONFIDENCIAL", True,
     "Art. 5 - consentimiento explicito para geolocalizacion", "REDONDEO_3_DECIMALES",
     "Gerencia de Riesgos", "Steward Transaccional", "SWITCH", "MEDIA", 24),
    ("BR-TX-003", "BRONZE", "transacciones", "ip_hash", "VARCHAR",
     "Hash de la direccion IP de origen", "INTERNO", True,
     "Art. 14.6 - interes legitimo (prevencion de fraude)", "TOKENIZACION",
     "Gerencia de Seguridad", "Steward Transaccional", "SWITCH", "MEDIA", 18),
    ("BR-EV-001", "BRONZE", "eventos_dispositivo", "device_id", "VARCHAR",
     "Identificador unico del dispositivo movil", "CONFIDENCIAL", True,
     "Art. 14.6 - interes legitimo (prevencion de fraude)", "TOKENIZACION",
     "Gerencia de Seguridad", "Steward Canales", "APP_MOBILE", "ALTA", 24),
    ("BR-EV-002", "BRONZE", "eventos_dispositivo", "sim_swap_72h", "BOOLEAN",
     "Indicador de cambio de SIM en las ultimas 72 horas", "INTERNO", False,
     "No aplica", "NINGUNA",
     "Gerencia de Seguridad", "Steward Canales", "APP_MOBILE", "ALTA", 24),
    ("BR-AML-001", "BRONZE", "aml_alertas", "regla_disparada", "VARCHAR",
     "Regla del motor AML que genero la alerta", "RESTRINGIDO", False,
     "Res. SBS 2660-2015 - reserva de la informacion ROS", "CONTROL_DE_ACCESO",
     "Oficial de Cumplimiento", "Steward Cumplimiento", "AML_LEGADO", "ALTA", 120),

    # ---------------------------------------------------------------- SILVER
    ("SI-CLI-001", "SILVER", "silver.clientes", "documento_token", "VARCHAR",
     "Token SHA-256 con sal del documento; permite join sin exponer el dato", "INTERNO", False,
     "Dato seudonimizado - Art. 2.17 (disociacion)", "TOKENIZACION",
     "Gerencia de Riesgos", "Data Engineer", "silver", "ALTA", 120),
    ("SI-CLI-002", "SILVER", "silver.clientes", "documento_masked", "VARCHAR",
     "Ultimos 4 digitos del documento para verificacion operativa", "CONFIDENCIAL", True,
     "Art. 14.5 - minimizacion del dato", "MASKING",
     "Gerencia de Operaciones", "Steward Clientes", "silver", "MEDIA", 120),
    ("SI-CLI-003", "SILVER", "silver.clientes", "dq_score", "DECIMAL",
     "Indice 0-100 de conformidad del registro con las reglas de calidad", "INTERNO", False,
     "No aplica", "NINGUNA",
     "Data Governance Office", "Data Engineer", "silver", "MEDIA", 36),
    ("SI-TX-001", "SILVER", "silver.transacciones", "monto_pen", "DECIMAL",
     "Importe conformado a soles con tipo de cambio SBS del dia", "RESTRINGIDO", False,
     "Secreto bancario - Ley 26702 Art. 140", "CONTROL_DE_ACCESO",
     "Gerencia de Operaciones", "Steward Transaccional", "silver", "ALTA", 120),

    # ------------------------------------------------------------------ GOLD
    ("GO-DIM-001", "GOLD", "gold.dim_cliente", "sk_cliente", "BIGINT",
     "Clave subrogada de la version historica del cliente (SCD2)", "INTERNO", False,
     "No aplica", "NINGUNA",
     "Data Governance Office", "Data Engineer", "gold", "ALTA", 120),
    ("GO-DIM-002", "GOLD", "gold.dim_cliente", "banda_ingreso", "VARCHAR",
     "Ingreso agrupado en bandas; sustituye al monto exacto en la capa analitica", "INTERNO", False,
     "Art. 2.17 - disociacion por agregacion", "AGREGACION_EN_BANDAS",
     "Oficial de Cumplimiento", "Steward Clientes", "gold", "MEDIA", 120),
    ("GO-FAC-001", "GOLD", "gold.fact_transaccion", "flag_fraude_confirmado", "BOOLEAN",
     "Etiqueta supervisada proveniente de disputas y chargebacks", "RESTRINGIDO", False,
     "Res. SBS 2660-2015 - reserva de investigacion", "CONTROL_DE_ACCESO",
     "Gerencia de Riesgos", "Steward Fraude", "gold", "ALTA", 120),
    ("GO-FAC-002", "GOLD", "gold.fact_transaccion", "score_riesgo", "DECIMAL",
     "Score 0-1 de riesgo de fraude calculado por reglas ponderadas", "RESTRINGIDO", False,
     "Art. 22 - derecho a no ser objeto de decision automatizada sin revision", "CONTROL_DE_ACCESO",
     "Gerencia de Riesgos", "Steward Fraude", "gold", "ALTA", 60),
    ("GO-FS-001", "GOLD", "gold.feature_store_tx", "f_km_desde_tx_previa", "DECIMAL",
     "Distancia haversine respecto de la transaccion anterior del cliente", "CONFIDENCIAL", True,
     "Art. 5 - derivado de geolocalizacion consentida", "AGREGACION",
     "Gerencia de Riesgos", "Data Scientist", "gold", "MEDIA", 24),
    ("GO-FS-002", "GOLD", "gold.feature_store_tx", "f_n_clientes_x_disposit", "INTEGER",
     "Numero de clientes distintos que operan desde el mismo dispositivo", "INTERNO", False,
     "Art. 14.6 - interes legitimo", "NINGUNA",
     "Gerencia de Seguridad", "Data Scientist", "gold", "ALTA", 24),
    ("GO-AGG-001", "GOLD", "gold.agg_cliente_mes", "monto_total_pen", "DECIMAL",
     "Monto transaccionado por cliente y periodo mensual", "RESTRINGIDO", False,
     "Secreto bancario - Ley 26702 Art. 140", "CONTROL_DE_ACCESO",
     "Gerencia Comercial", "Steward Transaccional", "gold", "MEDIA", 120),
]


def main():
    con = duckdb.connect(DB)
    con.execute("DELETE FROM gov.catalogo_activos;")
    con.executemany(
        "INSERT INTO gov.catalogo_activos VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", CATALOGO)

    print("=" * 78); print(" CATALOGO DE ACTIVOS DE INFORMACION"); print("=" * 78)
    for r in con.execute("""SELECT clasificacion, count(*) n, SUM(CAST(contiene_pii AS INT)) pii
                            FROM gov.catalogo_activos GROUP BY 1 ORDER BY 2 DESC""").fetchall():
        print(f"  {r[0]:<14} activos={r[1]:>3}   con PII={r[2]}")
    print(f"\n  Total catalogado: {len(CATALOGO)} campos")
    print(f"  Campos con dato personal: {sum(1 for c in CATALOGO if c[7])}")
    print(f"  Campos con tecnica de proteccion aplicada: "
          f"{sum(1 for c in CATALOGO if c[9] != 'NINGUNA')}")

    with open(os.path.join(OUT, "catalogo_datos.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id_activo", "capa", "tabla", "campo", "tipo_dato", "descripcion_negocio",
                    "clasificacion", "contiene_pii", "base_legal_ley29733", "tecnica_proteccion",
                    "data_owner", "data_steward", "sistema_origen", "criticidad", "retencion_meses"])
        w.writerows(CATALOGO)
    print(f"\n  Exportado -> {os.path.join(OUT, 'catalogo_datos.csv')}")
    con.close()


if __name__ == "__main__":
    main()
