# Marco de Gobierno de Datos — Proyecto RiskStream

**Entidad:** fintech de pagos peruana (caso de uso del Trabajo de Fin de Programa)
**Marco de referencia:** DAMA-DMBOK v2
**Marco normativo aplicable:** Ley N.° 29733 y D.S. 003-2013-JUS · Ley N.° 26702 (Art. 140, secreto bancario) · Resolución SBS N.° 2660-2015 (LA/FT) · Circular SBS G-140-2009 (seguridad de la información) · Ley N.° 31814 (uso responsable de IA)

---

## 1. Por qué el gobierno de datos es el núcleo de este proyecto, no un anexo

En un caso de fraude y AML, un dato mal gobernado no produce un reporte feo: produce una multa. Tres consecuencias concretas que este marco previene:

| Falla de gobierno | Consecuencia regulatoria o económica |
|---|---|
| PII expuesta en la capa analítica | Multa APDP hasta 100 UIT (≈ S/ 535,000 en 2026) |
| Score de fraude sin trazabilidad ni derecho de revisión | Incumplimiento del Art. 22 de la Ley 29733 (decisiones automatizadas) |
| Etiqueta de fraude inconsistente entre sistemas | Modelo entrenado con ruido → pérdidas por falsos negativos |
| Alerta AML sin linaje auditable | Observación en visita de inspección SBS |
| Retención indefinida de geolocalización | Incumplimiento del principio de proporcionalidad (Art. 6) |

---

## 2. Estructura organizacional del gobierno

```
                    COMITÉ DE GOBIERNO DE DATOS
        (Gerente General · CRO · CTO · Oficial de Cumplimiento · DPO)
                    Frecuencia: mensual · Decide: políticas, excepciones, presupuesto
                                    │
                    DATA GOVERNANCE OFFICE (DGO)
        Rol operativo: mantiene catálogo, reglas de calidad, linaje y métricas
                                    │
        ┌───────────────┬───────────┴────────┬──────────────────┐
   DATA OWNERS      DATA STEWARDS      DATA ENGINEERS      DATA CONSUMERS
   (gerencias:      (expertos de       (construyen y       (analistas, riesgo,
   dueñas del       dominio: definen   operan el           comercial, modelos)
   dato, aprueban   reglas y           lakehouse)
   accesos)         resuelven          
                    excepciones)       
```

### Matriz RACI por proceso

| Proceso | Data Owner | Data Steward | Data Engineer | DGO | Oficial Cumplimiento |
|---|---|---|---|---|---|
| Definir regla de calidad | A | R | C | C | I |
| Ejecutar pipeline ETL | I | I | R | A | I |
| Aprobar acceso a dato RESTRINGIDO | A | C | I | R | C |
| Clasificar nuevo activo de datos | A | R | C | R | C |
| Resolver registro en cuarentena | A | R | C | I | I |
| Aprobar cambio de umbral del score de fraude | C | C | R | I | **A** |
| Atender solicitud ARCO del titular | A | R | C | R | I |
| Reportar incidente de datos personales a la APDP | I | C | C | R | A |

*R = Responsable de ejecutar · A = Aprueba y rinde cuentas · C = Consultado · I = Informado*

---

## 3. Las seis dimensiones de calidad implementadas

El motor de reglas (`06_gobierno/reglas_calidad.json`, ejecutado por `etl_01`) evalúa 16 reglas sobre las 6 dimensiones DAMA. Cada regla declara umbral, severidad y acción automática.

| Dimensión DAMA | Reglas | Ejemplo implementado | Acción si falla |
|---|---|---|---|
| **Completitud** | DQ003, DQ020, DQ030 | Monto de transacción no nulo | RECHAZAR |
| **Validez** | DQ001, DQ002, DQ006, DQ021, DQ023 | Nivel KYC ∈ {BAJO, MEDIO, ALTO} | RECHAZAR |
| **Consistencia** | DQ005, DQ010, DQ022 | Moneda normalizada a ISO-4217 | CORREGIR |
| **Exactitud** | DQ011, DQ024 | Coordenadas dentro del bounding box nacional | ALERTAR |
| **Unicidad** | DQ007 | `id_cliente` único tras deduplicación | RECHAZAR |
| **Integridad** | DQ012 | Toda cuenta referencia un cliente existente | CUARENTENA |
| **Oportunidad** | DQ031 | Latencia de ingesta dentro de la ventana | ALERTAR |

### Escalamiento por severidad

```
BLOQUEANTE → el lote no se promueve a Silver. Se notifica al Data Owner en < 15 min.
ALTA       → registros a cuarentena; el lote continúa. SLA de remediación: 24 h.
MEDIA      → se marca dq_flags, el registro pasa. SLA: 5 días hábiles.
BAJA       → se registra en gov.resultados_calidad para tendencia mensual.
```

Cada registro que sobrevive lleva un `dq_score` de 0 a 100. La capa Gold expone ese score, de modo que un analista puede excluir registros de baja calidad de un análisis crítico sin tener que reconstruir el pipeline.

---

## 4. Clasificación de la información y protección de PII

