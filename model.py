"""Modelo de lectura: nunca escribe en las fuentes ni cruza por nombres."""
from __future__ import annotations

from dataclasses import dataclass
import re
import unicodedata
import warnings
import pandas as pd
from interventions import EMPTY_HEADER, link_interventions, attach_interventions
from surveys import SurveyDataset, build_surveys
from payments import build_payments

# El backend de strings de Pandas 3 usa arrays de extensiÃ³n que son muy lentos
# para los cruces repetidos (isin/map) de este tablero. Las columnas se tratan
# como texto ordinario en toda la aplicaciÃ³n, por lo que object es equivalente
# y reduce considerablemente la latencia de armado del modelo.
with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    try:
        pd.options.future.infer_string = False
    except (AttributeError, KeyError):
        pass

UNKNOWN = "Sin información"
NO_BARRIO = "Sin barrio vinculado"
MIN_CONSUMPTION = 100
USER_TENURE_ORDER = [
    "Alta en último bimestre",
    "Alta previa · hasta 6 meses",
    "7–12 meses",
    "1–2 años",
    "Más de 2 años",
    "Alta posterior al período",
    "Sin fecha de alta",
]
PASE_FILTER_LABELS = {
    "BLANDO": "PASE blando",
    "DURO": "PASE duro",
    "No es PASE": "No es PASE",
}
DEBT_BUCKETS = {
    "Vdo 30 días": "deuda_30",
    "Vdo 30-60": "deuda_30_60",
    "Vdo 60-90": "deuda_60_90",
    "Vdo 90-120": "deuda_90_120",
    "Vdo 120-270": "deuda_120_270",
    "Vdo 270 días": "deuda_270_mas",
}
DEBT_STATUS_LABELS = {
    "SUSP": "Suspendido",
    "CONE": "Conectado",
    "CORT": "Corte",
    "AVIS": "Aviso de corte",
}
FINANCIAL_STATUS_ORDER = [
    "Al día",
    "En plan de pago",
    "Recuperable",
    "Moroso",
    "Crónico",
    "Difícil recupero",
    "Sin datos",
]
DEBTOR_FINANCIAL_STATUSES = set(FINANCIAL_STATUS_ORDER[1:-1])


def pase_filter_label(value):
    return PASE_FILTER_LABELS.get(value, value)


def filter_household_survey_status(users, choice):
    """Filtra usuarios según tengan al menos una encuesta residencial vinculada."""
    if choice == "Todos":
        return users
    expected = {"Sí": True, "No": False}
    if choice not in expected:
        raise ValueError(f"Estado de encuesta desconocido: {choice}")
    linked = pd.to_numeric(users["encuestas_vinculadas"], errors="coerce").fillna(0).gt(0)
    return users.loc[linked.eq(expected[choice])]


def critical_consumption(median, latest):
    reasons = []
    if pd.notna(median) and median > 1000:
        reasons.append("Mediana")
    if pd.notna(latest) and latest > 1000:
        reasons.append("Último")
    return " y ".join(reasons) if reasons else "—"


def consumption_type(median, latest, readings_count):
    """Clasificación semafórica del usuario dentro de la ventana seleccionada."""
    if critical_consumption(median, latest) != "—":
        return "Consumo crítico"
    if pd.notna(latest):
        return "Consumo bajo" if latest < MIN_CONSUMPTION else "Consumo normal"
    return "Sin dato reciente" if readings_count else "Sin historial"


def general_consumption_trend(history, periods):
    """Linear fit to all eligible user history, without extrapolation."""
    eligible = history.loc[history.consumo.ge(MIN_CONSUMPTION)].dropna(subset=["periodo","consumo"]).sort_values("periodo")
    dates = pd.DatetimeIndex(periods)
    empty = pd.Series(float("nan"),index=dates,dtype=float)
    if eligible.periodo.nunique() < 2:
        return empty
    x = eligible.periodo.dt.year*12 + eligible.periodo.dt.month
    y = eligible.consumo
    centered = x - x.mean()
    slope = (centered*(y-y.mean())).sum() / (centered**2).sum()
    predicted = pd.Series(y.mean()+slope*(dates.year*12+dates.month-x.mean()),index=dates,dtype=float)
    return predicted.where((dates >= eligible.periodo.min()) & (dates <= eligible.periodo.max()))


HEADERS = {
    "usuarios": ["Usua_ID", "NIS", "Categoría", "Uso", "Programa", "Departamento por poligono", "id_renabap por poligono", "Hogares Sin Gas"],
    "usuarios_alta": ["Usua_ID", "Alta"],
    "gps": ["Usua_ID", "NIS", "Subt_coord", "Sibt_coord"],
    "consumo": ["Usua_ID", "Bimestre", "Consumo"],
    "deuda": ["usuario id", "Estado", *DEBT_BUCKETS, "Subtotal II"],
    "deuda_comprobantes": ["Id usuario", "Comp deuda"],
    "barrios": ["Tipo de barrio", "Ingresó en PASE", "Situacion PASE", "Es barrio renabap?", "id renabap", "nombre del barrio", "viviendas", "departamento", "localidad"],
}


