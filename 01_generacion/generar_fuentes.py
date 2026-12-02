"""
================================================================================
 TFP - II PEID UNI | Proyecto RiskStream
 01 - GENERACION DE FUENTES OPERACIONALES (capa de origen / systems of record)
================================================================================
Simula 4 sistemas fuente heterogeneos de una fintech de pagos peruana:

  FUENTE 1  CRM (Salesforce-like)      -> CSV   | maestro de clientes + CDC snapshot
  FUENTE 2  CORE BANCARIO (T24-like)   -> CSV   | cuentas
  FUENTE 3  SWITCH TRANSACCIONAL       -> PARQUET particionado | 2M+ transacciones
  FUENTE 4  APP MOBILE (event stream)  -> JSON Lines | telemetria de dispositivo
  FUENTE 5  SISTEMA AML LEGADO         -> CSV   | alertas e investigaciones
  FUENTE 6  DISPUTAS / CHARGEBACKS     -> CSV   | etiquetas de fraude confirmado
  CATALOGOS: comercios (MCC), tipo de cambio SBS, ubigeo INEI, listas PEP

Se inyectan DEFECTOS DE CALIDAD controlados y medibles (ver DEFECTOS_INYECTADOS)
para que el pipeline de calidad de la capa Silver tenga trabajo real y auditable.

Ejecucion:  python3 generar_fuentes.py [--tx 2000000] [--out ../02_datalake/bronze]
================================================================================
"""
import argparse, json, os, hashlib
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

SEED = 20260920
rng = np.random.default_rng(SEED)

FECHA_INI = pd.Timestamp("2025-01-01")
FECHA_FIN = pd.Timestamp("2026-06-30")

# ----------------------------------------------------------------------------
# Catalogos base (Peru)
# ----------------------------------------------------------------------------
UBIGEO = [
    # (ubigeo, departamento, provincia, distrito, peso_poblacional, ingreso_idx)
    ("150101", "LIMA", "LIMA", "LIMA", 0.055, 1.00),
    ("150131", "LIMA", "LIMA", "SAN JUAN DE LURIGANCHO", 0.090, 0.62),
    ("150140", "LIMA", "LIMA", "SANTIAGO DE SURCO", 0.040, 1.55),
    ("150122", "LIMA", "LIMA", "MIRAFLORES", 0.020, 1.90),
    ("150136", "LIMA", "LIMA", "SAN ISIDRO", 0.014, 2.20),
    ("150142", "LIMA", "LIMA", "VILLA EL SALVADOR", 0.055, 0.58),
    ("150137", "LIMA", "LIMA", "SAN JUAN DE MIRAFLORES", 0.050, 0.65),
    ("150117", "LIMA", "LIMA", "LOS OLIVOS", 0.048, 0.85),
    ("070101", "CALLAO", "CALLAO", "CALLAO", 0.045, 0.75),
    ("040101", "AREQUIPA", "AREQUIPA", "AREQUIPA", 0.060, 0.95),
    ("130101", "LA LIBERTAD", "TRUJILLO", "TRUJILLO", 0.055, 0.88),
    ("140101", "LAMBAYEQUE", "CHICLAYO", "CHICLAYO", 0.045, 0.80),
    ("080101", "CUSCO", "CUSCO", "CUSCO", 0.040, 0.78),
    ("200101", "PIURA", "PIURA", "PIURA", 0.048, 0.76),
    ("120101", "JUNIN", "HUANCAYO", "HUANCAYO", 0.038, 0.72),
    ("210101", "PUNO", "PUNO", "PUNO", 0.030, 0.60),
    ("160101", "LORETO", "MAYNAS", "IQUITOS", 0.032, 0.63),
    ("250101", "UCAYALI", "CORONEL PORTILLO", "PUCALLPA", 0.028, 0.64),
    ("020101", "ANCASH", "HUARAZ", "HUARAZ", 0.022, 0.70),
    ("230101", "TACNA", "TACNA", "TACNA", 0.025, 0.92),
    ("110101", "ICA", "ICA", "ICA", 0.030, 0.86),
    ("100101", "HUANUCO", "HUANUCO", "HUANUCO", 0.028, 0.61),
    ("060101", "CAJAMARCA", "CAJAMARCA", "CAJAMARCA", 0.030, 0.66),
    ("220101", "SAN MARTIN", "MOYOBAMBA", "MOYOBAMBA", 0.021, 0.67),
]
UBI_COORD = {  # centroide aproximado (lat, lon) por ubigeo
    "150101": (-12.046, -77.043), "150131": (-11.972, -76.997), "150140": (-12.145, -76.995),
    "150122": (-12.121, -77.030), "150136": (-12.097, -77.036), "150142": (-12.213, -76.937),
    "150137": (-12.159, -76.971), "150117": (-11.972, -77.070), "070101": (-12.055, -77.126),
    "040101": (-16.409, -71.537), "130101": (-8.112, -79.029),  "140101": (-6.771, -79.841),
    "080101": (-13.532, -71.967), "200101": (-5.194, -80.632),  "120101": (-12.068, -75.210),
    "210101": (-15.840, -70.028), "160101": (-3.749, -73.253),  "250101": (-8.379, -74.553),
    "020101": (-9.529, -77.528),  "230101": (-18.014, -70.253), "110101": (-14.068, -75.729),
    "100101": (-9.930, -76.242),  "060101": (-7.164, -78.500),  "220101": (-6.034, -76.971),
}

