"""Lectura del resumen mensual de pagos, sin datos personales ni comprobantes."""
from __future__ import annotations

import pandas as pd


PAYMENT_HEADER = [
    "Usua_ID",
    "Mes",
    "Importe neto",
    "Importe positivo",
    "Ajustes negativos",
    "Recibos",
    "Imputaciones",
    "Facturación",
    "Facturación pagada",
    "Comprobantes facturados",
]


def empty_payments():
    return pd.DataFrame(
        columns=[
            "usuario_id",
            "mes",
            "bimestre",
            "importe_neto",
            "importe_positivo",
            "ajustes_negativos",
            "recibos",
            "imputaciones",
            "facturacion",
            "facturacion_pagada",
            "comprobantes_facturados",
        ]
    )


def build_payments(rows, valid_user_ids):
    """Valida el resumen derivado y conserva solo usuarios del padrón actual."""
    if not rows or len(rows) == 1:
        return empty_payments(), pd.DataFrame(columns=PAYMENT_HEADER)
    headers = [str(value).strip() for value in rows[0]]
    missing = set(PAYMENT_HEADER) - set(headers)
    if missing:
        raise ValueError(f"Faltan columnas en el resumen de pagos: {', '.join(sorted(missing))}.")
    values = [list(row) + [None] * (len(headers) - len(row)) for row in rows[1:]]
    source = pd.DataFrame(values, columns=headers)
    source["Usua_ID"] = source["Usua_ID"].fillna("").astype(str).str.replace(r"\.0$", "", regex=True).str.strip()
    source["Mes"] = pd.to_datetime(source["Mes"], errors="coerce").dt.to_period("M").dt.to_timestamp()
    numeric = [
        "Importe neto", "Importe positivo", "Ajustes negativos", "Recibos", "Imputaciones",
        "Facturación", "Facturación pagada", "Comprobantes facturados",
    ]
    for column in numeric:
        source[column] = pd.to_numeric(source[column], errors="coerce")
    invalid = source.loc[
        source["Usua_ID"].eq("")
        | source["Mes"].isna()
        | source[numeric].isna().any(axis=1)
        | source.duplicated(["Usua_ID", "Mes"], keep=False)
    ].copy()
    clean = source.drop(index=invalid.index).copy()
    clean = clean.loc[clean["Usua_ID"].isin(set(valid_user_ids))]
    clean = clean.rename(
        columns={
            "Usua_ID": "usuario_id",
            "Mes": "mes",
            "Importe neto": "importe_neto",
            "Importe positivo": "importe_positivo",
            "Ajustes negativos": "ajustes_negativos",
            "Recibos": "recibos",
            "Imputaciones": "imputaciones",
            "Facturación": "facturacion",
            "Facturación pagada": "facturacion_pagada",
            "Comprobantes facturados": "comprobantes_facturados",
        }
    )
    months = clean["mes"].dt.month
    clean["bimestre"] = pd.to_datetime(
        {
            "year": clean["mes"].dt.year,
            "month": ((months - 1) // 2) * 2 + 1,
            "day": 1,
        }
    )
    clean[["recibos", "imputaciones", "comprobantes_facturados"]] = clean[["recibos", "imputaciones", "comprobantes_facturados"]].astype(int)
    return clean.sort_values(["mes", "usuario_id"]).reset_index(drop=True), invalid
