import unittest
from pathlib import Path

import pandas as pd

from sidebar_filters import barrio_renabap_label, filter_household_survey_status, filter_user_median_range, pase_filter_label


class HouseholdSurveyFilterTests(unittest.TestCase):
    def setUp(self):
        self.users = pd.DataFrame(
            {
                "usuario_id": ["con-una", "sin", "con-dos", "faltante"],
                "encuestas_vinculadas": [1, 0, 2, None],
            }
        )

    def test_filters_users_with_linked_household_survey(self):
        result = filter_household_survey_status(self.users, "Sí")
        self.assertEqual(result.usuario_id.tolist(), ["con-una", "con-dos"])

    def test_filters_users_without_linked_household_survey(self):
        result = filter_household_survey_status(self.users, "No")
        self.assertEqual(result.usuario_id.tolist(), ["sin", "faltante"])

    def test_all_keeps_the_complete_selection(self):
        result = filter_household_survey_status(self.users, "Todos")
        self.assertEqual(result.usuario_id.tolist(), self.users.usuario_id.tolist())

    def test_unknown_status_is_rejected(self):
        with self.assertRaises(ValueError):
            filter_household_survey_status(self.users, "Tal vez")


class PaseFilterTests(unittest.TestCase):
    def test_pase_options_have_clear_labels(self):
        self.assertEqual(pase_filter_label("BLANDO"), "PASE blando")
        self.assertEqual(pase_filter_label("DURO"), "PASE duro")
        self.assertEqual(pase_filter_label("No es PASE"), "No es PASE")

    def test_sidebar_uses_one_pase_filter_and_no_category_filter(self):
        source = (Path(__file__).parents[1] / "app.py").read_text(encoding="utf-8")
        self.assertIn('multiselect_filter("PASE", "tipo_pase"', source)
        self.assertIn('multiselect_filter("Estado del suministro", "estado_suministro")', source)
        self.assertIn('multiselect_filter("Situación de deuda", "estado_deuda"', source)
        self.assertNotIn('multiselect_filter("PASE del barrio", "pase_barrio")', source)
        self.assertNotIn('multiselect_filter("Tipo PASE del barrio", "tipo_pase")', source)
        self.assertNotIn('multiselect_filter("Categoría · código", "categoria")', source)

    def test_pase_filters_do_not_have_an_icon(self):
        source = (Path(__file__).parents[1] / "app.py").read_text(encoding="utf-8")
        icon_config = source.split("FILTER_ICONS = {", 1)[1].split("}", 1)[0]
        self.assertNotIn('"PASE":', icon_config)
        self.assertNotIn('"Tipo PASE":', icon_config)
        self.assertNotIn('"Tipo PASE del barrio":', icon_config)


class BarrioRenabapLabelTests(unittest.TestCase):
    def test_shows_barrio_and_renabap_id(self):
        self.assertEqual(barrio_renabap_label("El Progreso · Cinco Saltos · 5717"), "El Progreso (ID: 5717)")

    def test_keeps_unlinked_barrio_labels(self):
        self.assertEqual(barrio_renabap_label("Sin barrio vinculado"), "Sin barrio vinculado")


class SidebarFilterIconTests(unittest.TestCase):
    def test_primary_filters_use_consistent_icons(self):
        source = (Path(__file__).parents[1] / "app.py").read_text(encoding="utf-8")
        for label, icon in {
            "Barrio RENABAP": "🏠",
            "Estado del suministro": "⚡",
            "Situación de deuda": "💵",
            "Encuesta de hogar vinculada": "📋",
            "Registro de gas": "🔥",
            "Buscar Usua_ID o NIS": "🔎",
        }.items():
            self.assertIn(f'"{label}": "{icon}"', source)
        self.assertIn("st.multiselect(filter_label(label)", source)
        self.assertIn('st.text_input(filter_label("Buscar Usua_ID o NIS")', source)


class ComparisonGroupTests(unittest.TestCase):
    def test_all_user_filter_dimensions_are_available_for_comparison(self):
        source = (Path(__file__).parents[1] / "app.py").read_text(encoding="utf-8")
        for label, column in {
            "Departamento": "departamento",
            "Localidad": "localidad",
            "Barrio RENABAP": "barrio_etiqueta",
            "Tipo PASE del barrio": "tipo_pase",
            "Estado del suministro": "estado_suministro",
            "Situación de deuda": "estado_deuda",
            "Encuesta de hogar vinculada": "encuesta_vinculada_grupo",
            "Programa · 300 / No 300": "programa_grupo",
            "Ejecución de intervenciones · cualquier fecha": "intervencion_grupo",
            "Registro de gas": "gas",
            "Con consumo ≥100 en algún período": "consumo_estadistico_grupo",
        }.items():
            self.assertIn(f'"{label}": "{column}"', source)
        self.assertIn('comparison_users["encuesta_vinculada_grupo"]', source)
        self.assertIn('comparison_users["consumo_estadistico_grupo"]', source)


