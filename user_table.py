"""Compact display helpers for the user listing.

These functions only affect the table presentation. The detail card and CSV
export continue to use the original values.
"""

from __future__ import annotations

import pandas as pd


SOLUTION_LABELS = {
    "Sin registros vinculados": "Sin registros",
    "Sin ejecución registrada": "Sin ejecución",
    "Relevamiento de electrodomésticos": "Relev. electrodom.",
    "Celulosa Proyectada en Vivienda": "Celulosa vivienda",
    "Celulosa Proyectada en Techo": "Celulosa techo",
}

SUPPLY_LABELS = {"Sin información": "Sin info."}

CONSUMPTION_LABELS = {
    "Consumo normal": "Normal",
    "Consumo bajo": "Bajo",
    "Consumo crítico": "Crítico",
    "Sin dato reciente": "Sin dato",
}


def debt_in_thousands(value):
    """Return a numeric value expressed in thousands for compact formatting."""
    return float(value) / 1000 if pd.notna(value) else float("nan")


def short_barrio(value):
    return "Sin barrio" if value == "Sin barrio vinculado" else value


def short_pase(value):
    return "No PASE" if value == "No es PASE" else value


def short_supply(value):
    return SUPPLY_LABELS.get(value, value)


def short_consumption(value):
    return CONSUMPTION_LABELS.get(value, value)


def short_solutions(value, plural="soluciones"):
    """Abbreviate a solution label; summarize multi-solution cells by count."""
    if pd.isna(value):
        return "—"
    text = str(value)
    parts = [part.strip() for part in text.split(";") if part.strip()]
    if len(parts) > 1:
        return f"{len(parts)} {plural}"
    return SOLUTION_LABELS.get(text, text)

