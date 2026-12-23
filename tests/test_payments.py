import pandas as pd

from payments import PAYMENT_HEADER, build_payments
from payments_view import bimonth_start, default_bimonth_window, payment_group_table


def test_bimonth_start_uses_calendar_pairs():
    assert bimonth_start("2026-01-15") == pd.Timestamp("2026-01-01")
    assert bimonth_start("2026-02-28") == pd.Timestamp("2026-01-01")
    assert bimonth_start("2026-12-10") == pd.Timestamp("2026-11-01")


def test_default_payment_window_uses_all_available_history():
    periods = [pd.Timestamp("2022-01-01"), pd.Timestamp("2025-11-01"), pd.Timestamp("2026-11-01")]
    assert default_bimonth_window(periods) == (periods[0], periods[-1])


def test_build_payments_keeps_valid_unique_rows_for_current_users():
    rows = [
        PAYMENT_HEADER,
        ["0100-000001-000001", "2026-01-01", 120, 150, -30, 2, 3, 200, 150, 1],
        ["0100-999999-000001", "2026-01-01", 80, 80, 0, 1, 1, 100, 80, 1],
    ]
    payments, invalid = build_payments(rows, ["0100-000001-000001"])
    assert invalid.empty
    assert payments.usuario_id.tolist() == ["0100-000001-000001"]
    assert payments.iloc[0].importe_neto == 120
    assert payments.iloc[0].ajustes_negativos == -30


def test_build_payments_rejects_duplicate_user_month():
    row = ["0100-000001-000001", "2026-01-01", 120, 120, 0, 1, 1, 200, 120, 1]
    payments, invalid = build_payments([PAYMENT_HEADER, row, row], [row[0]])
    assert payments.empty
    assert len(invalid) == 2


def test_payment_group_table_uses_only_billed_users_as_denominator():
    users = pd.DataFrame({"usuario_id": ["1", "2", "3"], "tipo_pase": ["BLANDO", "BLANDO", "DURO"]})
    payments = pd.DataFrame({
        "usuario_id": ["1", "2", "3"],
        "mes": pd.to_datetime(["2026-01-01", "2026-02-01", "2026-01-01"]),
        "importe_neto": [100, 0, -5],
        "importe_positivo": [100, 0, 0],
        "ajustes_negativos": [0, 0, -5],
        "recibos": [1, 0, 1],
        "imputaciones": [1, 0, 1],
        "facturacion": [120, 150, 0],
        "facturacion_pagada": [100, 0, 0],
        "comprobantes_facturados": [1, 1, 0],
    })
    result = payment_group_table(users, payments, "tipo_pase", pd.Timestamp("2026-01-01")).set_index("tipo_pase")
    assert result.loc["BLANDO", "usuarios_facturados"] == 2
    assert result.loc["BLANDO", "usuarios_con_pago"] == 1
    assert result.loc["BLANDO", "usuarios_pago_total"] == 0
    assert result.loc["BLANDO", "usuarios_pago_parcial"] == 1
    assert result.loc["BLANDO", "usuarios_sin_pago"] == 1
    assert result.loc["BLANDO", "porcentaje_con_pago"] == 50
    assert "DURO" not in result.index
