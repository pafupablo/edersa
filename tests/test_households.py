import unittest
from pathlib import Path

from households import (
    _air_conditioning_label,
    _board_label,
    _disconnector_label,
    _general_grade_label,
    _heating_cell_style,
    electrical_problem_indicator,
    general_semaphore,
    general_vulnerability,
    heating_category,
    materiality_vulnerability,
    social_vulnerability,
)


class VulnerabilityTests(unittest.TestCase):
    def test_social_uses_highest_composition_or_crowding_risk(self):
        composition, crowding, social = social_vulnerability(1, 4, 2)
        self.assertEqual((composition, crowding, social), ("Alto", "Medio", "Alto"))
        self.assertEqual(social_vulnerability(2, 2, 3), ("Bajo", "Bajo", "Bajo"))
        self.assertEqual(social_vulnerability(2, 3, 1)[1], "Alto")

    def test_social_requires_both_indicators(self):
        self.assertEqual(social_vulnerability(2, 3, None), ("Medio", None, None))

    def test_incalmat_matrix_and_risk(self):
        self.assertEqual(
            materiality_vulnerability(
                "Paredes de ladrillo revocadas",
                "Mosaico, baldosa, cerámica, microcemento o cemento alisado",
                "Baldosa o losa",
            ),
            (1, "Bajo"),
        )
        self.assertEqual(materiality_vulnerability("Madera", "Madera", "Chapa de metal"), (3, "Medio"))
        self.assertEqual(materiality_vulnerability("Chapa de metal", "Ladrillo suelto o tierra", "Chapa de plástico"), (5, "Alto"))

    def test_general_applies_weights_and_seven_grade_scale(self):
        self.assertEqual(general_vulnerability("Bajo", "Bajo", "Bajo")[:2], (1, "Muy baja vulnerabilidad"))
        self.assertEqual(general_vulnerability("Medio", "Medio", "Medio")[:2], (4, "Vulnerabilidad media"))
        self.assertEqual(general_vulnerability("Alto", "Alto", "Alto")[:2], (7, "Alta vulnerabilidad"))
        self.assertEqual(general_vulnerability("Bajo", "Bajo", None)[:2], (None, "Sin datos suficientes"))

    def test_general_semaphore_groups_the_seven_grades(self):
        self.assertEqual(general_semaphore(1), ("🟢", "Bajo"))
        self.assertEqual(general_semaphore(5), ("🟡", "Medio"))
        self.assertEqual(general_semaphore(6), ("🔴", "Alto"))
        self.assertEqual(general_semaphore(None), ("⚪", "Sin datos suficientes"))
        self.assertEqual(_general_grade_label(6), "🔴 Media-alta")

    def test_compact_household_labels(self):
        self.assertEqual(_board_label("Sí, con tablero completo"), "Sí, completo")
        self.assertEqual(_board_label("Sí, solo con termicas"), "Sí, térmicas")
        self.assertEqual(_air_conditioning_label({"aire_acondicionado_cantidad": 1, "aire_acondicionado_hay": "Sí"}), "1 equipo")
        self.assertEqual(_disconnector_label("Sí"), "🟢 Sí")
        self.assertEqual(_disconnector_label("No"), "🔴 No")

    def test_heating_categories(self):
        def row(wood, electric, air):
            return {
                "estufa_lena": wood,
                "calefactor_electrico_cantidad": electric,
                "aire_acondicionado_hay": air,
                "aire_acondicionado_cantidad": 1 if air == "Sí" else 0,
            }

        self.assertEqual(heating_category(row("No", 1, "No")), "A1")
        self.assertEqual(heating_category(row("No", 0, "Sí")), "A2")
        self.assertEqual(heating_category(row("Sí", 1, "No")), "B1")
        self.assertEqual(heating_category(row("Sí", 1, "Sí")), "B2")
        self.assertEqual(heating_category(row("Sí", 0, "No")), "C1")
        self.assertEqual(heating_category(row("Sí", 0, "Sí")), "C2")
        self.assertIn("#F2C14E", _heating_cell_style("A1"))
        self.assertIn("#173F5F", _heating_cell_style("C2"))
        self.assertEqual(_heating_cell_style("Sin clasif."), "")

    def test_household_table_uses_integer_people_and_compact_headers(self):
        source = (Path(__file__).parents[1] / "households.py").read_text(encoding="utf-8")
        self.assertIn('view.personas_cantidad.round().astype("Int64")', source)
        self.assertIn('NumberColumn(format="%d"', source)
        self.assertIn('"Prob. eléctr."', source)
        self.assertIn('"Agua cal. eléct."', source)
        self.assertIn('"Aire acond."', source)
        self.assertIn('"Calefacción", "_filtro_calefaccion", "household_filter_heating"', source)
        self.assertIn('["Ver ficha individual", "Seleccionar y descargar"]', source)
        self.assertIn('"Descargar hogares seleccionados · Excel"', source)

    def test_electrical_indicator_prioritizes_severe_events(self):
        row = {field: "No" for field in (
            "tienen_cables_a_la_vista", "existen_corto_circuitos_sobrecarga",
            "falta_electricidad_en_algunas_partes_casa", "principio_incendio_prob_electr",
            "dano_electrodomestico_prob_electr", "descarga_electrica_personas",
        )}
        row["descarga_electrica_personas"] = "Sí"
        self.assertEqual(electrical_problem_indicator(row), (1, "Crítico"))


class HouseholdPrivacyTests(unittest.TestCase):
    def test_automation_publishes_only_derived_income_level(self):
        source = (Path(__file__).parents[1] / "automation" / "Code.gs").read_text(encoding="utf-8")
        safe_fields = source.split("const SURVEY_SAFE_FIELDS = [", 1)[1].split("];", 1)[0]
        self.assertNotIn("suma_ingresos_vivienda_calculo", safe_fields)
        self.assertNotIn("suma_gastos_vivienda_calculo", safe_fields)
        self.assertIn("buildSurveyOutput(surveys)", source)
        self.assertIn("'ingreso_riesgo', 'ingreso_metodo'", source)


if __name__ == "__main__":
    unittest.main()
