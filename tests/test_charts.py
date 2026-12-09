import unittest

import pandas as pd

from charts import evolution_chart, format_number, individual_history_chart


class EvolutionChartTests(unittest.TestCase):
    def setUp(self):
        self.summary = pd.DataFrame(
            {
                "periodo": pd.to_datetime(["2026-06-01", "2026-12-01"]),
                "p25": [900.25, 1000.5],
                "p75": [1500.75, 1800.25],
                "mediana": [1200.5, 1400.75],
                "promedio": [1250.25, 1450.5],
                "usuarios": [1234, 5678],
                "variacion_mediana_pct": [float("nan"), 16.6875],
                "cobertura": [74.125, 82.5],
            }
        )

    def test_uses_argentine_number_format(self):
        self.assertEqual(format_number(1234.5), "1.234,50")
        self.assertEqual(format_number(1234, 0), "1.234")
        fig = evolution_chart(self.summary)
        self.assertEqual(fig.layout.separators, ",.")
        median_trace = next(trace for trace in fig.data if trace.name == "Consumo · mediana")
        self.assertIn("%{y:,.2f}", median_trace.hovertemplate)

    def test_shows_user_values_on_the_bar_subplot(self):
        fig = evolution_chart(self.summary)
        bars = next(trace for trace in fig.data if trace.type == "bar")
        self.assertEqual(list(bars.text), ["1.234", "5.678"])
        self.assertEqual(bars.textposition, "outside")

    def test_shows_small_integer_labels_on_consumption_points(self):
        fig = evolution_chart(self.summary)
        median_trace = next(trace for trace in fig.data if trace.name == "Consumo · mediana")
        average_trace = next(trace for trace in fig.data if trace.name == "Consumo · media")

        self.assertEqual(list(median_trace.text), ["1.200", "1.401"])
        self.assertEqual(list(average_trace.text), ["1.250", "1.450"])
        self.assertEqual(median_trace.textfont.size, 9)
        self.assertEqual(average_trace.textfont.size, 9)
        self.assertIn("text", median_trace.mode)
        self.assertIn("text", average_trace.mode)

    def test_adds_winter_and_summer_context(self):
        fig = evolution_chart(self.summary)
        annotations = {annotation.text for annotation in fig.layout.annotations}
        colors = {shape.fillcolor for shape in fig.layout.shapes}
        season_starts = {pd.Timestamp(shape.x0) for shape in fig.layout.shapes}
        self.assertIn("❄️", annotations)
        self.assertIn("☀️", annotations)
        self.assertIn("#FFFFFF", colors)
        self.assertIn("#FFE16B", colors)
        self.assertIn(pd.Timestamp("2026-06-21"), season_starts)
        self.assertIn(pd.Timestamp("2026-12-21"), season_starts)

    def test_user_history_uses_exact_season_start_dates(self):
        history = pd.DataFrame(
            {
                "periodo": pd.to_datetime(["2026-06-01", "2026-12-01"]),
                "consumo": [500, 700],
            }
        )

        fig = individual_history_chart(history)

        season_starts = {pd.Timestamp(shape.x0) for shape in fig.layout.shapes}
        self.assertIn(pd.Timestamp("2026-06-21"), season_starts)
        self.assertIn(pd.Timestamp("2026-12-21"), season_starts)


if __name__ == "__main__":
    unittest.main()
