"""Genera el resumen público mensual desde las dos planillas contables privadas."""
from __future__ import annotations

import json
from pathlib import Path
from zipfile import ZipFile

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / ".tmp" / "payments_review"
OUTPUT = ROOT / "payments_summary.json"
HEADER = ["Usua_ID", "Mes", "Importe neto", "Importe positivo", "Ajustes negativos", "Recibos", "Imputaciones"]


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
    unique_keys = variants.loc[variants.eq(1)].index
    mapping = billing.loc[billing.clave.isin(unique_keys)].drop_duplicates("clave").set_index("clave").usuario_id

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
    summary = collections.groupby(["usuario_id", "mes"], as_index=False).agg(
        importe_neto=("importe", "sum"),
        importe_positivo=("importe_positivo", "sum"),
        ajustes_negativos=("ajuste_negativo", "sum"),
        recibos=("NroRecibo", "nunique"),
        imputaciones=("importe", "size"),
    )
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
        ])
    OUTPUT.write_text(json.dumps({"rows": rows}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(json.dumps({
        "filas_resumen": len(summary),
        "usuarios": int(summary.usuario_id.nunique()),
        "desde": summary.mes.min().strftime("%Y-%m"),
        "hasta": summary.mes.max().strftime("%Y-%m"),
        "importe_neto": round(float(summary.importe_neto.sum()), 2),
        "claves_ambiguas_excluidas": int(variants.gt(1).sum()),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
