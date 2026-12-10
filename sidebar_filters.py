"""Helpers for the filters rendered in the Streamlit sidebar."""

import pandas as pd


__all__ = [
    "barrio_renabap_label",
    "filter_household_survey_status",
    "filter_user_median_range",
    "pase_filter_label",
]


PASE_FILTER_LABELS = {
    "BLANDO": "PASE blando",
    "DURO": "PASE duro",
    "No es PASE": "No es PASE",
}


def pase_filter_label(value):
    return PASE_FILTER_LABELS.get(value, value)


def barrio_renabap_label(value):
    """Show the barrio name and RENABAP ID while preserving the stored filter value."""
    parts = str(value).rsplit(" · ", 2)
    if len(parts) == 3:
        barrio, _, renabap_id = parts
        return f"{barrio} (ID: {renabap_id})"
    return str(value)


def filter_household_survey_status(users, choice):
    """Filter users by whether they have a linked residential survey."""
    if choice == "Todos":
        return users
    expected = {"Sí": True, "No": False}
    if choice not in expected:
        raise ValueError(f"Estado de encuesta desconocido: {choice}")
    linked = pd.to_numeric(users["encuestas_vinculadas"], errors="coerce").fillna(0).gt(0)
    return users.loc[linked.eq(expected[choice])]


def filter_user_median_range(users, minimum=None, maximum=None):
    """Filter users by median consumption, allowing either bound to be omitted."""
    result = users
    if minimum is not None:
        result = result.loc[result.mediana_usuario.ge(minimum)]
    if maximum is not None:
        result = result.loc[result.mediana_usuario.le(maximum)]
    return result