class GeneralKpiTests(unittest.TestCase):
    def test_general_shows_latest_mean_and_median_consumption(self):
        source = (Path(__file__).parents[1] / "app.py").read_text(encoding="utf-8")
        self.assertIn('"Consumo mediano · último período", fmt(latest_c.consumo.median(), 2)', source)
        self.assertIn('"Consumo medio · último período", fmt(latest_c.consumo.mean(), 2)', source)


class UserMedianRangeFilterTests(unittest.TestCase):
    def setUp(self):
        self.users = pd.DataFrame({"usuario_id": ["bajo", "medio", "alto", "sin-mediana"], "mediana_usuario": [100, 500, 900, None]})

    def test_accepts_both_bounds_inclusively(self):
        result = filter_user_median_range(self.users, 100, 500)
        self.assertEqual(result.usuario_id.tolist(), ["bajo", "medio"])

    def test_accepts_only_one_bound(self):
        self.assertEqual(filter_user_median_range(self.users, 500, None).usuario_id.tolist(), ["medio", "alto"])
        self.assertEqual(filter_user_median_range(self.users, None, 500).usuario_id.tolist(), ["bajo", "medio"])


class UserDetailTextTests(unittest.TestCase):
    def test_user_detail_uses_requested_titles_and_sticky_section_label(self):
        source = (Path(__file__).parents[1] / "app.py").read_text(encoding="utf-8")
        self.assertIn('"Ficha usuarios": "Caracterización por usuario"', source)
        self.assertIn('"Ficha usuarios": "Ficha usuarios"', source)
        self.assertIn('class="section-sticky"', source)
        self.assertIn('st.caption("Usuarios EdERSA con al menos un consumo.")', source)
        self.assertIn('st.markdown("#### Filtros del universo")', source)
        self.assertNotIn("Del conjunto a cada usuario", source)
        self.assertNotIn("Unidad de análisis actual", source)

    def test_user_table_defaults_to_all_columns_and_supports_cell_details(self):
        source = (Path(__file__).parents[1] / "app.py").read_text(encoding="utf-8")
        self.assertIn('"Columnas visibles"', source)
        self.assertIn('st.checkbox(column, value=True', source)
        self.assertIn("pinned=True", source)
        self.assertIn('format="%.0f mil"', source)
        self.assertIn('"Situación de deuda": listing["Situación de deuda"]', source)
        self.assertIn('"Situación de deuda": st.column_config.TextColumn', source)
        self.assertIn('selection_mode=["single-row", "single-cell"]', source)
        self.assertIn("height=460", source)
        self.assertIn("row_height=26", source)
        self.assertNotIn('"Mostrar columnas de programa e intervenciones"', source)

    def test_user_table_has_individual_and_persistent_multiple_modes(self):
        source = (Path(__file__).parents[1] / "app.py").read_text(encoding="utf-8")
        self.assertIn('["Ver ficha individual", "Seleccionar y descargar"]', source)
        self.assertIn('"Todos visibles"', source)
        self.assertIn('"Invertir visibles"', source)
        self.assertIn('"Descargar usuarios seleccionados · Excel"', source)

    def test_uses_household_surveys_name_and_hides_intervention_record_id(self):
        source = (Path(__file__).parents[1] / "app.py").read_text(encoding="utf-8")
        self.assertIn('"Encuestas hogares"', source)
        self.assertNotIn('"Caracterización hogares"', source)
        self.assertNotIn('{"registro_id": "Registro"', source)

    def test_neighborhood_sidebar_shows_selected_and_total_counts(self):
        source = (Path(__file__).parents[1] / "app.py").read_text(encoding="utf-8")
        self.assertIn("len(neighborhoods_selected)", source)
        self.assertIn("len(dataset.neighborhoods)", source)
        self.assertIn('"automatic-sources-v4-bimonthly-billing"', source)


if __name__ == "__main__":
    unittest.main()