MCC = [
    ("5411", "SUPERMERCADOS Y BODEGAS", "RETAIL", 0.9),
    ("5812", "RESTAURANTES", "RETAIL", 0.9),
    ("5541", "GRIFOS Y COMBUSTIBLE", "RETAIL", 0.8),
    ("5912", "FARMACIAS", "SALUD", 0.9),
    ("4111", "TRANSPORTE URBANO", "TRANSPORTE", 0.9),
    ("4900", "SERVICIOS BASICOS (LUZ/AGUA)", "SERVICIOS", 0.95),
    ("4814", "TELECOMUNICACIONES / RECARGAS", "SERVICIOS", 0.7),
    ("5732", "TIENDAS DE ELECTRONICA", "RETAIL", 0.45),
    ("5944", "JOYERIAS", "RETAIL", 0.25),
    ("7995", "CASINOS Y APUESTAS ONLINE", "ALTO_RIESGO", 0.10),
    ("6051", "CASAS DE CAMBIO / CRIPTO", "ALTO_RIESGO", 0.12),
    ("4722", "AGENCIAS DE VIAJE", "TURISMO", 0.55),
    ("5651", "ROPA Y CALZADO", "RETAIL", 0.75),
    ("8220", "UNIVERSIDADES E INSTITUTOS", "EDUCACION", 0.98),
    ("5999", "MARKETPLACE / MISCELANEOS", "ECOMMERCE", 0.5),
]

TIPO_TX = ["TRANSFERENCIA_INTERBANCARIA", "TRANSFERENCIA_INTERNA", "PAGO_SERVICIO",
           "COMPRA_POS", "COMPRA_ONLINE", "RETIRO_ATM", "DEPOSITO_AGENTE", "RECARGA_CELULAR"]
P_TIPO_TX = [0.14, 0.20, 0.13, 0.19, 0.13, 0.08, 0.07, 0.06]

CANALES = ["APP_MOBILE", "WEB", "ATM", "POS", "AGENTE_CORRESPONSAL", "API_PARTNER", "CAJERO_HUMANO"]
SEGMENTOS = ["MASIVO", "EMERGENTE", "PREMIUM", "PYME", "EMPRENDEDOR"]
P_SEG = [0.46, 0.24, 0.08, 0.14, 0.08]
OCUPACIONES = ["DEPENDIENTE", "INDEPENDIENTE", "COMERCIANTE", "ESTUDIANTE", "JUBILADO",
               "PROFESIONAL_SALUD", "TRANSPORTISTA", "AGRICULTOR", "DOCENTE", "NO_DECLARADO"]
CANAL_CAPTACION = ["APP_ORGANICO", "REFERIDO", "CAMPANA_DIGITAL", "AGENCIA", "ALIANZA_RETAIL", "PLANILLA"]

DEFECTOS_INYECTADOS = {}  # se llena al vuelo para el reporte de calidad esperado


def _hash(s: str) -> str:
    return hashlib.sha256(str(s).encode()).hexdigest()[:16]



# ----------------------------------------------------------------------------
# Mapa cliente -> dispositivo (introduce REDES DE MULAS: dispositivos compartidos)
# ----------------------------------------------------------------------------
_DEV_MAP = {}
_DEV_SHARED = set()


def _marcar_compartidos():
    from collections import Counter
    c = Counter(_DEV_MAP.values())
    _DEV_SHARED.update({d for d, k in c.items() if k > 3})