class DataError(ValueError):
    pass


def identifier(value):
    if value is None or pd.isna(value):
        return ""
    return re.sub(r"\.0$", "", str(value).strip())


def text(value):
    return "" if value is None or pd.isna(value) else str(value).strip()


def fold(value):
    return "".join(c for c in unicodedata.normalize("NFD", text(value).lower()) if unicodedata.category(c) != "Mn")


def number(value):
    if isinstance(value, (int, float)):
        return float(value)
    s = text(value).replace("\u00a0", "").replace(" ", "")
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")
    return pd.to_numeric(s, errors="coerce")


def active_payment_plan(value):
    """Reconoce solo marcas afirmativas explícitas; no infiere planes desde pagos."""
    return fold(value) in {"si", "1", "true", "activo", "activa", "x", "en plan de pago"}


def classify_financial_status(row):
    """Aplica la regla acordada según antigüedad, plan y estado del suministro."""
    if active_payment_plan(row.get("plan_pago")):
        return "En plan de pago"
    if row.get("deuda_270_mas", 0) > 0:
        if row.get("estado_codigo") in {"CONE", "AVIS"}:
            return "Crónico"
        if row.get("estado_codigo") in {"CORT", "SUSP"}:
            return "Difícil recupero"
        return "Sin datos"
    if row.get("deuda_90_120", 0) > 0 or row.get("deuda_120_270", 0) > 0:
        return "Moroso"
    if row.get("deuda_30", 0) > 0 or row.get("deuda_30_60", 0) > 0 or row.get("deuda_60_90", 0) > 0:
        return "Recuperable"
    return "Al día"


