import unittest

import pandas as pd

from neighborhoods import neighborhood_chart_dimensions, neighborhood_comparison_chart, neighborhood_export_table, neighborhood_indicators, selected_neighborhood_from_event


def sample_neighborhood_data():
    users = pd.DataFrame(
        [
            {"usuario_id": "critico", "nis": "1", "renabap": "R1", "barrio": "Barrio Uno", "localidad": "Localidad", "deuda_fuente_disponible": True, "deuda_60_mas": 150, "estado_deuda": "Crónico", "estado_suministro": "Conectado"},
            {"usuario_id": "limite", "nis": "2", "renabap": "R1", "barrio": "Barrio Uno", "localidad": "Localidad", "deuda_fuente_disponible": True, "deuda_60_mas": 50, "estado_deuda": "Moroso", "estado_suministro": "Suspendido"},
            {"usuario_id": "bajo", "nis": "3", "renabap": "R1", "barrio": "Barrio Uno", "localidad": "Localidad", "deuda_fuente_disponible": True, "deuda_60_mas": 0, "estado_deuda": "Recuperable", "estado_suministro": "Corte"},
            {"usuario_id": "sin_historial", "nis": "4", "renabap": "R1", "barrio": "Barrio Uno", "localidad": "Localidad", "deuda_fuente_disponible": False, "deuda_60_mas": 0, "estado_deuda": "Sin datos", "estado_suministro": "Sin información"},
            {"usuario_id": "sin_dato_reciente", "nis": "5", "renabap": "R1", "barrio": "Barrio Uno", "localidad": "Localidad", "deuda_fuente_disponible": True, "deuda_60_mas": 0, "estado_deuda": "Al día", "estado_suministro": "Aviso de corte"},
        ]
    )
    consumption = pd.DataFrame(
        [
            {"usuario_id": "critico", "periodo": pd.Timestamp("2026-01-01"), "consumo": 1200},
            {"usuario_id": "critico", "periodo": pd.Timestamp("2026-03-01"), "consumo": 1400},
            {"usuario_id": "critico", "periodo": pd.Timestamp("2026-05-01"), "consumo": 50},
            {"usuario_id": "limite", "periodo": pd.Timestamp("2026-03-01"), "consumo": 1000},
            {"usuario_id": "limite", "periodo": pd.Timestamp("2026-05-01"), "consumo": 1000},
            {"usuario_id": "bajo", "periodo": pd.Timestamp("2026-03-01"), "consumo": 50},
            {"usuario_id": "bajo", "periodo": pd.Timestamp("2026-05-01"), "consumo": 50},
            {"usuario_id": "sin_dato_reciente", "periodo": pd.Timestamp("2026-03-01"), "consumo": 200},
        ]
    )
    neighborhoods = pd.DataFrame(
        [{"renabap": "R1", "barrio": "Barrio Uno", "localidad": "Localidad", "viviendas_estimadas": 10, "tipo_pase": "No PASE"}]
    )
    return users, consumption, neighborhoods


