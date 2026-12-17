import json
from io import BytesIO
from pathlib import Path
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from openpyxl import Workbook

from automatic_data_access import _sheet_csv, _sheet_xlsx
from data_access import load_local
from model import build_dataset


ROOT = Path(__file__).resolve().parents[1]


class PublishedPrivacyTests(unittest.TestCase):
    def test_automatic_output_is_configured_without_credentials(self):
        config = json.loads((ROOT / "automation.json").read_text(encoding="utf-8"))
        self.assertEqual(config["output_spreadsheet_id"], "1V29QFBur5s315e8ChtLvat4EqkBjMeSQ_ZK6QNXGbtk")
        self.assertEqual(config["refresh_minutes"], 60)
        self.assertEqual(config["static_sources"], ["intervenciones"])
        self.assertNotIn("documents", config["output_tabs"])

    def test_apps_script_writes_only_sanitized_survey_fields(self):
        source = (ROOT / "automation" / "Code.gs").read_text(encoding="utf-8")
        survey_fields = source.split("const SURVEY_SAFE_FIELDS = [", 1)[1].split("];", 1)[0].casefold()
        people_fields = source.split("const PEOPLE_SAFE_FIELDS = [", 1)[1].split("];", 1)[0].casefold()
        self.assertNotIn("titular_servicio_dni", survey_fields)
        self.assertNotIn("encuestado_dni", people_fields)
        self.assertIn("buildSurveyOutput(surveys)", source)
        self.assertIn("selectColumns(table, SURVEY_SAFE_FIELDS)", source)
        self.assertIn("selectColumns(people, PEOPLE_SAFE_FIELDS)", source)
        self.assertIn("['survey_uuid','usuario_id','vinculo_encuesta']", source)

    def test_google_csv_reader_forces_one_header_row(self):
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

            def read(self):
                return b'"Usua_ID","Alta"\n"0100-1",""\n'

        with patch("automatic_data_access.urlopen", return_value=FakeResponse()) as mocked:
            rows = _sheet_csv("sheet-id", "usuarios_alta")

        self.assertEqual(rows[0], ["Usua_ID", "Alta"])
        self.assertIn("headers=1", mocked.call_args.args[0].full_url)

    def test_google_xlsx_reader_keeps_filtered_or_hidden_neighborhood_rows(self):
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Listado barrios"
        sheet.append(["nota"])
        sheet.append(["id renabap", "nombre del barrio"])
        for number in range(1, 202):
            sheet.append([number, f"Barrio {number}"])
        for row_number in range(4, 203):
            sheet.row_dimensions[row_number].hidden = True
        payload = BytesIO()
        workbook.save(payload)

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

            def read(self):
                return payload.getvalue()

        with patch("automatic_data_access.urlopen", return_value=FakeResponse()):
            rows = _sheet_xlsx("sheet-id", "Listado barrios", "A2:B")

        self.assertEqual(rows[0], ["id renabap", "nombre del barrio"])
        self.assertEqual(len(rows) - 1, 201)

    def test_derived_links_have_only_non_document_fields(self):
        payload = json.loads((ROOT / "survey_links.json").read_text(encoding="utf-8"))
        rows = payload["rows"]

        self.assertEqual(rows[0], ["survey_uuid", "usuario_id", "vinculo_encuesta"])
        self.assertTrue(all(len(row) == 3 for row in rows))

    def test_published_snapshot_excludes_document_columns_and_tables(self):
        with ZipFile(ROOT / "trial_snapshot.zip") as archive:
            names = set(archive.namelist())
            self.assertNotIn("usuarios_documentos.json", names)
            for name in ("encuestas.json", "personas.json"):
                rows = json.loads(archive.read(name))
                headers = {str(value).casefold() for value in rows[0]}
                self.assertFalse(any("dni" in header or header.startswith("doc") for header in headers))

    def test_published_debt_contains_only_required_non_identity_columns(self):
        expected = ["usuario id", "Estado", "Vdo 30 días", "Vdo 30-60", "Vdo 60-90", "Vdo 90-120", "Vdo 120-270", "Vdo 270 días", "Subtotal II"]
        with ZipFile(ROOT / "trial_snapshot.zip") as archive:
            rows = json.loads(archive.read("deuda.json"))

        self.assertEqual(rows[0], expected)
        self.assertEqual(len(rows) - 1, 6299)
        forbidden = {"nombre", "persona", "cuenta", "subtotal i", "antes 1er vto", "antes 2do vto", "antes 3er vto"}
        self.assertTrue(forbidden.isdisjoint({str(value).casefold() for value in rows[0]}))

    def test_published_debt_receipts_contains_only_id_and_count(self):
        with ZipFile(ROOT / "trial_snapshot.zip") as archive:
            rows = json.loads(archive.read("deuda_comprobantes.json"))

        self.assertEqual(rows[0], ["Id usuario", "Comp deuda"])
        self.assertEqual(len(rows) - 1, 9527)

    def test_published_app_has_no_manual_source_uploads(self):
        app_source = (ROOT / "app.py").read_text(encoding="utf-8")
        self.assertNotIn("st.file_uploader", app_source)
        self.assertNotIn("Usuario Alta · CSV", app_source)

    def test_published_neighborhoods_use_new_source_schema(self):
        raw, _ = load_local()
        self.assertEqual(
            raw["barrios"][0],
            ["Tipo de barrio", "Ingresó en PASE", "Situacion PASE", "Es barrio renabap?", "id renabap", "nombre del barrio", "viviendas", "departamento", "localidad"],
        )
        dataset = build_dataset(raw)
        self.assertEqual(len(dataset.neighborhoods), 201)
        self.assertTrue(set(dataset.neighborhoods.tipo_pase).issubset({"BLANDO", "DURO", "No es PASE"}))
        self.assertEqual(int(dataset.users.deuda_fuente_disponible.sum()), 6299)
        self.assertEqual(int(dataset.users.tiene_deuda.sum()), 6410)
        self.assertEqual(int((~dataset.users.deuda_fuente_disponible).sum()), 3228)
        self.assertEqual(dataset.users.estado_deuda.value_counts().to_dict(), {"Deuda reciente": 4862, "Sin deuda": 3117, "Deuda vencida": 865, "Incobrable +270": 683})
        aging = dataset.users.loc[dataset.users.deuda_positiva_bruta.gt(0), "deuda_90_mas_pct"]
        self.assertTrue(aging.notna().all())
        self.assertTrue(aging.between(0, 100).all())
        self.assertTrue(set(dataset.users.loc[dataset.users.estado_codigo.notna(), "estado_suministro"]).issubset({"Conectado", "Aviso de corte", "Suspendido", "Corte"}))
        example = dataset.users.loc[dataset.users.usuario_id.eq("1400-555332-000001")].iloc[0]
        self.assertEqual(example.comp_deuda, 5)
        self.assertTrue(dataset.users.loc[~dataset.users.tiene_deuda, "comp_deuda"].eq(0).all())

    def test_optional_debt_receipt_count_is_used_without_estimation(self):
        raw, _ = load_local()
        raw["deuda"][0].append("Comp deuda")
        for index, row in enumerate(raw["deuda"][1:]):
            row.append("4" if index == 0 else "")

        dataset = build_dataset(raw)

        self.assertEqual(dataset.users.loc[dataset.users.usuario_id.eq(raw["deuda"][1][0]), "comp_deuda"].iloc[0], 4)
        self.assertTrue(dataset.users.loc[dataset.users.usuario_id.eq(raw["deuda"][2][0]), "comp_deuda"].isna().all())


if __name__ == "__main__":
    unittest.main()
