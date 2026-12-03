"""Lectura automática y de respaldo, sin exponer documentos personales."""
import csv
from io import StringIO
import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zipfile import ZipFile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCES = json.loads((ROOT / "sources.json").read_text(encoding="utf-8"))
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


def local_available():
    required = [key for key, source in SOURCES.items() if not source.get("optional_local")]
    return (ROOT / "trial_snapshot.zip").exists() or all((ROOT / "data" / f"{key}.json").exists() for key in required)


def empty_optional_source(source):
    return [source.get("empty_headers", [])]


def _snapshot_source(key):
    snapshot_zip = ROOT / "trial_snapshot.zip"
    if not snapshot_zip.exists():
        raise RuntimeError(f"Falta la copia de respaldo de {key}.")
    with ZipFile(snapshot_zip) as archive:
        return json.loads(archive.read(f"{key}.json"))


def add_derived_links(raw):
    """Adjunta vínculos ya resueltos sin cargar documentos personales."""
    path = ROOT / "survey_links.json"
    if not path.exists():
        raw["survey_links"] = []
        return raw
    payload = json.loads(path.read_text(encoding="utf-8"))
    rows = payload.get("rows", [])
    if not isinstance(rows, list):
        raise ValueError("survey_links.json no contiene una tabla válida.")
    raw["survey_links"] = rows
    return raw


def load_local():
    snapshot_zip = ROOT / "trial_snapshot.zip"
    if snapshot_zip.exists():
        with ZipFile(snapshot_zip) as archive:
            names = set(archive.namelist())
            raw = {
                key: json.loads(archive.read(f"{key}.json")) if f"{key}.json" in names else empty_optional_source(source)
                for key, source in SOURCES.items()
            }
            metadata = json.loads(archive.read("snapshot.json"))
        return add_derived_links(raw), metadata.get("fetched_at", "Copia de prueba sin fecha")
    raw = {
        key: json.loads((ROOT / "data" / f"{key}.json").read_text(encoding="utf-8"))
        if (ROOT / "data" / f"{key}.json").exists() else empty_optional_source(source)
        for key, source in SOURCES.items()
    }
    metadata_path = ROOT / "data" / "snapshot.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8")) if metadata_path.exists() else {}
    return add_derived_links(raw), metadata.get("fetched_at", "Copia local sin fecha")
