"""Lectura automática de fuentes públicas y salidas depuradas."""
import csv
from io import StringIO
import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zipfile import ZipFile

from data_access import ROOT, SOURCES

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
    raw = {}
    for key, source in SOURCES.items():
        output_tab = output_tabs.get(key)
        if key in static_sources:
            raw[key] = _snapshot_source(key)
        elif output_tab:
            raw[key] = _sheet_csv(output_id, output_tab)
        else:
            raw[key] = _sheet_csv(source["id"], source["worksheet"], source.get("range"))
    raw["survey_links"] = _sheet_csv(output_id, output_tabs.get("survey_links", "survey_links"))
    status = _sheet_csv(output_id, output_tabs.get("status", "actualizacion"))
    metadata = {row[0]: row[1] for row in status[1:] if len(row) >= 2 and row[0]}
    fetched_at = metadata.get("actualizado_utc", "Actualización automática sin fecha")
    return raw, fetched_at