class NeighborhoodCriticalUsersTests(unittest.TestCase):
    def setUp(self):
        self.users, self.consumption, self.neighborhoods = sample_neighborhood_data()

    def test_uses_historical_median_above_1000_without_double_counting(self):
        table, detail, _ = neighborhood_indicators(self.users, self.consumption, self.neighborhoods)

        critical = detail.set_index("usuario_id").loc["critico"]
        boundary = detail.set_index("usuario_id").loc["limite"]
        self.assertEqual(critical.mediana_consumo_usuario, 1300)
        self.assertTrue(bool(critical.usuario_critico))
        self.assertEqual(boundary.mediana_consumo_usuario, 1000)
        self.assertFalse(bool(boundary.usuario_critico))

        row = table.iloc[0]
        self.assertEqual(row.usuarios_criticos, 1)
        chart_categories = [
            "usuarios_criticos",
            "usuarios_estadistica_grafico",
            "bajo_persistente_grafico",
            "sin_historial_grafico",
            "otros_registrados_grafico",
        ]
        self.assertEqual(row[chart_categories].sum(), row.usuarios_registrados)
        self.assertEqual(row.usuarios_registrados, 5)
        self.assertEqual(row.usuarios_con_dato_deuda, 5)
        self.assertEqual(row.usuarios_con_deuda, 3)
        self.assertEqual(row.deuda_total, 200)
        self.assertEqual(row.usuarios_deuda_60_mas, 2)
        self.assertEqual(row.deuda_media_60_mas, 100)
        self.assertEqual(row.incidencia_deuda_pct, 60)
        self.assertEqual(row.cobertura_servicio_pct, 50)
        self.assertEqual(row.financieros_al_dia, 1)
        self.assertEqual(row.financieros_recuperables, 1)
        self.assertEqual(row.financieros_morosos, 1)
        self.assertEqual(row.financieros_cronicos, 1)
        self.assertEqual(row.financieros_sin_datos, 1)
        self.assertEqual(row.deudores_conectados, 1)
        self.assertEqual(row.deudores_suspendidos, 1)
        self.assertEqual(row.deudores_aviso_corte, 0)
        self.assertEqual(row.deudores_otro_suministro, 2)

    def test_chart_shows_critical_users_in_red(self):
        table, _, _ = neighborhood_indicators(self.users, self.consumption, self.neighborhoods)

        figure = neighborhood_comparison_chart(table)

        critical_trace = next(trace for trace in figure.data if trace.name == "Crítico · mediana >1.000")
        self.assertEqual(critical_trace.marker.color, "#D13C42")
        self.assertEqual(list(critical_trace.text), [20.0])
        financial_trace = next(trace for trace in figure.data if trace.name == "Crónico")
        self.assertEqual(financial_trace.marker.color, "#D13C42")
        self.assertEqual(list(financial_trace.text), [20.0])
        connected_trace = next(trace for trace in figure.data if trace.name == "Con servicio registrado")
        missing_trace = next(trace for trace in figure.data if trace.name == "Sin medidor · estimación")
        self.assertEqual(connected_trace.marker.color, "#FFC600")
        self.assertEqual(missing_trace.marker.color, "#30598F")
        self.assertEqual(list(connected_trace.text), [50.0])
        self.assertEqual(list(missing_trace.text), [50.0])
        self.assertIn("Situación de deuda", [annotation.text for annotation in figure.layout.annotations])
        self.assertIn("Usuarios<br>EdERSA", [annotation.text for annotation in figure.layout.annotations])
        self.assertIn("5", [annotation.text for annotation in figure.layout.annotations])

    def test_chart_points_include_neighborhood_id_for_selection(self):
        table, _, _ = neighborhood_indicators(self.users, self.consumption, self.neighborhoods)
        figure = neighborhood_comparison_chart(table)

        for trace in figure.data:
            self.assertEqual(trace.customdata[0][0], "R1")

        event = {"selection": {"points": [{"customdata": ["R1", 1, 5]}]}}
        self.assertEqual(selected_neighborhood_from_event(event), "R1")
        self.assertIsNone(selected_neighborhood_from_event({"selection": {"points": []}}))

    def test_export_table_keeps_every_row_beyond_the_chart_page(self):
        ordered = pd.DataFrame(
            {"renabap": [f"R{number:02d}" for number in range(20)], "barrio": [f"Barrio {number}" for number in range(20)]}
        )

        exported = neighborhood_export_table(ordered, {"renabap": "RENABAP", "barrio": "Barrio"})

        self.assertEqual(len(exported), 20)
        self.assertEqual(exported.RENABAP.tolist(), ordered.renabap.tolist())

    def test_chart_keeps_all_rows_inside_a_thirty_row_viewport(self):
        full_height, viewport_height = neighborhood_chart_dimensions(40)
        short_height, short_viewport = neighborhood_chart_dimensions(10)

        self.assertGreater(full_height, viewport_height)
        self.assertEqual(viewport_height, 1740)
        self.assertEqual(short_height, short_viewport)


if __name__ == "__main__":
    unittest.main()