MONTHS = {"ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6, "jul": 7, "ago": 8, "sep": 9, "oct": 10, "nov": 11, "dic": 12}


def period(value):
    """Las fuentes muestran mmm-aa; no interpretar sus seriales como fechas."""
    s = fold(value)
    match = re.fullmatch(r"([a-z]{3})[- /](\d{2}|\d{4})", s)
    if match and match[1] in MONTHS:
        year = int(match[2])
        year = 2000 + year if year < 100 else year
        return pd.Timestamp(year, MONTHS[match[1]], 1)
    match = re.fullmatch(r"(\d{4})-(\d{2})(?:-\d{2})?", s)
    if match:
        return pd.to_datetime(s, errors="coerce").to_period("M").to_timestamp() if not pd.isna(pd.to_datetime(s, errors="coerce")) else pd.NaT
    return pd.NaT


def label_period(value):
    if pd.isna(value):
        return UNKNOWN
    names = list(MONTHS)
    end = value + pd.DateOffset(months=1)
    return f"{names[value.month - 1]}-{str(value.year)[-2:]} / {names[end.month - 1]}-{str(end.year)[-2:]}"


def user_date(value):
    """Parse user start dates, prioritizing the source's day/month/year format."""
    if value is None or pd.isna(value) or not text(value):
        return pd.NaT
    if isinstance(value, (pd.Timestamp,)):
        return value.normalize()
    if isinstance(value, (int, float)) and 20000 <= float(value) <= 80000:
        return (pd.Timestamp("1899-12-30") + pd.to_timedelta(float(value), unit="D")).normalize()
    source = text(value)
    # La fuente actual usa día/mes/año. Se conserva compatibilidad con fechas
    # históricas inequívocas en mes/día/año (por ejemplo, 12/31/2025).
    for date_format in ("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y", "%m/%d/%Y", "%m/%d/%y"):
        parsed = pd.to_datetime(source, format=date_format, errors="coerce")
        if pd.notna(parsed):
            return parsed.normalize()
    return pd.NaT


def user_tenure_snapshot(users, period_start):
    """Classify user tenure at the close of a consumed two-month period."""
    result = users.copy()
    result["fecha_alta"] = pd.to_datetime(result.get("fecha_alta"), errors="coerce")
    if pd.isna(period_start):
        result["antiguedad_meses"] = float("nan")
        result["antiguedad_grupo"] = "Sin período de referencia"
        result["alta_en_ultimo_bimestre"] = False
        return result
    start = pd.Timestamp(period_start).normalize()
    end = start + pd.DateOffset(months=2) - pd.Timedelta(days=1)
    dates = result.fecha_alta
    known_as_of = dates.notna() & dates.le(end)
    months = (end.year - dates.dt.year) * 12 + end.month - dates.dt.month - dates.dt.day.gt(end.day).astype("Int64")
    result["antiguedad_meses"] = months.where(known_as_of).astype("Float64")
    result["alta_en_ultimo_bimestre"] = dates.between(start, end, inclusive="both").fillna(False)
    group = pd.Series("Sin fecha de alta", index=result.index, dtype="object")
    group.loc[dates.gt(end)] = "Alta posterior al período"
    group.loc[known_as_of & result.antiguedad_meses.gt(24)] = "Más de 2 años"
    group.loc[known_as_of & result.antiguedad_meses.between(13, 24)] = "1–2 años"
    group.loc[known_as_of & result.antiguedad_meses.between(7, 12)] = "7–12 meses"
    group.loc[known_as_of & result.antiguedad_meses.le(6)] = "Alta previa · hasta 6 meses"
    group.loc[result.alta_en_ultimo_bimestre] = "Alta en último bimestre"
    result["antiguedad_grupo"] = pd.Categorical(group, categories=USER_TENURE_ORDER, ordered=True)
    return result


def format_tenure(months):
    if pd.isna(months):
        return UNKNOWN
    total = max(0, int(months))
    years, remainder = divmod(total, 12)
    if years and remainder:
        return f"{years} {'año' if years == 1 else 'años'} y {remainder} {'mes' if remainder == 1 else 'meses'}"
    if years:
        return f"{years} {'año' if years == 1 else 'años'}"
    return f"{remainder} {'mes' if remainder == 1 else 'meses'}"


def frame(rows, key):
    if not rows:
        raise DataError(f"La fuente {key} está vacía.")
    headers = [text(h) for h in rows[0]]
    missing = set(HEADERS[key]) - set(headers)
    if missing:
        raise DataError(f"Faltan columnas en {key}: {', '.join(sorted(missing))}.")
    if len(headers) != len(set(headers)):
        raise DataError(f"Hay encabezados repetidos en {key}.")
    values = [list(r) + [None] * (len(headers) - len(r)) for r in rows[1:] if any(text(v) for v in r)]
    if any(len(r) > len(headers) for r in values):
        raise DataError(f"Hay filas con más columnas que encabezados en {key}.")
    return pd.DataFrame(values, columns=headers)


def unique_key(df, key, source):
    if df[key].eq("").any():
        raise DataError(f"Hay identificadores vacíos en {source}; corregir antes de consultar.")
    if df[key].duplicated().any():
        raise DataError(f"Hay identificadores repetidos en {source}; el cruce duplicaría los resultados.")


@dataclass
class Dataset:
    users: pd.DataFrame
    consumption: pd.DataFrame
    neighborhoods: pd.DataFrame
    quality: pd.DataFrame
    issues: dict[str, pd.DataFrame]
    raw_counts: dict[str, int]
    interventions: pd.DataFrame
    intervention_incomplete: pd.DataFrame
    surveys: SurveyDataset
    payments: pd.DataFrame


def build_dataset(raw):
    frames = {key: frame(raw[key], key) for key in HEADERS}
    u, c, g, b = [frames[k].copy() for k in ("usuarios", "consumo", "gps", "barrios")]
    altas = frames["usuarios_alta"].copy()
    debt = frames["deuda"].copy()
    debt_receipts = frames["deuda_comprobantes"].copy()
    counts = {key: max(len(rows) - 1, 0) for key, rows in raw.items()}
    counts.update({key: len(values) for key, values in frames.items()})
    for df in (u, c, g):
        df["Usua_ID"] = df["Usua_ID"].map(identifier)
    debt["usuario id"] = debt["usuario id"].map(identifier)
    debt_receipts["Id usuario"] = debt_receipts["Id usuario"].map(identifier)
    for df in (u, g):
        df["NIS"] = df["NIS"].map(identifier)
    u["id_renabap por poligono"] = u["id_renabap por poligono"].map(identifier)
    b["id renabap"] = b["id renabap"].map(identifier)
    for df, col, name in ((u, "Usua_ID", "Usuarios general"), (g, "Usua_ID", "Usuarios GPS"), (b, "id renabap", "Barrios"), (debt, "usuario id", "Deuda"), (debt_receipts, "Id usuario", "Comprobantes de deuda")):
        unique_key(df, col, name)

    b = b.rename(columns={"id renabap": "renabap", "nombre del barrio": "barrio", "localidad": "localidad", "departamento": "departamento_barrio", "Ingresó en PASE": "pase_barrio", "Tipo de barrio": "tipo_pase", "Situacion PASE": "situacion_pase", "Es barrio renabap?": "es_renabap", "viviendas": "viviendas_estimadas"})
    for col in ("barrio", "localidad", "departamento_barrio", "pase_barrio", "tipo_pase", "situacion_pase", "es_renabap"):
        b[col] = b[col].map(text).replace("", UNKNOWN)
    b["tipo_pase_original"] = b.tipo_pase
    b["tipo_pase"] = b.tipo_pase.map(lambda value: {"blando": "BLANDO", "duro": "DURO"}.get(fold(value), "No es PASE"))
    b["viviendas_estimadas"] = b["viviendas_estimadas"].map(number)
    u = u.rename(columns={"Usua_ID": "usuario_id", "NIS": "nis", "Categoría": "categoria", "Uso": "uso", "Programa": "programa", "Departamento por poligono": "departamento_usuario", "id_renabap por poligono": "renabap", "Hogares Sin Gas": "gas_fuente"})
    for col in ("categoria", "programa", "uso", "departamento_usuario"):
        u[col] = u[col].map(text).map(identifier).replace("", UNKNOWN)
    u["programa_grupo"] = u.programa.map(lambda v: UNKNOWN if v == UNKNOWN else "300" if v == "300" else "No 300")
    u["gas"] = u["gas_fuente"].map(lambda v: "Sin gas" if fold(v) == "sin gas" else UNKNOWN if not text(v) else text(v))
    debt["estado_codigo"] = debt.Estado.map(text).str.upper()
    for source, target in DEBT_BUCKETS.items():
        debt[target] = debt[source].map(number).fillna(0.0)
    debt["deuda_subtotal_ii"] = debt["Subtotal II"].map(number).fillna(0.0)
    comp_deuda_source = next((column for column in debt.columns if fold(column) in {"comp deuda", "comp. deuda"}), None)
    debt["comp_deuda"] = debt[comp_deuda_source].map(number) if comp_deuda_source else float("nan")
    debt_receipts["comp_deuda_comprobantes"] = debt_receipts["Comp deuda"].map(number)
    debt_columns = list(DEBT_BUCKETS.values())
    debt["deuda_30_mas"] = debt[debt_columns].sum(axis=1)
    debt["deuda_60_mas"] = debt[["deuda_60_90", "deuda_90_120", "deuda_120_270", "deuda_270_mas"]].sum(axis=1)
    positive_debt = debt[debt_columns].clip(lower=0)
    debt["deuda_positiva_bruta"] = positive_debt.sum(axis=1)
    debt["deuda_90_mas"] = positive_debt[["deuda_90_120", "deuda_120_270", "deuda_270_mas"]].sum(axis=1)
    debt["deuda_90_mas_pct"] = (
        debt.deuda_90_mas.div(debt.deuda_positiva_bruta.where(debt.deuda_positiva_bruta.gt(0))).mul(100)
    )
    plan_source = next((column for column in debt.columns if fold(column) in {"plan de pago", "tiene plan de pago", "en plan de pago", "plan pago"}), None)
    debt["plan_pago"] = debt[plan_source] if plan_source else ""
    debt["tiene_plan_pago"] = debt.plan_pago.map(active_payment_plan)
    debt["estado_deuda"] = debt.apply(classify_financial_status, axis=1)
    debt["tiene_deuda"] = debt.estado_deuda.isin(DEBTOR_FINANCIAL_STATUSES)
    debt["estado_suministro"] = debt.estado_codigo.map(lambda code: DEBT_STATUS_LABELS.get(code, code or UNKNOWN))
    debt["diferencia_subtotal"] = debt.deuda_30_mas - debt.deuda_subtotal_ii
    debt_without_user = debt.loc[~debt["usuario id"].isin(u.usuario_id)].copy()
    debt_receipts_without_user = debt_receipts.loc[~debt_receipts["Id usuario"].isin(u.usuario_id)].copy()
    debt_bad_subtotal = debt.loc[debt.diferencia_subtotal.abs().gt(0.02)].copy()
    debt_negative = debt.loc[debt.deuda_30_mas.lt(0)].copy()
    debt_map = debt.loc[debt["usuario id"].isin(u.usuario_id), ["usuario id", "estado_codigo", "estado_suministro", "estado_deuda", *debt_columns, "deuda_subtotal_ii", "deuda_30_mas", "deuda_60_mas", "deuda_positiva_bruta", "deuda_90_mas", "deuda_90_mas_pct", "comp_deuda", "tiene_plan_pago", "tiene_deuda"]].rename(columns={"usuario id": "usuario_id"})
    debt_map["deuda_fuente_disponible"] = True
    u = u.merge(debt_map, on="usuario_id", how="left", validate="one_to_one")
    receipt_map = debt_receipts[["Id usuario", "comp_deuda_comprobantes"]].rename(columns={"Id usuario": "usuario_id"})
    u = u.merge(receipt_map, on="usuario_id", how="left", validate="one_to_one")
    u["comp_deuda"] = u.comp_deuda.combine_first(u.pop("comp_deuda_comprobantes"))
    u["deuda_fuente_disponible"] = u.deuda_fuente_disponible.fillna(False).astype(bool)
    u["estado_deuda"] = u.estado_deuda.fillna("Sin datos")
    u["tiene_plan_pago"] = u.tiene_plan_pago.fillna(False).astype(bool)
    u["tiene_deuda"] = u.estado_deuda.isin(DEBTOR_FINANCIAL_STATUSES)
    u["deuda_60_mas"] = u.deuda_60_mas.fillna(0.0)
    u["estado_suministro"] = u.estado_suministro.fillna(UNKNOWN)
    altas = altas.rename(columns={"Usua_ID": "usuario_id", "Alta": "alta_fuente"})
    altas["usuario_id"] = altas.usuario_id.map(identifier)
    altas["alta_fuente"] = altas.alta_fuente.map(text)
    altas["fecha_alta"] = altas.alta_fuente.map(user_date)
    altas_invalidas = altas.loc[altas.usuario_id.ne("") & altas.alta_fuente.ne("") & altas.fecha_alta.isna()].copy()
    altas_validas = altas.loc[altas.usuario_id.ne("") & altas.fecha_alta.notna(), ["usuario_id", "fecha_alta"]].drop_duplicates()
    fechas_por_usuario = altas_validas.groupby("usuario_id").fecha_alta.nunique()
    altas_conflictivas_ids = fechas_por_usuario.loc[fechas_por_usuario.gt(1)].index
    altas_conflictivas = altas.loc[altas.usuario_id.isin(altas_conflictivas_ids)].copy()
    mapa_altas = altas_validas.loc[~altas_validas.usuario_id.isin(altas_conflictivas_ids)].drop_duplicates("usuario_id")
    altas_sin_usuario = altas.loc[altas.usuario_id.ne("") & ~altas.usuario_id.isin(u.usuario_id)].copy()
    u = u.merge(mapa_altas, on="usuario_id", how="left", validate="one_to_one")
    unknown_b = u.loc[u.renabap.ne("") & ~u.renabap.isin(b.renabap)].copy()
    u = u.merge(b, on="renabap", how="left", validate="many_to_one", indicator="barrio_cruce")
    u["barrio_vinculado"] = u.barrio_cruce.eq("both")
    u["barrio"] = u.barrio.fillna(NO_BARRIO)
    u["barrio_etiqueta"] = u.apply(lambda r: f"{r.barrio} · {r.localidad} · {r.renabap}" if r.barrio_vinculado else NO_BARRIO, axis=1)
    for col in ("localidad", "pase_barrio", "tipo_pase"):
        u[col] = u[col].fillna("No es PASE" if col == "tipo_pase" else UNKNOWN)
    u["departamento"] = u.departamento_barrio.fillna(u.departamento_usuario).replace("", UNKNOWN)

    g = g.rename(columns={"Usua_ID": "usuario_id", "NIS": "nis_gps", "Subt_coord": "longitud", "Sibt_coord": "latitud"})
    for col in ("longitud", "latitud"):
        g[col] = g[col].map(number)
    g["gps_valido"] = g.latitud.between(-90, 90) & g.longitud.between(-180, 180) & ~(g.latitud.eq(0) & g.longitud.eq(0))
    invalid_g = g.loc[~g.gps_valido].copy()
    u = u.merge(g, on="usuario_id", how="left", validate="one_to_one")
    u["tiene_gps"] = u.gps_valido.fillna(False).astype(bool)
    u["nis_repetido"] = u.nis.ne("") & u.nis.duplicated(keep=False)

    c = c.rename(columns={"Usua_ID": "usuario_id", "Bimestre": "bimestre_fuente", "Consumo": "consumo_fuente"})
    c["periodo_facturado"] = c.bimestre_fuente.map(period)
    c["periodo"] = c.periodo_facturado - pd.DateOffset(months=2)
    c["consumo"] = c.consumo_fuente.map(number)
    duplicate_c = c.duplicated(["usuario_id", "periodo"], keep=False)
    invalid_c = c.periodo.isna() | c.consumo.isna() | c.consumo.lt(0) | c.usuario_id.eq("") | duplicate_c
    excluded_c = c.loc[invalid_c].copy()
    orphan_c = c.loc[~c.usuario_id.isin(u.usuario_id)].copy()
    c = c.loc[~invalid_c & c.usuario_id.isin(u.usuario_id)].copy()
    c = c.sort_values(["periodo", "usuario_id"]).reset_index(drop=True)
    u["tiene_consumo"] = u.usuario_id.isin(c.usuario_id)
    u["tiene_consumo_estadistico"] = u.usuario_id.isin(c.loc[c.consumo.ge(MIN_CONSUMPTION), "usuario_id"])
    mismatch = u.nis_gps.notna() & u.nis.ne(u.nis_gps)
    u["nis_gps_distinto"] = mismatch
    issues = {
        "Fechas de alta no interpretables": altas_invalidas,
        "Fechas de alta conflictivas": altas_conflictivas,
        "Altas sin usuario": altas_sin_usuario,
        "RENABAP sin correspondencia": unknown_b,
        "Consumos excluidos": excluded_c,
        "Consumos sin usuario": orphan_c,
        "GPS sin usuario": g.loc[~g.usuario_id.isin(u.usuario_id)].copy(),
        "GPS inválido": invalid_g,
        "NIS diferente entre fuentes": u.loc[mismatch, ["usuario_id", "nis", "nis_gps"]],
        "NIS repetido en usuarios": u.loc[u.nis_repetido, ["usuario_id", "nis"]],
        "Deuda sin usuario": debt_without_user,
        "Comprobantes de deuda sin usuario": debt_receipts_without_user,
        "Deuda con subtotal II diferente": debt_bad_subtotal,
        "Saldo vencido negativo": debt_negative,
    }
    quality = pd.DataFrame([
        {"Control": "Usuarios sin fecha de alta", "Cantidad": int(u.fecha_alta.isna().sum()), "Criterio": "No se estima la antigüedad cuando falta la fecha, es inválida o hay fechas conflictivas."},
        {"Control": "Fechas de alta no interpretables", "Cantidad": len(altas_invalidas), "Criterio": "Se conserva el valor original para revisión; no se adivina día y mes."},
        {"Control": "Usuarios con fechas de alta conflictivas", "Cantidad": int(len(altas_conflictivas_ids)), "Criterio": "Más de una fecha distinta para el mismo Usua_ID; no se elige una por suposición."},
        {"Control": "Altas sin usuario", "Cantidad": len(altas_sin_usuario), "Criterio": "El Usua_ID no existe en el padrón principal y no se incorpora al universo."},
        {"Control": "Usuarios sin consumo válido", "Cantidad": int((~u.tiene_consumo).sum()), "Criterio": "No se imputa consumo cero."},
        {"Control": "Mediciones de consumo menores a 100", "Cantidad": int(c.consumo.lt(MIN_CONSUMPTION).sum()), "Criterio": "Se conservan en las fichas; no entran en estadísticas ni en su cantidad de mediciones de consumo."},
        {"Control": "Usuarios sin GPS válido", "Cantidad": int((~u.tiene_gps).sum()), "Criterio": "La ficha sigue disponible."},
        {"Control": "Usuarios sin RENABAP", "Cantidad": int(u.renabap.eq("").sum()), "Criterio": "Sin asignación de barrio."},
        {"Control": "RENABAP sin correspondencia", "Cantidad": len(unknown_b), "Criterio": "El código no existe en Barrios."},
        {"Control": "Consumos excluidos", "Cantidad": len(excluded_c), "Criterio": "Valor inválido, negativo, período inválido o clave repetida; nunca se suman duplicados."},
        {"Control": "Consumos sin usuario", "Cantidad": len(orphan_c), "Criterio": "Se excluyen del universo principal."},
        {"Control": "GPS sin usuario", "Cantidad": len(issues["GPS sin usuario"]), "Criterio": "No se crean hogares a partir de estos puntos."},
        {"Control": "NIS diferente entre fuentes", "Cantidad": int(mismatch.sum()), "Criterio": "Cruce por Usua_ID; revisar discrepancia."},
        {"Control": "Usuarios con NIS repetido", "Cantidad": int(u.nis_repetido.sum()), "Criterio": "No unir por NIS ni interpretar como hogares distintos confirmados."},
        {"Control": "Usuarios al día", "Cantidad": int(u.estado_deuda.eq("Al día").sum()), "Criterio": "Figuran en la fuente y no tienen saldo vencido en los tramos analizados."},
        {"Control": "Usuarios con deuda vencida", "Cantidad": int(u.tiene_deuda.sum()), "Criterio": "En plan de pago o con deuda clasificada como Recuperable, Moroso, Crónico o Difícil recupero."},
        {"Control": "Usuarios sin datos de deuda", "Cantidad": int(u.estado_deuda.eq("Sin datos").sum()), "Criterio": "No figuran en la fuente de deuda o falta el estado de suministro necesario para clasificar deuda mayor a 270 días."},
        {"Control": "Deudas sin usuario", "Cantidad": len(debt_without_user), "Criterio": "El Usua_ID no existe en el padrón principal y no se incorpora al universo."},
        {"Control": "Comprobantes de deuda sin usuario", "Cantidad": len(debt_receipts_without_user), "Criterio": "El Id usuario de la fuente de comprobantes no existe en el padrón principal."},
        {"Control": "Subtotal II diferente de los tramos vencidos", "Cantidad": len(debt_bad_subtotal), "Criterio": "Se calcula la deuda desde los tramos de 30 días o más; Subtotal II se usa solo como control."},
        {"Control": "Saldos vencidos negativos", "Cantidad": len(debt_negative), "Criterio": "Se conservan como saldo o crédito de la fuente y no se cuentan como usuarios con deuda."},
    ])
    events, incomplete = link_interventions(raw.get("intervenciones", [EMPTY_HEADER]), u)
    u = attach_interventions(u, events)
    counts["intervenciones"] = len(events) + len(incomplete)
    issues["Intervenciones con vínculo pendiente"] = events.loc[~events.vinculo.eq("Confirmado")].copy()
    issues["Filas sin solución especificada"] = incomplete
    quality = pd.concat([quality, pd.DataFrame([
        {"Control": "Intervenciones con vínculo confirmado", "Cantidad": int(events.vinculo.eq("Confirmado").sum()), "Criterio": "Vínculo de identidad; no implica que la acción esté ejecutada."},
        {"Control": "Intervenciones con vínculo pendiente", "Cantidad": int((~events.vinculo.eq("Confirmado")).sum()), "Criterio": "Probables, conflictos, ambiguos o sin coincidencia: no se asignan al usuario."},
        {"Control": "Filas sin solución especificada", "Cantidad": len(incomplete), "Criterio": "Se conservan para revisar; no se contabilizan como intervenciones."},
        {"Control": "Registros de intervención duplicados exactos", "Cantidad": int(events.duplicado_exacto.sum()), "Criterio": "Se conservan para auditar; no se cuentan dos veces en el usuario."},
    ])], ignore_index=True)
    surveys = build_surveys(
        raw.get("encuestas", []),
        raw.get("personas", []),
        u,
        b,
        raw.get("usuarios_documentos", []),
        raw.get("survey_links", []),
    )
    counts["encuestas"] = len(surveys.records)
    counts["personas"] = len(surveys.people)
    residential_surveys = surveys.records.loc[surveys.records.residencial]
    linked_surveys = residential_surveys.usuario_id.ne("")
    quality = pd.concat([quality, pd.DataFrame([
        {"Control": "Encuestas residenciales vinculadas al padrón", "Cantidad": int(linked_surveys.sum()), "Criterio": "Coincidencia única y consistente por NIS, DNI o ambos; se rechazan diferencias de barrio conocidas."},
        {"Control": "Encuestas vinculadas con confirmación por DNI", "Cantidad": int((linked_surveys & residential_surveys.vinculo_encuesta.isin(["DNI confirmado", "NIS y DNI confirmados"])).sum()), "Criterio": "El DNI se usa transitoriamente para resolver Usua_ID y luego se descarta."},
        {"Control": "Encuestas con identificadores ambiguos o en conflicto", "Cantidad": int(residential_surveys.vinculo_encuesta.isin(["NIS ambiguo", "DNI ambiguo", "Identificadores ambiguos", "NIS y DNI en conflicto"]).sum()), "Criterio": "No se asignan al usuario hasta resolver la ambigüedad o contradicción."},
        {"Control": "Encuestas rechazadas por barrio diferente", "Cantidad": int(residential_surveys.vinculo_encuesta.eq("Barrio diferente; revisar").sum()), "Criterio": "Aunque coincida un identificador, no se vincula si ambos RENABAP conocidos son distintos."},
    ])], ignore_index=True)
    issues.update(surveys.issues)
    survey_links = surveys.records.loc[surveys.records.residencial & surveys.records.usuario_id.ne("")].groupby("usuario_id").size()
    u["encuestas_vinculadas"] = u.usuario_id.map(survey_links).fillna(0).astype(int)
    payments, invalid_payments = build_payments(raw.get("pagos", []), u.usuario_id)
    counts["pagos"] = len(payments)
    issues["Resumen de pagos inválido"] = invalid_payments
    quality = pd.concat([quality, pd.DataFrame([
        {"Control": "Usuarios con pagos vinculados", "Cantidad": int(payments.usuario_id.nunique()), "Criterio": "Cruce exacto desde comprobante y ruta; no se usan nombres ni domicilios."},
        {"Control": "Filas mensuales de pagos", "Cantidad": len(payments), "Criterio": "Una fila por Usua_ID y mes; los comprobantes individuales no se publican."},
        {"Control": "Filas inválidas del resumen de pagos", "Cantidad": len(invalid_payments), "Criterio": "Identificador, mes o importe inválido, o clave mensual repetida; se excluyen."},
    ])], ignore_index=True)
    return Dataset(u, c, b, quality, issues, counts, events, incomplete, surveys, payments)


def consumption_summary(consumption, ids, periods):
    selected = consumption.loc[consumption.usuario_id.isin(ids) & consumption.periodo.isin(periods) & consumption.consumo.ge(MIN_CONSUMPTION)]
    if selected.empty:
        return selected, pd.DataFrame(columns=["periodo", "promedio", "mediana", "p25", "p75", "desvio", "total", "usuarios"])
    summary = selected.groupby("periodo", as_index=False).agg(promedio=("consumo", "mean"), mediana=("consumo", "median"), p25=("consumo", lambda s: s.quantile(.25)), p75=("consumo", lambda s: s.quantile(.75)), desvio=("consumo", "std"), total=("consumo", "sum"), usuarios=("usuario_id", "nunique"))
    return selected, summary


def user_average_consumption_bands(consumption, ids, periods):
    """Count users by their mean eligible consumption in the selected window."""
    eligible = consumption.loc[
        consumption.usuario_id.isin(ids)
        & consumption.periodo.isin(periods)
        & consumption.consumo.ge(MIN_CONSUMPTION),
        ["usuario_id", "consumo"],
    ].dropna(subset=["usuario_id", "consumo"])
    if eligible.empty:
        return pd.DataFrame(columns=["rango", "usuarios"])

    user_means = eligible.groupby("usuario_id").consumo.mean()
    labels = ["100–399", "400–799", "800–1.199", "1.200–1.599", "1.600–1.999", "2.000 o más"]
    bands = pd.cut(
        user_means,
        bins=[MIN_CONSUMPTION, 400, 800, 1200, 1600, 2000, float("inf")],
        labels=labels,
        right=False,
    )
    result = bands.value_counts(sort=False).rename_axis("rango").reset_index(name="usuarios")
    result = result.loc[result.usuarios.gt(0)].copy()
    result["rango"] = result.rango.map(str)
    return result.reset_index(drop=True)


def evolution_statistics(consumption, users, periods):
    """Consumo y cantidades con denominadores explícitos para pantalla y CSV."""
    selected, summary = consumption_summary(consumption, users.usuario_id, periods)
    result = pd.DataFrame({"periodo": periods}).merge(summary.drop(columns=["desvio"]), on="periodo", how="left")
    raw = consumption.loc[consumption.usuario_id.isin(users.usuario_id) & consumption.periodo.isin(periods)]
    observed = raw.groupby("periodo").usuario_id.nunique()
    below = raw.loc[raw.consumo.lt(MIN_CONSUMPTION)].groupby("periodo").usuario_id.nunique()
    result["usuarios_padron"] = len(users)
    result["usuarios_observados"] = result.periodo.map(observed).fillna(0).astype(int)
    result["usuarios"] = result.usuarios.fillna(0).astype(int)
    result["menores_100"] = result.periodo.map(below).fillna(0).astype(int)
    result["sin_registro_periodo"] = len(users) - result.usuarios_observados
    result["cobertura"] = result.usuarios / len(users) * 100 if len(users) else float("nan")
    previous = result.mediana.shift(1)
    result["variacion_mediana_pct"] = (result.mediana / previous.where(previous.ne(0)) - 1) * 100
    return selected, result


def group_statistics(consumption, users, group, periods):
    selected, _ = consumption_summary(consumption, users.usuario_id, periods)
    observations = selected.merge(users[["usuario_id", group]].rename(columns={group: "grupo"}), on="usuario_id", how="inner", validate="many_to_one")
    groups = users.groupby(group).usuario_id.nunique()
    index = pd.MultiIndex.from_product([groups.index, periods], names=["grupo", "periodo"])
    stats = observations.groupby(["grupo", "periodo"]).agg(mediana=("consumo", "median"), media=("consumo", "mean"), p25=("consumo", lambda s: s.quantile(.25)), p75=("consumo", lambda s: s.quantile(.75)), desvio=("consumo", "std"), con_dato=("usuario_id", "nunique")).reindex(index).reset_index()
    stats["con_dato"] = stats.con_dato.fillna(0).astype(int)
    # Un mapeo vacío de StringDtype puede conservar el tipo texto en Arrow.
    stats["usuarios"] = pd.to_numeric(stats.grupo.map(groups),errors="coerce").fillna(0).astype("int64")
    stats["cobertura"] = stats.con_dato / stats.usuarios.where(stats.usuarios.gt(0)) * 100
    return observations, stats


def group_debt_statistics(users, group):
    """Comparable +60 debt level and explicit user denominators by group."""
    snapshot = users[["usuario_id", group, "tiene_deuda", "deuda_60_mas"]].copy()
    snapshot["deuda_60_mas"] = pd.to_numeric(snapshot.deuda_60_mas, errors="coerce")
    snapshot["deuda_60_positiva"] = snapshot.deuda_60_mas.where(snapshot.deuda_60_mas.gt(0))
    result = snapshot.groupby(group, observed=True, dropna=False).agg(
        usuarios=("usuario_id", "nunique"),
        usuarios_con_deuda=("tiene_deuda", "sum"),
        usuarios_deuda_60_mas=("deuda_60_positiva", "count"),
        deuda_media_60_mas=("deuda_60_positiva", "mean"),
    ).reset_index().rename(columns={group: "grupo"})
    for column in ("usuarios", "usuarios_con_deuda", "usuarios_deuda_60_mas"):
        result[column] = result[column].fillna(0).astype(int)
    result["incidencia_deuda_pct"] = result.usuarios_con_deuda / result.usuarios.where(result.usuarios.gt(0)) * 100
    return result