def construir_mapa_dispositivos(cli_ids):
    """Asignacion cliente -> dispositivo.
    92% dispositivo propio | 6% compartido familiar (~3 clientes) | 2% red de mulas (~14)."""
    global _DEV_MAP
    if _DEV_MAP:
        return _DEV_MAP
    ids = np.array(sorted(set(int(x) for x in cli_ids)))
    n = len(ids)
    n_mula = int(n * 0.02)
    n_fam = int(n * 0.06)
    pool_mula = [f"MULA{i:03d}" for i in range(max(1, n_mula // 14))]
    pool_fam = [f"FAM{i:05d}" for i in range(max(1, n_fam // 3))]
    orden = rng.permutation(n)
    for k, i in enumerate(orden):
        cid = int(ids[i])
        if k < n_mula:
            dev = pool_mula[k % len(pool_mula)]
        elif k < n_mula + n_fam:
            dev = pool_fam[(k - n_mula) % len(pool_fam)]
        else:
            dev = f"OWN{cid}"
        _DEV_MAP[cid] = _hash(dev)
    _marcar_compartidos()
    return _DEV_MAP


# ============================================================================
# FUENTE 1 - CRM: maestro de clientes (+ snapshot CDC para SCD Tipo 2)
# ============================================================================
def gen_clientes(n=60000):
    ub = np.array([u[0] for u in UBIGEO])
    pesos = np.array([u[4] for u in UBIGEO]); pesos = pesos / pesos.sum()
    idx = rng.choice(len(UBIGEO), size=n, p=pesos)

    id_cliente = np.arange(100001, 100001 + n)
    doc_tipo = rng.choice(["DNI", "CE", "PASAPORTE", "RUC"], n, p=[0.88, 0.06, 0.02, 0.04])
    doc_num = np.where(doc_tipo == "DNI",
                       rng.integers(10000000, 79999999, n).astype(str),
                       np.where(doc_tipo == "RUC",
                                ("10" + rng.integers(10000000, 79999999, n).astype(str) + "5"),
                                rng.integers(100000000, 999999999, n).astype(str)))

    edad = np.clip(rng.gamma(6.0, 5.2, n) + 18, 18, 88).astype(int)
    fnac = pd.Timestamp("2026-06-30") - pd.to_timedelta(edad * 365.25, unit="D")

    seg = rng.choice(SEGMENTOS, n, p=P_SEG)
    ingreso_idx = np.array([UBIGEO[i][5] for i in idx])
    ingreso_base = np.round(np.exp(rng.normal(7.35, 0.55, n)) * ingreso_idx, 2)  # ~1500 PEN mediana

    pep = (rng.random(n) < 0.004).astype(int)
    riesgo_kyc = rng.choice(["BAJO", "MEDIO", "ALTO"], n, p=[0.78, 0.19, 0.03])
    riesgo_kyc = np.where(pep == 1, "ALTO", riesgo_kyc)

    dias = rng.integers(0, (FECHA_FIN - pd.Timestamp("2021-01-01")).days, n)
    fecha_alta = pd.Timestamp("2021-01-01") + pd.to_timedelta(dias, unit="D")

    nombres = np.array(["JOSE", "MARIA", "CARLOS", "ANA", "LUIS", "ROSA", "JORGE", "CARMEN",
                        "MIGUEL", "LUCIA", "PEDRO", "ELENA", "RAUL", "SOFIA", "VICTOR", "PAOLA"])
    apellidos = np.array(["QUISPE", "MAMANI", "FLORES", "HUAMAN", "CHAVEZ", "ROJAS", "VARGAS",
                          "CASTILLO", "SANCHEZ", "RAMOS", "CONDORI", "PAREDES", "LOPEZ", "DIAZ"])
    nom = rng.choice(nombres, n); ap1 = rng.choice(apellidos, n); ap2 = rng.choice(apellidos, n)

    df = pd.DataFrame({
        "id_cliente": id_cliente,
        "tipo_documento": doc_tipo,
        "numero_documento": doc_num,
        "nombre_completo": np.char.add(np.char.add(np.char.add(nom.astype(str), " "), ap1.astype(str)),
                                       np.char.add(" ", ap2.astype(str))),
        "email": [f"{a.lower()}.{b.lower()}{c}@{d}" for a, b, c, d in
                  zip(nom, ap1, rng.integers(1, 999, n), rng.choice(["gmail.com", "hotmail.com", "outlook.com", "yahoo.es"], n))],
        "telefono": ["9" + str(x) for x in rng.integers(10000000, 99999999, n)],
        "fecha_nacimiento": fnac.date,
        "genero": rng.choice(["M", "F", "X"], n, p=[0.49, 0.50, 0.01]),
        "ubigeo": ub[idx],
        "ocupacion": rng.choice(OCUPACIONES, n),
        "segmento_comercial": seg,
        "ingreso_declarado_pen": ingreso_base,
        "flag_pep": pep,
        "nivel_riesgo_kyc": riesgo_kyc,
        "fecha_alta": fecha_alta.date,
        "canal_captacion": rng.choice(CANAL_CAPTACION, n),
        "estado_cliente": rng.choice(["ACTIVO", "INACTIVO", "BLOQUEADO"], n, p=[0.86, 0.12, 0.02]),
        "fecha_extraccion": pd.Timestamp("2026-06-30"),
    })

    # ---- DEFECTOS DE CALIDAD INYECTADOS -------------------------------------
    n_dup = int(n * 0.012)                                   # 1.2% duplicados exactos
    dups = df.sample(n_dup, random_state=7)
    df = pd.concat([df, dups], ignore_index=True)

    m = rng.random(len(df)) < 0.035                          # 3.5% email invalido
    df.loc[m, "email"] = rng.choice(["", "sin correo", "N/A", "no.tiene@", "--"], m.sum())

    m = rng.random(len(df)) < 0.02                           # 2% ingreso nulo
    df.loc[m, "ingreso_declarado_pen"] = np.nan

    m = rng.random(len(df)) < 0.006                          # 0.6% DNI con longitud invalida
    df.loc[m & (df.tipo_documento == "DNI"), "numero_documento"] = \
        df.loc[m & (df.tipo_documento == "DNI"), "numero_documento"].str[:6]

    m = rng.random(len(df)) < 0.004                          # 0.4% fecha_nacimiento imposible
    df.loc[m, "fecha_nacimiento"] = pd.Timestamp("1899-12-31").date()

    m = rng.random(len(df)) < 0.03                           # 3% ubigeo no catalogado
    df.loc[m, "ubigeo"] = "999999"

    df["segmento_comercial"] = np.where(rng.random(len(df)) < 0.02,   # 2% mayus/minus inconsistente
                                        df["segmento_comercial"].str.lower(), df["segmento_comercial"])

    DEFECTOS_INYECTADOS["clientes"] = {
        "duplicados_exactos_pct": 1.2, "email_invalido_pct": 3.5, "ingreso_nulo_pct": 2.0,
        "documento_longitud_invalida_pct": 0.6, "fecha_nacimiento_fuera_rango_pct": 0.4,
        "ubigeo_no_catalogado_pct": 3.0, "dominio_inconsistente_pct": 2.0}
    return df.sample(frac=1, random_state=11).reset_index(drop=True)


def gen_clientes_cdc(df_clientes, pct=0.18):
    """Snapshot posterior del CRM -> alimenta la logica SCD Tipo 2 del DWH."""
    base = df_clientes.drop_duplicates("id_cliente").copy()
    n = len(base)
    cambia = rng.random(n) < pct
    cdc = base[cambia].copy()
    k = len(cdc)
    # atributos que cambian en el tiempo (los que exigen historizacion)
    cdc["segmento_comercial"] = np.where(rng.random(k) < 0.45,
                                         rng.choice(SEGMENTOS, k), cdc["segmento_comercial"])
    cdc["nivel_riesgo_kyc"] = np.where(rng.random(k) < 0.35,
                                       rng.choice(["BAJO", "MEDIO", "ALTO"], k), cdc["nivel_riesgo_kyc"])
    cdc["ubigeo"] = np.where(rng.random(k) < 0.20,
                             rng.choice([u[0] for u in UBIGEO], k), cdc["ubigeo"])
    cdc["estado_cliente"] = np.where(rng.random(k) < 0.15,
                                     rng.choice(["ACTIVO", "INACTIVO", "BLOQUEADO"], k), cdc["estado_cliente"])
    cdc["ingreso_declarado_pen"] = np.round(
        cdc["ingreso_declarado_pen"].astype(float) * rng.normal(1.06, 0.15, k), 2)
    cdc["fecha_extraccion"] = pd.Timestamp("2026-07-31")
    cdc["op_cdc"] = "U"
    return cdc.reset_index(drop=True)


# ============================================================================
# FUENTE 2 - CORE BANCARIO: cuentas
# ============================================================================
def gen_cuentas(df_clientes):
    cli = df_clientes.drop_duplicates("id_cliente")[["id_cliente", "segmento_comercial", "fecha_alta"]]
    n_extra = int(len(cli) * 0.35)
    extra = cli.sample(n_extra, random_state=13)
    base = pd.concat([cli, extra], ignore_index=True)
    n = len(base)

    prod = rng.choice(["CUENTA_AHORRO_SOLES", "CUENTA_AHORRO_DOLARES", "BILLETERA_DIGITAL",
                       "CUENTA_SUELDO", "CUENTA_NEGOCIO", "TARJETA_PREPAGO"],
                      n, p=[0.34, 0.08, 0.28, 0.14, 0.09, 0.07])
    moneda = np.where(prod == "CUENTA_AHORRO_DOLARES", "USD", "PEN")
    lim = np.select(
        [prod == "CUENTA_NEGOCIO", prod == "CUENTA_SUELDO", prod == "BILLETERA_DIGITAL"],
        [30000, 12000, 3000], default=8000).astype(float)

    df = pd.DataFrame({
        "id_cuenta": np.arange(9000001, 9000001 + n),
        "id_cliente": base["id_cliente"].values,
        "tipo_producto": prod,
        "moneda": moneda,
        "fecha_apertura": base["fecha_alta"].values,
        "limite_diario": lim,
        "estado_cuenta": rng.choice(["ACTIVA", "INACTIVA", "CERRADA", "BLOQUEADA"],
                                    n, p=[0.88, 0.07, 0.03, 0.02]),
        "saldo_actual": np.round(np.abs(rng.normal(1800, 3500, n)), 2),
        "fecha_extraccion": pd.Timestamp("2026-06-30"),
    })
    # defectos: codigos de moneda inconsistentes + saldos negativos + FK huerfana
    m = rng.random(n) < 0.05
    df.loc[m, "moneda"] = rng.choice(["SOLES", "S/", "pen", "PEN "], m.sum())
    m = rng.random(n) < 0.008
    df.loc[m, "saldo_actual"] = -df.loc[m, "saldo_actual"]
    m = rng.random(n) < 0.003
    df.loc[m, "id_cliente"] = rng.integers(900000, 999999, m.sum())  # cliente inexistente
    DEFECTOS_INYECTADOS["cuentas"] = {"moneda_no_iso_pct": 5.0, "saldo_negativo_pct": 0.8,
                                      "fk_cliente_huerfana_pct": 0.3}
    return df


# ============================================================================
# FUENTE 3 - SWITCH TRANSACCIONAL: transacciones (Parquet particionado)
# ============================================================================
def gen_transacciones(df_cuentas, df_clientes, n_tx, out_dir):
    """Genera transacciones mes a mes y escribe parquet particionado anio/mes."""
    cuentas = df_cuentas[df_cuentas.estado_cuenta.isin(["ACTIVA", "INACTIVA"])].copy()
    cli_map = df_clientes.drop_duplicates("id_cliente").set_index("id_cliente")
    cuentas = cuentas[cuentas.id_cliente.isin(cli_map.index)]
    cuentas = cuentas.reset_index(drop=True)

    # propension transaccional heterogenea (ley de potencia: pocos clientes, muchas tx)
    prop = rng.lognormal(0.0, 0.9, len(cuentas)); prop = prop / prop.sum()
    dev_map = construir_mapa_dispositivos(cli_map.index.to_numpy())
    ubig_cli = cli_map["ubigeo"].to_dict()
    riesgo_cli = cli_map["nivel_riesgo_kyc"].to_dict()

    meses = pd.date_range(FECHA_INI, FECHA_FIN, freq="MS")
    # estacionalidad: crecimiento + picos julio/diciembre (gratificaciones) y campanas
    growth = np.linspace(0.75, 1.35, len(meses))
    seas = np.array([1.15 if m.month in (7, 12) else (0.92 if m.month == 2 else 1.0) for m in meses])
    w = growth * seas; w = w / w.sum()
    n_por_mes = (w * n_tx).astype(int)

    mcc_cod = np.array([m[0] for m in MCC])
    mcc_riesgo = np.array([m[3] for m in MCC])
    p_mcc = np.array([0.16, 0.13, 0.08, 0.07, 0.06, 0.07, 0.06, 0.05, 0.02, 0.03, 0.03, 0.03, 0.06, 0.04, 0.11])
    p_mcc = p_mcc / p_mcc.sum()

    total, tx_fraude_ids, resumen = 0, [], []
    tx_id = 5_000_000_000

    for mi, mes in enumerate(meses):
        nm = n_por_mes[mi]
        if nm <= 0:
            continue
        ci = rng.choice(len(cuentas), size=nm, p=prop)
        c = cuentas.iloc[ci]
        id_cuenta = c["id_cuenta"].to_numpy()
        id_cliente = c["id_cliente"].to_numpy()
        moneda_cta = c["moneda"].to_numpy()

        # timestamp con patron horario realista (picos 12-14h y 18-21h)
        dias_mes = (mes + pd.offsets.MonthEnd(0)).day
        dia = rng.integers(1, dias_mes + 1, nm)
        hora_pool = np.concatenate([np.arange(24), np.array([12, 13, 13, 14, 18, 19, 19, 20, 20, 21])])
        hora = rng.choice(hora_pool, nm)
        minuto = rng.integers(0, 60, nm); seg = rng.integers(0, 60, nm)
        ts = (pd.to_datetime(dict(year=mes.year, month=mes.month, day=dia)) +
              pd.to_timedelta(hora, "h") + pd.to_timedelta(minuto, "m") + pd.to_timedelta(seg, "s"))

        tipo = rng.choice(TIPO_TX, nm, p=P_TIPO_TX)
        canal = np.select(
            [tipo == "RETIRO_ATM", tipo == "COMPRA_POS", tipo == "DEPOSITO_AGENTE", tipo == "COMPRA_ONLINE"],
            ["ATM", "POS", "AGENTE_CORRESPONSAL", "WEB"],
            default=rng.choice(["APP_MOBILE", "WEB", "API_PARTNER"], nm, p=[0.78, 0.15, 0.07]))

        # monto lognormal dependiente del tipo de transaccion
        mu = np.select(
            [tipo == "TRANSFERENCIA_INTERBANCARIA", tipo == "PAGO_SERVICIO", tipo == "RECARGA_CELULAR",
             tipo == "RETIRO_ATM", tipo == "DEPOSITO_AGENTE"],
            [5.4, 4.3, 2.6, 4.9, 5.2], default=4.1)
        monto = np.round(np.exp(rng.normal(mu, 0.85, nm)), 2)

        mcc_i = rng.choice(len(MCC), nm, p=p_mcc)
        mcc = mcc_cod[mcc_i]
        mcc = np.where(np.isin(tipo, ["COMPRA_POS", "COMPRA_ONLINE", "PAGO_SERVICIO", "RECARGA_CELULAR"]), mcc, "0000")

        ubig = np.array([ubig_cli.get(x, "150101") for x in id_cliente])
        coords = np.array([UBI_COORD.get(u, UBI_COORD["150101"]) for u in ubig])
        lat = coords[:, 0] + rng.normal(0, 0.03, nm)
        lon = coords[:, 1] + rng.normal(0, 0.03, nm)

        pais = np.where(rng.random(nm) < 0.015,
                        rng.choice(["USA", "CHL", "ESP", "MEX", "COL", "BRA"], nm), "PER")
        id_dispositivo = np.array([dev_map.get(int(x), _hash("OWN0")) for x in id_cliente])
        ip_hash = np.array([_hash(f"IP{x}") for x in rng.integers(0, 250000, nm)])

        # ---- INYECCION DE PATRONES DE FRAUDE (senal real que el modelo debe capturar)
        base_p = 0.0025
        p_fraude = np.full(nm, base_p)
        p_fraude *= np.where(pais != "PER", 6.0, 1.0)
        p_fraude *= np.where(np.isin(hora, [0, 1, 2, 3, 4]), 3.2, 1.0)
        p_fraude *= np.where(canal == "WEB", 2.1, 1.0)
        p_fraude *= (1 + (1 - mcc_riesgo[mcc_i]) * 2.5)
        p_fraude *= np.where(monto > np.quantile(monto, 0.985), 4.5, 1.0)
        p_fraude *= np.array([2.4 if riesgo_cli.get(x) == "ALTO" else 1.0 for x in id_cliente])
        _dev_compartido = np.array([1 if dev_map.get(int(x)) in _DEV_SHARED else 0 for x in id_cliente])
        p_fraude *= np.where(_dev_compartido == 1, 5.5, 1.0)
        es_fraude = rng.random(nm) < np.clip(p_fraude, 0, 0.5)

        estado = np.where(rng.random(nm) < 0.021, "RECHAZADA", "APROBADA")
        estado = np.where(rng.random(nm) < 0.004, "REVERSADA", estado)

        ids = np.arange(tx_id, tx_id + nm); tx_id += nm

        df = pd.DataFrame({
            "id_transaccion": ids,
            "id_cuenta": id_cuenta,
            "id_cliente": id_cliente,
            "timestamp_tx": ts.values,
            "tipo_transaccion": tipo,
            "canal": canal,
            "monto": monto,
            "moneda": moneda_cta,
            "mcc": mcc,
            "id_comercio": np.where(mcc != "0000",
                                    np.char.add("CM", rng.integers(1000, 99999, nm).astype(str)), None),
            "pais_operacion": pais,
            "latitud": np.round(lat, 5),
            "longitud": np.round(lon, 5),
            "id_dispositivo": id_dispositivo,
            "ip_hash": ip_hash,
            "estado_transaccion": estado,
            "id_contraparte": np.where(np.char.find(tipo.astype(str), "TRANSFERENCIA") >= 0,
                                       rng.integers(100001, 160000, nm).astype(str), None),
            "_es_fraude_real": es_fraude.astype(int),   # solo para generar la fuente 6; se elimina del bronze
        })

        # ---- DEFECTOS DE CALIDAD ------------------------------------------------
        m = rng.random(nm) < 0.004                       # 0.4% duplicados (reintento del switch)
        df = pd.concat([df, df[m]], ignore_index=True)
        m = rng.random(len(df)) < 0.002                  # 0.2% monto nulo
        df.loc[m, "monto"] = np.nan
        m = rng.random(len(df)) < 0.0015                 # 0.15% monto negativo
        df.loc[m, "monto"] = -df.loc[m, "monto"].abs()
        m = rng.random(len(df)) < 0.008                  # 0.8% timestamp con formato string sucio
        df["timestamp_tx"] = df["timestamp_tx"].astype("datetime64[ns]")

        tx_fraude_ids.append(df.loc[df._es_fraude_real == 1, ["id_transaccion", "timestamp_tx", "monto"]])
        df = df.drop(columns=["_es_fraude_real"])

        p = os.path.join(out_dir, "transacciones", f"anio={mes.year}", f"mes={mes.month:02d}")
        os.makedirs(p, exist_ok=True)
        # microsegundos: Spark 3.x no lee timestamps en nanosegundos (pandas >= 2 + pyarrow los escribe así)
        df.to_parquet(os.path.join(p, "part-0000.parquet"), index=False,
                      coerce_timestamps="us", allow_truncated_timestamps=True)
        total += len(df)
        resumen.append((str(mes.date()), len(df)))
        print(f"   . {mes.date()}  ->  {len(df):>9,} tx")

    DEFECTOS_INYECTADOS["transacciones"] = {"duplicados_pct": 0.4, "monto_nulo_pct": 0.2,
                                            "monto_negativo_pct": 0.15}
    return total, pd.concat(tx_fraude_ids, ignore_index=True), resumen


# ============================================================================
# FUENTE 4 - APP MOBILE: telemetria de dispositivo (JSON Lines semiestructurado)
# ============================================================================
def gen_eventos_dispositivo(df_clientes, n=400000, out_dir="."):
    cli = df_clientes.drop_duplicates("id_cliente")["id_cliente"].to_numpy()
    dev_map = construir_mapa_dispositivos(cli)
    ids = rng.choice(cli, n)
    dias = rng.integers(0, (FECHA_FIN - FECHA_INI).days, n)
    ts = FECHA_INI + pd.to_timedelta(dias, "D") + pd.to_timedelta(rng.integers(0, 86400, n), "s")

    path = os.path.join(out_dir, "eventos_dispositivo")
    os.makedirs(path, exist_ok=True)
    f = open(os.path.join(path, "eventos_app.jsonl"), "w", encoding="utf-8")
    so = rng.choice(["Android 13", "Android 14", "iOS 17", "iOS 18", "Android 12"], n,
                    p=[0.28, 0.24, 0.18, 0.12, 0.18])
    root = rng.random(n) < 0.021
    simswap = rng.random(n) < 0.006
    vpn = rng.random(n) < 0.045
    emul = rng.random(n) < 0.009
    tipo_ev = rng.choice(["LOGIN", "LOGIN_FALLIDO", "CAMBIO_CLAVE", "ALTA_BENEFICIARIO",
                          "CAMBIO_LIMITE", "ONBOARDING_BIOMETRICO", "LOGOUT"],
                         n, p=[0.52, 0.14, 0.06, 0.11, 0.05, 0.03, 0.09])
    for i in range(n):
        ev = {
            "event_id": f"EV{i:09d}",
            "id_cliente": int(ids[i]),
            "event_ts": ts[i].isoformat(),
            "event_type": str(tipo_ev[i]),
            "device": {
                "device_id": dev_map.get(int(ids[i]), _hash("OWN0")),
                "os": str(so[i]),
                "is_rooted": bool(root[i]),
                "is_emulator": bool(emul[i]),
                "app_version": f"{rng.integers(3,6)}.{rng.integers(0,20)}.{rng.integers(0,9)}",
            },
            "network": {"vpn_detected": bool(vpn[i]),
                        "ip_hash": _hash(f"IP{rng.integers(0,250000)}"),
                        "asn": int(rng.integers(6000, 65000))},
            "risk_signals": {"sim_swap_72h": bool(simswap[i]),
                             "biometric_ok": bool(rng.random() < 0.93)},
        }
        if rng.random() < 0.03:      # 3% eventos con esquema incompleto (schema drift real)
            ev.pop("risk_signals", None)
        f.write(json.dumps(ev, ensure_ascii=False) + "\n")
    f.close()
    DEFECTOS_INYECTADOS["eventos_dispositivo"] = {"schema_drift_pct": 3.0}
    return n


# ============================================================================
# FUENTE 5 y 6 - AML legado y disputas/chargebacks (etiquetas)
# ============================================================================
def gen_alertas_aml(df_clientes, n=25000):
    cli = df_clientes.drop_duplicates("id_cliente")
    alto = cli[cli.nivel_riesgo_kyc == "ALTO"]["id_cliente"].to_numpy()
    resto = cli["id_cliente"].to_numpy()
    ids = np.concatenate([rng.choice(alto, int(n * 0.45)) if len(alto) else np.array([]),
                          rng.choice(resto, n - int(n * 0.45))]).astype(int)
    dias = rng.integers(0, (FECHA_FIN - FECHA_INI).days, len(ids))
    fecha = FECHA_INI + pd.to_timedelta(dias, "D")
    regla = rng.choice(["R01_ESTRUCTURACION", "R02_UMBRAL_UIF_10K", "R03_PEP_ALTO_MONTO",
                        "R04_JURISDICCION_RIESGO", "R05_VELOCIDAD_ATIPICA", "R06_CUENTA_MULA",
                        "R07_CRIPTO_ALTO_RIESGO"], len(ids))
    estado = rng.choice(["CERRADA_DESCARTADA", "CERRADA_ROS", "EN_INVESTIGACION", "ESCALADA"],
                        len(ids), p=[0.78, 0.06, 0.12, 0.04])
    return pd.DataFrame({
        "id_alerta": [f"AML{i:07d}" for i in range(1, len(ids) + 1)],
        "id_cliente": ids,
        "fecha_alerta": fecha.date,
        "regla_disparada": regla,
        "monto_involucrado_pen": np.round(np.exp(rng.normal(8.6, 1.1, len(ids))), 2),
        "estado_investigacion": estado,
        "dias_resolucion": rng.integers(1, 120, len(ids)),
        "analista_asignado": rng.choice([f"ANL{i:03d}" for i in range(1, 41)], len(ids)),
        "fecha_extraccion": pd.Timestamp("2026-06-30"),
    })


def gen_disputas(tx_fraude):
    """Chargebacks: solo se detecta ~72% del fraude real y con lag (label delay)."""
    tx_fraude = tx_fraude.drop_duplicates("id_transaccion")
    det = tx_fraude.sample(frac=0.72, random_state=3).copy()
    lag = rng.integers(2, 75, len(det))
    det["fecha_confirmacion"] = pd.to_datetime(det["timestamp_tx"]) + pd.to_timedelta(lag, "D")
    det["tipo_fraude"] = rng.choice(
        ["SUPLANTACION_IDENTIDAD", "PHISHING_CREDENCIALES", "SIM_SWAP", "CUENTA_MULA",
         "TARJETA_NO_PRESENTE", "INGENIERIA_SOCIAL"], len(det), p=[.18, .27, .11, .14, .21, .09])
    det["monto_perdida_pen"] = np.round(det["monto"].fillna(0).abs() * rng.uniform(0.6, 1.0, len(det)), 2)
    det["canal_reclamo"] = rng.choice(["APP", "CALL_CENTER", "AGENCIA", "LIBRO_RECLAMACIONES"], len(det))
    det["id_caso"] = [f"DSP{i:08d}" for i in range(1, len(det) + 1)]
    return det[["id_caso", "id_transaccion", "fecha_confirmacion", "tipo_fraude",
                "monto_perdida_pen", "canal_reclamo"]]


# ============================================================================
# CATALOGOS
# ============================================================================
def gen_catalogos(out_dir):
    pd.DataFrame(UBIGEO, columns=["ubigeo", "departamento", "provincia", "distrito",
                                  "peso_poblacional", "indice_ingreso"]).to_csv(
        os.path.join(out_dir, "cat_ubigeo.csv"), index=False)
    pd.DataFrame(MCC, columns=["mcc", "descripcion_mcc", "rubro", "indice_confianza"]).to_csv(
        os.path.join(out_dir, "cat_mcc.csv"), index=False)

    f = pd.date_range(FECHA_INI, FECHA_FIN + pd.Timedelta(days=90), freq="D")
    tc = 3.72 + np.cumsum(rng.normal(0, 0.006, len(f)))
    pd.DataFrame({"fecha": f.date, "tc_compra": np.round(tc - 0.01, 4),
                  "tc_venta": np.round(tc + 0.01, 4), "fuente": "SBS"}).to_csv(
        os.path.join(out_dir, "cat_tipo_cambio.csv"), index=False)

    fer = ["2025-01-01", "2025-04-17", "2025-04-18", "2025-05-01", "2025-06-29", "2025-07-28",
           "2025-07-29", "2025-08-30", "2025-10-08", "2025-11-01", "2025-12-08", "2025-12-25",
           "2026-01-01", "2026-04-02", "2026-04-03", "2026-05-01", "2026-06-29"]
    pd.DataFrame({"fecha": fer, "nombre_feriado": "FERIADO_NACIONAL"}).to_csv(
        os.path.join(out_dir, "cat_feriados_pe.csv"), index=False)


# ============================================================================
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tx", type=int, default=2_000_000)
    ap.add_argument("--clientes", type=int, default=60_000)
    ap.add_argument("--eventos", type=int, default=400_000)
    ap.add_argument("--out", default="../02_datalake/bronze")
    a = ap.parse_args()
    out = os.path.abspath(a.out); os.makedirs(out, exist_ok=True)

    print("=" * 72); print(" RISKSTREAM | Generacion de fuentes operacionales"); print("=" * 72)

    print("\n[1/7] CRM  -> clientes")
    cli = gen_clientes(a.clientes)
    cli.to_csv(os.path.join(out, "crm_clientes.csv"), index=False)
    cdc = gen_clientes_cdc(cli)
    cdc.to_csv(os.path.join(out, "crm_clientes_cdc.csv"), index=False)
    print(f"   filas: {len(cli):,}  | CDC: {len(cdc):,}")

    print("\n[2/7] CORE -> cuentas")
    cta = gen_cuentas(cli)
    cta.to_csv(os.path.join(out, "core_cuentas.csv"), index=False)
    print(f"   filas: {len(cta):,}")

    print("\n[3/7] SWITCH -> transacciones (parquet particionado)")
    total_tx, tx_fraude, resumen = gen_transacciones(cta, cli, a.tx, out)
    print(f"   TOTAL: {total_tx:,} transacciones")

    print("\n[4/7] APP -> eventos de dispositivo (jsonl)")
    n_ev = gen_eventos_dispositivo(cli, a.eventos, out)
    print(f"   filas: {n_ev:,}")

    print("\n[5/7] AML legado -> alertas")
    aml = gen_alertas_aml(cli); aml.to_csv(os.path.join(out, "aml_alertas.csv"), index=False)
    print(f"   filas: {len(aml):,}")

    print("\n[6/7] DISPUTAS -> etiquetas de fraude confirmado")
    dsp = gen_disputas(tx_fraude); dsp.to_csv(os.path.join(out, "disputas_chargebacks.csv"), index=False)
    print(f"   filas: {len(dsp):,}  (tasa fraude real {len(tx_fraude)/total_tx*100:.3f}%)")

    print("\n[7/7] Catalogos")
    gen_catalogos(out)

    meta = {"generado": datetime.now().isoformat(), "seed": SEED,
            "periodo": [str(FECHA_INI.date()), str(FECHA_FIN.date())],
            "volumetria": {"clientes": len(cli), "cuentas": len(cta), "transacciones": total_tx,
                           "eventos_dispositivo": n_ev, "alertas_aml": len(aml), "disputas": len(dsp)},
            "defectos_inyectados": DEFECTOS_INYECTADOS}
    with open(os.path.join(out, "_manifiesto_generacion.json"), "w") as fh:
        json.dump(meta, fh, indent=2, ensure_ascii=False)
    print("\nOK -> bronze en:", out)


if __name__ == "__main__":
    main()
