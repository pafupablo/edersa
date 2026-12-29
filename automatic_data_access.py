"""Lectura automática de fuentes públicas y salidas depuradas."""
import csv
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO, StringIO
import json
import re
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zipfile import ZipFile

from openpyxl import load_workbook
from openpyxl.utils.cell import column_index_from_string

from data_access import ROOT, SOURCES, add_derived_sources

AUTOMATION_PATH = ROOT / "automation.json"
AUTOMATION = json.loads(AUTOMATION_PATH.read_text(encoding="utf-8")) if AUTOMATION_PATH.exists() else {}


def automatic_available():
    return bool(AUTOMATION.get("output_spreadsheet_id"))


def _sheet_csv(spreadsheet_id, worksheet, cell_range=None, timeout=120):
    params = {"tqx": "out:csv", "sheet": worksheet, "headers": 1}
    if cell_range:
        params["range"] = cell_range
    url = f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}/gviz/tq?{urlencode(params)}"
    request = Request(url, headers={"User-Agent": "EdERSA-Streamlit/1.0"})
    with urlopen(request, timeout=timeout) as response:
        content = response.read().decode("utf-8-sig")
    if content.lstrip().startswith("<"):
        raise RuntimeError(f"Google no entregó una tabla CSV para la pestaña {worksheet}.")
    rows = list(csv.reader(StringIO(content)))
    if not rows:
        raise RuntimeError(f"La pestaña {worksheet} está vacía.")
    width = len(rows[0])
    return [row + [""] * (width - len(row)) for row in rows]


def _sheet_xlsx(spreadsheet_id, worksheet, cell_range=None, timeout=120):
    """Read every worksheet row, including rows hidden by a Google Sheets filter."""
    url = f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}/export?format=xlsx"
    request = Request(url, headers={"User-Agent": "EdERSA-Streamlit/1.0"})
    with urlopen(request, timeout=timeout) as response:
        content = response.read()
    workbook = load_workbook(BytesIO(content), read_only=True, data_only=True)
    if worksheet not in workbook.sheetnames:
        raise RuntimeError(f"No existe la pestaña {worksheet}.")
    sheet = workbook[worksheet]
    if sheet.max_row is None or sheet.max_column is None:
        sheet.calculate_dimension(force=True)
    min_col, min_row, max_col, max_row = 1, 1, sheet.max_column, sheet.max_row
    if cell_range:
        match = re.fullmatch(r"([A-Za-z]+)(\d*):([A-Za-z]+)(\d*)", cell_range.strip())
        if not match:
            raise RuntimeError(f"Rango no compatible para {worksheet}: {cell_range}.")
        min_col = column_index_from_string(match.group(1))
        min_row = int(match.group(2) or 1)
        max_col = column_index_from_string(match.group(3))
        max_row = int(match.group(4) or sheet.max_row)
    rows = [
        ["" if value is None else value for value in row]
        for row in sheet.iter_rows(min_row=min_row, max_row=max_row, min_col=min_col, max_col=max_col, values_only=True)
        if any(value not in (None, "") for value in row)
    ]
    workbook.close()
    if not rows:
        raise RuntimeError(f"La pestaña {worksheet} está vacía.")
    return rows


def _snapshot_source(key):
    snapshot_zip = ROOT / "trial_snapshot.zip"
    if not snapshot_zip.exists():
        raise RuntimeError(f"Falta la copia de respaldo de {key}.")
    with ZipFile(snapshot_zip) as archive:
        return json.loads(archive.read(f"{key}.json"))


def load_automatic():
    """Lee fuentes públicas y la salida depurada generada cada hora."""
    if not automatic_available():
        raise RuntimeError("No está configurada la salida automática.")
    output_id = AUTOMATION["output_spreadsheet_id"]
    output_tabs = AUTOMATION.get("output_tabs", {})
    static_sources = set(AUTOMATION.get("static_sources", []))
    def read_source(item):
        key, source = item
        output_tab = output_tabs.get(key)
        if key in static_sources:
            return key, _snapshot_source(key)
        if output_tab:
            return key, _sheet_csv(output_id, output_tab)
        if source.get("read_mode") == "xlsx":
            return key, _sheet_xlsx(source["id"], source["worksheet"], source.get("range"))
        return key, _sheet_csv(source["id"], source["worksheet"], source.get("range"))

    # Las fuentes son independientes. Leerlas en paralelo evita sumar la
    # latencia de cada exportaciÃ³n de Google Sheets en la primera carga.
    with ThreadPoolExecutor(max_workers=min(8, max(1, len(SOURCES)))) as executor:
        raw = dict(executor.map(read_source, SOURCES.items()))

    with ThreadPoolExecutor(max_workers=2) as executor:
        survey_links_future = executor.submit(_sheet_csv, output_id, output_tabs.get("survey_links", "survey_links"))
        status_future = executor.submit(_sheet_csv, output_id, output_tabs.get("status", "actualizacion"))
        raw["survey_links"] = survey_links_future.result()
        status = status_future.result()
    metadata = {row[0]: row[1] for row in status[1:] if len(row) >= 2 and row[0]}
    fetched_at = metadata.get("actualizado_utc", "Actualización automática sin fecha")
    return add_derived_sources(raw), fetched_at