Cuatro niveles, con técnica de protección obligatoria por nivel:

| Nivel | Definición | Técnica obligatoria | Ejemplo en el modelo |
|---|---|---|---|
| PÚBLICO | Divulgable sin restricción | Ninguna | Catálogo MCC, ubigeo INEI |
| INTERNO | Uso interno, sin dato personal | Control de acceso por rol | `dq_score`, `sk_cliente` |
| CONFIDENCIAL | Dato personal simple | Enmascaramiento | `documento_masked`, email |
| RESTRINGIDO | Dato sensible, financiero o de investigación | Tokenización + cifrado + doble control | Documento completo, ingreso, `flag_pep`, `score_riesgo` |

### Decisión de diseño: la PII nunca cruza a la capa analítica

El pipeline aplica **tokenización con sal en la frontera Bronze → Silver**, no en la de consumo. Consecuencias:

- `silver.clientes` guarda `documento_token` (SHA-256 con sal gestionada en KMS, rotación trimestral) y `documento_masked` (últimos 4 dígitos). El documento completo nunca sale de Bronze, que tiene cifrado en reposo y acceso restringido a 3 cuentas de servicio.
- El ingreso exacto se sustituye por `banda_ingreso` en `gold.dim_cliente`. El analista comercial puede segmentar sin conocer la cifra del titular: **minimización efectiva, no declarativa**.
- El token permite hacer joins entre sistemas y detectar duplicados sin re-identificar. Es la diferencia entre anonimizar (irreversible, inutiliza el dato) y seudonimizar (Art. 2.17: reversible solo con la sal, que está fuera del lakehouse).

### Ciclo de vida y retención

| Categoría | Retención | Fundamento |
|---|---|---|
| Datos de identificación del cliente | 120 meses tras cierre de relación | Ley 26702, Art. 183 |
| Transacciones y alertas AML | 120 meses | Res. SBS 2660-2015, Art. 55 |
| Geolocalización | 24 meses | Proporcionalidad (Art. 6, Ley 29733) |
| Eventos de dispositivo / IP | 18 meses | Interés legítimo acotado |
| Score de riesgo | 60 meses | Auditabilidad de decisión automatizada |

Vencido el plazo, un job de purga elimina el registro de Bronze y Silver, y conserva en Gold únicamente el agregado no re-identificable.

---

## 5. Linaje y trazabilidad

`gov.linaje` registra las 10 transformaciones del pipeline con origen, destino, tipo y proceso. Con eso se responde en segundos la pregunta que toda auditoría hace:

> *"Esta transacción fue bloqueada por el score. ¿De dónde salió cada componente de ese score y quién aprobó la regla?"*

```
crm_clientes.numero_documento
     └─[L01: tokenización SHA-256+sal]→ silver.clientes.documento_token
             └─[L05: SCD Tipo 2, hash de atributos]→ gold.dim_cliente.sk_cliente
                     └─[L06: ASOF JOIN temporal]→ gold.fact_transaccion.sk_cliente
                             └─[L09: ventanas Spark]→ gold.feature_store_tx
                                     └─[L10: reglas ponderadas]→ score_riesgo → decisión
```

Complementan el linaje dos bitácoras: `gov.bitacora_ejecucion` (todo lote deja huella de duración, filas leídas/escritas/en cuarentena) y `gov.resultados_calidad` (histórico de conformidad por regla y por lote, base del tablero de tendencia de calidad).

---

## 6. Ética algorítmica y decisiones automatizadas

El Art. 22 de la Ley 29733 y la Ley 31814 exigen que una persona pueda impugnar una decisión automatizada. El diseño lo soporta con tres controles:

1. **Score explicable por construcción.** El baseline es una suma de reglas ponderadas, no una caja negra. Ante un reclamo se reconstruye exactamente qué factores sumaron puntos y cuántos.
2. **La automatización no bloquea sola.** Solo la banda CRÍTICO bloquea; ALTO desafía con OTP y MEDIO solo monitorea. La fricción se gradúa según el riesgo.
3. **Auditoría de sesgo trimestral.** Se mide la tasa de bloqueo por departamento, rango etario y banda de ingreso. Si un grupo protegido supera 1.3× la tasa promedio, la regla responsable se revisa en el Comité. Es un riesgo real: features geográficas pueden penalizar sistemáticamente a usuarios de regiones con menor densidad de puntos de atención.

---

## 7. Métricas de gobierno (tablero mensual del DGO)

| Indicador | Fórmula | Meta |
|---|---|---|
| Índice de calidad global | Promedio ponderado de `pct_conformidad` | ≥ 97% |
| Cobertura del catálogo | Campos catalogados / campos totales en Gold | 100% |
| Registros en cuarentena sin resolver | Conteo con antigüedad > SLA | 0 |
| Cobertura de linaje | Activos Gold con linaje trazado a origen | 100% |
| Tiempo de atención ARCO | Días desde solicitud hasta respuesta | ≤ 20 días hábiles (legal) |
| Accesos a datos RESTRINGIDOS sin aprobación vigente | Conteo mensual | 0 |
| Deriva de calidad | Variación mes a mes del índice global | < 2 pp |
