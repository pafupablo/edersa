"""Genera el resumen público mensual desde las dos planillas contables privadas."""
from __future__ import annotations

import json
from pathlib import Path
from zipfile import ZipFile

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / ".tmp" / "payments_review"
OUTPUT = ROOT / "payments_summary.json"
HEADER = [
    "Usua_ID", "Mes", "Importe neto", "Importe positivo", "Ajustes negativos", "Recibos", "Imputaciones",
    "Facturación", "Facturación pagada", "Comprobantes facturados",
]


def final_number(series):
    return series.fillna("").astype(str).str.extract(r"(\d+)\s*$", expand=False).fillna("").str.lstrip("0").replace("", "0")


def padded_integer(series, width):
    return pd.to_numeric(series, errors="coerce").astype("Int64").astype("string").str.zfill(width)


def main():
    billing = pd.read_excel(SOURCE_DIR / "Facturacion.xlsx", sheet_name=0)
    collections = pd.read_excel(SOURCE_DIR / "Cobranzas.xlsx", sheet_name=0)
    billing["clave"] = final_number(billing["Comprobante"])
    route_prefix = billing["ID_Ruta"].fillna("").astype(str).str.split("|").str[1]
    billing["usuario_id"] = (
        padded_integer(route_prefix, 4)
        + "-"
        + padded_integer(billing["NroPersona"], 6)
        + "-"
        + padded_integer(billing["NroCuenta"], 6)
    )

    variants = billing.groupby("clave").usuario_id.nunique(dropna=True)
    key_rows = billing.groupby("clave").size()
    unique_keys = key_rows.loc[key_rows.eq(1)].index
    billing_unique = billing.loc[billing.clave.isin(unique_keys)].copy()
    mapping = billing_unique.set_index("clave").usuario_id

    with ZipFile(ROOT / "trial_snapshot.zip") as archive:
        users = json.loads(archive.read("usuarios.json"))
    valid_users = {str(row[0]).strip() for row in users[1:] if row}

    collections["clave"] = final_number(collections["ComprobanteCancelado"])
    collections["usuario_id"] = collections.clave.map(mapping)
    collections = collections.loc[collections.usuario_id.isin(valid_users)].copy()
    collections["mes"] = pd.to_datetime(collections["FechaRecibo"], errors="coerce").dt.to_period("M").dt.to_timestamp()
    amount_column = next(column for column in collections if column.startswith("Monto Imputacion"))
    collections["importe"] = pd.to_numeric(collections[amount_column], errors="coerce")
    collections = collections.dropna(subset=["mes", "importe"])
    collections["importe_positivo"] = collections.importe.clip(lower=0)
    collections["ajuste_negativo"] = collections.importe.clip(upper=0)
    cash_summary = collections.groupby(["usuario_id", "mes"], as_index=False).agg(
        importe_neto=("importe", "sum"),
        importe_positivo=("importe_positivo", "sum"),
        ajustes_negativos=("ajuste_negativo", "sum"),
        recibos=("NroRecibo", "nunique"),
        imputaciones=("importe", "size"),
    )

    billing_unique = billing_unique.loc[billing_unique.usuario_id.isin(valid_users)].copy()
    billing_unique["mes"] = pd.to_datetime(billing_unique["FechaComprobante"], errors="coerce").dt.to_period("M").dt.to_timestamp()
    billing_unique["facturacion"] = pd.to_numeric(billing_unique["Facturación"], errors="coerce").clip(lower=0)
    billing_unique = billing_unique.dropna(subset=["mes", "facturacion"])
    billing_unique["comprobante_facturado"] = billing_unique.facturacion.gt(0).astype(int)

    applied_by_document = collections.groupby("clave").importe.sum()
    billing_unique["facturacion_pagada"] = billing_unique.clave.map(applied_by_document).fillna(0)
    billing_unique["facturacion_pagada"] = billing_unique.facturacion_pagada.clip(lower=0)
    billing_unique["facturacion_pagada"] = billing_unique[["facturacion_pagada", "facturacion"]].min(axis=1)
    billing_summary = billing_unique.groupby(["usuario_id", "mes"], as_index=False).agg(
        facturacion=("facturacion", "sum"),
        facturacion_pagada=("facturacion_pagada", "sum"),
        comprobantes_facturados=("comprobante_facturado", "sum"),
    )
    summary = cash_summary.merge(billing_summary, on=["usuario_id", "mes"], how="outer")
    numeric_columns = [
        "importe_neto", "importe_positivo", "ajustes_negativos", "recibos", "imputaciones",
        "facturacion", "facturacion_pagada", "comprobantes_facturados",
    ]
    summary[numeric_columns] = summary[numeric_columns].fillna(0)
    summary = summary.sort_values(["mes", "usuario_id"])
    rows = [HEADER]
    for item in summary.itertuples(index=False):
        rows.append([
            item.usuario_id,
            item.mes.strftime("%Y-%m-01"),
            round(float(item.importe_neto), 2),
            round(float(item.importe_positivo), 2),
            round(float(item.ajustes_negativos), 2),
            int(item.recibos),
            int(item.imputaciones),
            round(float(item.facturacion), 2),
            round(float(item.facturacion_pagada), 2),
            int(item.comprobantes_facturados),
        ])
    OUTPUT.write_text(json.dumps({"rows": rows}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(json.dumps({
        "filas_resumen": len(summary),
        "usuarios": int(summary.usuario_id.nunique()),
        "desde": summary.mes.min().strftime("%Y-%m"),
        "hasta": summary.mes.max().strftime("%Y-%m"),
        "importe_neto": round(float(summary.importe_neto.sum()), 2),
        "facturacion": round(float(summary.facturacion.sum()), 2),
        "facturacion_pagada": round(float(summary.facturacion_pagada.sum()), 2),
        "porcentaje_pagado": round(float(summary.facturacion_pagada.sum() / summary.facturacion.sum() * 100), 2),
        "claves_ambiguas_excluidas": int(variants.gt(1).sum()),
        "claves_repetidas_excluidas": int(key_rows.gt(1).sum()),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
