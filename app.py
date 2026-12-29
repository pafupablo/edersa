from __future__ import annotations

import html
import io
import json
from pathlib import Path
import pandas as pd
import plotly.express as px
import streamlit as st

from data_access import ROOT, SOURCES, load_local, local_available
from automatic_data_access import automatic_available, load_automatic
from model import DataError, UNKNOWN, FINANCIAL_STATUS_ORDER, MIN_CONSUMPTION, build_dataset, evolution_statistics, group_debt_statistics, group_statistics, label_period, general_consumption_trend, format_tenure, user_tenure_snapshot
from sidebar_filters import barrio_renabap_label, filter_household_survey_status, filter_user_median_range, pase_filter_label
from user_table import debt_in_thousands, short_barrio, short_consumption, short_pase, short_solutions, short_supply
from charts import evolution_chart, individual_history_chart, trend_sparkline_svg
from characterization import render_characterization, render_linked_household
from households import render_household_sheet
from neighborhoods import render_neighborhoods
from selection_state import merge_visible_selection, selection_action, selection_counts
from payments_view import bimonth_label, payment_group_table, render_payments, with_bimonths

st.set_page_config(page_title="EdERSA · Explorador", page_icon="◉", layout="wide")

st.markdown("""<style>
.block-container{padding-top:3.5rem;padding-bottom:3rem;max-width:1550px}
[data-testid="stSidebar"]{background:#30598F}
[data-testid="stSidebar"] *{color:#E5EEF5}
[data-testid="stSidebar"] input{color:#152B42}
[data-testid="stSidebar"] [data-baseweb="select"] *{color:#152B42}
[data-testid="stSidebar"] button,[data-testid="stSidebar"] button *{color:#152B42}
[data-testid="stSidebar"] [data-testid="stButton"] button{background:#FFC600;border-color:#FFC600}
h1,h2,h3{letter-spacing:-.035em}
.eyebrow{font-size:.72rem;font-weight:700;letter-spacing:.16em;color:#1B5798;margin-bottom:.4rem}
.intro{color:#5B6E80;font-size:1rem;max-width:850px;line-height:1.6}
.badge{display:inline-block;padding:5px 11px;border-radius:20px;background:#FFF3C7;color:#234B7B;font-size:.75rem;font-weight:600}
.section-sticky{background:rgba(255,255,255,.96);border-bottom:1px solid #DFE7EF;color:#30598F;font-size:.88rem;font-weight:700;padding:10px 2px;backdrop-filter:blur(8px)}
[data-testid="stElementContainer"]:has(.section-sticky){position:sticky;top:2.85rem;z-index:999;background:white}
.signal-card{background:white;border:1px solid #E1E8EF;padding:18px;border-radius:12px;min-height:108px;box-sizing:border-box}
.signal-label{color:#5B6E80;font-size:.82rem;margin-bottom:12px}
.signal-value{display:flex;align-items:center;gap:10px;font-size:1.18rem;font-weight:650;line-height:1.25}
.signal-dot{width:16px;height:16px;border-radius:50%;box-shadow:0 0 0 4px var(--signal-soft);background:var(--signal-color);flex:0 0 auto}
[data-testid="stMetric"]{background:white;border:1px solid #E1E8EF;padding:18px;border-radius:12px}
[data-testid="stMetricLabel"]{color:#5B6E80;font-size:.82rem}
[data-testid="stMetricValue"]{font-size:1.9rem}
[data-testid="stDataFrame"]{border-radius:10px}
[data-testid="stDataFrame"] [role="columnheader"],[data-testid="stDataEditor"] [role="columnheader"]{justify-content:center;text-align:center}
[data-testid="stDataFrame"] [role="gridcell"],[data-testid="stDataEditor"] [role="gridcell"]{justify-content:center;text-align:center}
[data-testid="stDataFrame"] [role="gridcell"]>div,[data-testid="stDataEditor"] [role="gridcell"]>div{justify-content:center;text-align:center;width:100%}
.mode-banner{border:2px solid var(--mode-accent);border-left-width:8px;border-radius:14px;padding:15px 18px;margin:12px 0 18px;background:var(--mode-soft)}
.mode-banner h3{color:var(--mode-accent);font-size:1.28rem;margin:0 0 4px}
.mode-banner p{color:#455E73;font-size:.9rem;line-height:1.4;margin:0}
.st-key-user_table_mode [data-testid="stButtonGroup"],.st-key-household_table_mode [data-testid="stButtonGroup"]{gap:12px}
.st-key-user_table_mode button,.st-key-household_table_mode button{min-height:58px!important;border:2px solid #B7C6D5!important;border-radius:12px!important;font-size:1rem!important;font-weight:750!important;box-shadow:0 2px 7px rgba(30,65,100,.08)}
.st-key-user_table_mode button:hover,.st-key-household_table_mode button:hover{border-color:#30598F!important;transform:translateY(-1px)}
.universe-counter{display:flex;align-items:center;justify-content:space-between;gap:18px;background:#EEF5FC;border:1px solid #BDD0E4;border-left:7px solid #30598F;border-radius:12px;padding:13px 17px;margin:10px 0 14px}
.universe-counter span{color:#536D84;font-size:.82rem;font-weight:700;text-transform:uppercase;letter-spacing:.06em}
.universe-counter strong{color:#234B7B;font-size:1.2rem;line-height:1.2;text-align:right}
.source-foot{color:#64798B;font-size:.78rem;padding-top:15px;border-top:1px solid #DFE7EF;margin-top:25px}
@media(max-width:1100px){
 [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]){flex-wrap:wrap}
 [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) > [data-testid="stColumn"]{min-width:calc(50% - 1rem);flex:1 1 calc(50% - 1rem)}
}
</style>""", unsafe_allow_html=True)

COLORS = ["#30598F", "#EBAE00", "#008DB8", "#6E86AF", "#B27D00", "#8ABBD6", "#634C99", "#52705A", "#AE6672", "#806B51", "#576070", "#B6A3CF"]

FILTER_ICONS = {
    "Fuente de datos": "🔄",
    "Departamento": "🗺️",
    "Localidad": "📍",
    "Barrio RENABAP": "🏠",
    "Barrio de la encuesta": "🏠",
    "Estado del suministro": "⚡",
    "Situación de deuda": "💵",
    "Encuesta de hogar vinculada": "📋",
    "Programa": "🎯",
    "Ejecución registrada · cualquier fecha": "🛠️",
    "Registro de gas": "🔥",
    "Con consumo ≥100 en algún período": "📊",
    "Buscar Usua_ID o NIS": "🔎",
    "Manzana": "▦",
    "Lote": "📐",
    "Universo de lectura": "🔗",
    "Períodos consumidos": "📅",
}


def filter_label(label):
    """Add a compact visual cue without changing widget keys or filter logic."""
    icon = FILTER_ICONS.get(label)
    return f"{icon} {label}" if icon else label


def fmt(value, decimals=0):
    if pd.isna(value):
        return "—"
    return f"{value:,.{decimals}f}".replace(",", "_").replace(".", ",").replace("_", ".")


@st.cache_data(ttl=3600, show_spinner=False)
def xlsx_bytes(frame):
    safe = frame.copy()
    # El modelo normaliza texto a object para acelerar cruces; incluir "str"
    # en select_dtypes rompe con Pandas 3 cuando ese dtype no estÃ¡ habilitado.
    for col in safe.select_dtypes(include=["object"]).columns:
        safe[col] = safe[col].map(lambda v: "'" + v if isinstance(v, str) and v.startswith(("=", "+", "-", "@", "\t", "\r")) else v)
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        safe.to_excel(writer, index=False, sheet_name="Datos")
        worksheet = writer.sheets["Datos"]
        worksheet.freeze_panes = "A2"
        worksheet.auto_filter.ref = worksheet.dimensions
        for column_cells in worksheet.columns:
            width = min(max(max(len(str(cell.value or "")) for cell in column_cells) + 2, 10), 42)
            worksheet.column_dimensions[column_cells[0].column_letter].width = width
    return output.getvalue()


USER_LISTING_COLUMNS = {
    "usuario_id": "Usua_ID", "nis": "NIS", "deuda_60_mas": "Deuda >60 días",
    "estado_deuda": "Situación de deuda", "estado_suministro": "Estado del suministro", "mediana_usuario": "Mediana",
    "cantidad_consumos": "Mediciones de consumo", "tipo_consumo": "Tipo de consumo",
    "barrio": "Barrio", "localidad": "Localidad", "tipo_pase": "Tipo PASE",
    "programa_grupo": "Programa", "intervencion_tipos": "Soluciones registradas",
    "ejecuciones_etiquetas": "Intervenciones ejecutadas",
}


def enrich_user_view(users, latest_raw, selected_consumption, raw_consumption, tenure_snapshot, interventions):
    metrics = latest_raw[["usuario_id", "consumo"]].rename(columns={"consumo": "consumo_ultimo"})
    view = users.merge(metrics, on="usuario_id", how="left", validate="one_to_one")
    medians = selected_consumption.groupby("usuario_id").consumo.median()
    view["mediana_usuario"] = view.usuario_id.map(medians)
    view["cantidad_consumos"] = view.usuario_id.map(raw_consumption.groupby("usuario_id").size()).fillna(0).astype(int)
    tenure_by_user = tenure_snapshot.set_index("usuario_id")
    view["antiguedad_meses"] = view.usuario_id.map(tenure_by_user.antiguedad_meses)
    view["antiguedad_grupo"] = view.usuario_id.map(tenure_by_user.antiguedad_grupo.astype("object"))
    executed_events = interventions.loc[interventions.vinculo.eq("Confirmado") & ~interventions.duplicado_exacto & interventions.estado.eq("Ejecutada")]
    executed_labels = executed_events.groupby("usuario_id").solucion.agg(lambda values: "; ".join(sorted(set(values))))
    view["ejecuciones_etiquetas"] = view.usuario_id.map(executed_labels).fillna("Sin ejecución registrada")
    # La clasificaciÃ³n es condicional por columna; evitar apply(axis=1), que
    # construye una Serie por usuario y vuelve lenta la ficha con miles de filas.
    latest_values = view["consumo_ultimo"]
    medians_values = view["mediana_usuario"]
    readings_values = view["cantidad_consumos"]
    consumption_labels = pd.Series("Sin historial", index=view.index, dtype=object)
    consumption_labels = consumption_labels.mask(readings_values.gt(0), "Sin dato reciente")
    consumption_labels = consumption_labels.mask(latest_values.notna() & latest_values.lt(MIN_CONSUMPTION), "Consumo bajo")
    consumption_labels = consumption_labels.mask(latest_values.notna() & latest_values.ge(MIN_CONSUMPTION), "Consumo normal")
    consumption_labels = consumption_labels.mask(medians_values.gt(1000) | latest_values.gt(1000), "Consumo crÃ­tico")
    view["tipo_consumo"] = consumption_labels
    return view


def user_listing(view):
    return view[list(USER_LISTING_COLUMNS)].rename(columns=USER_LISTING_COLUMNS).reset_index(drop=True)


def user_export(view, latest_period):
    export = user_listing(view)
    export.insert(2, "Fecha de alta", view.fecha_alta.map(lambda value: value.strftime("%d/%m/%Y") if pd.notna(value) else UNKNOWN).reset_index(drop=True))
    export.insert(3, f"Antigüedad al cierre · {label_period(latest_period)}", view.antiguedad_meses.map(format_tenure).reset_index(drop=True))
    return export


def median_style(value):
    if pd.isna(value):
        return ""
    if value > 1000:
        return "background-color: #FDE2E2; color: #9F1239; font-weight: bold"
    if value >= 800:
        return "background-color: #FFF0B3; color: #754900; font-weight: bold"
    return ""


SIGNAL_COLORS = {
    "Conectado": ("#2E7D32", "#DFF3E4", "#1F5B31"),
    "Aviso de corte": ("#EBAE00", "#FFF1BF", "#725000"),
    "Suspendido": ("#E46F1A", "#FDE8D7", "#8A3B00"),
    "Corte": ("#D13C42", "#FDE2E2", "#8D1E2B"),
    "Con deuda": ("#D13C42", "#FDE2E2", "#8D1E2B"),
    "Al día": ("#2E7D32", "#DFF3E4", "#1F5B31"),
    "En plan de pago": ("#2C7A9B", "#DCEFF5", "#174B61"),
    "Recuperable": ("#EBAE00", "#FFF1BF", "#725000"),
    "Moroso": ("#E46F1A", "#FDE8D7", "#8A3B00"),
    "Crónico": ("#D13C42", "#FDE2E2", "#8D1E2B"),
    "Difícil recupero": ("#7A1730", "#F3D8DF", "#551020"),
    "Sin datos": ("#7A8793", "#E9EEF2", "#4B5965"),
    "Consumo normal": ("#2E7D32", "#DFF3E4", "#1F5B31"),
    "Consumo bajo": ("#EBAE00", "#FFF1BF", "#725000"),
    "Consumo crítico": ("#D13C42", "#FDE2E2", "#8D1E2B"),
    "Sin dato reciente": ("#7A8793", "#E9EEF2", "#4B5965"),
    "Sin historial": ("#7A8793", "#E9EEF2", "#4B5965"),
    UNKNOWN: ("#7A8793", "#E9EEF2", "#4B5965"),
}


def signal_style(value):
    color, soft, text_color = SIGNAL_COLORS.get(value, SIGNAL_COLORS[UNKNOWN])
    return f"background-color:{soft};color:{text_color};font-weight:700;border-left:5px solid {color}"


def style_user_table(frame, visible_columns):
    # Pandas Styler genera HTML por celda y se vuelve muy costoso con el padrÃ³n
    # completo. Para universos grandes, la configuraciÃ³n de columnas de
    # Streamlit ya aporta formato y dejamos la tabla en formato Arrow directo.
    if len(frame) > 2000:
        return frame
    styled = frame.style
    if "Mediana" in visible_columns:
        styled = styled.map(median_style, subset=["Mediana"])
    signal_values = {"Normal": "Consumo normal", "Bajo": "Consumo bajo", "Crítico": "Consumo crítico", "Sin dato": "Sin dato reciente"}
    for column in ("Situación de deuda", "Suministro", "Consumo"):
        if column in visible_columns:
            styled = styled.map(lambda value: signal_style(signal_values.get(value, value)), subset=[column])
    formatters = {}
    if "Mediana" in visible_columns:
        formatters["Mediana"] = lambda value: fmt(value, 0)
    if "Mediciones" in visible_columns:
        formatters["Mediciones"] = lambda value: fmt(value, 0)
    return styled.format(formatters, na_rep="—").set_properties(**{"text-align": "center"}).set_table_styles([{"selector": "th", "props": [("text-align", "center")]}])


def signal_card(label, value):
    color, soft, text_color = SIGNAL_COLORS.get(value, SIGNAL_COLORS[UNKNOWN])
    st.markdown(
        f'<div class="signal-card" style="--signal-color:{color};--signal-soft:{soft}">'
        f'<div class="signal-label">{html.escape(label)}</div>'
        f'<div class="signal-value" style="color:{text_color}"><span class="signal-dot"></span>{html.escape(str(value))}</div></div>',
        unsafe_allow_html=True,
    )


def user_title_with_copy(user_id):
    """Render the user ID as a title with a clipboard button beside it."""
    safe_id = html.escape(str(user_id))
    javascript_id = json.dumps(str(user_id)).replace("</", "<\\/")
    st.iframe(
        f"""
        <div class="user-title-row">
          <h3>{safe_id}</h3>
          <button id="copy-user-id" type="button" onclick="copyUserId()" aria-label="Copiar ID de usuario" title="Copiar ID de usuario">
            <span aria-hidden="true">⧉</span><span id="copy-label">Copiar ID</span>
          </button>
        </div>
        <script>
          const userId = {javascript_id};
          async function copyUserId() {{
            const button = document.getElementById("copy-user-id");
            const label = document.getElementById("copy-label");
            try {{
              if (navigator.clipboard && window.isSecureContext) {{
                await navigator.clipboard.writeText(userId);
              }} else {{
                const input = document.createElement("textarea");
                input.value = userId;
                input.style.position = "fixed";
                input.style.opacity = "0";
                document.body.appendChild(input);
                input.focus();
                input.select();
                document.execCommand("copy");
                input.remove();
              }}
              label.textContent = "Copiado";
              button.classList.add("copied");
              setTimeout(() => {{ label.textContent = "Copiar ID"; button.classList.remove("copied"); }}, 1600);
            }} catch (error) {{
              label.textContent = "No se pudo copiar";
              setTimeout(() => {{ label.textContent = "Copiar ID"; }}, 2000);
            }}
          }}
        </script>
        <style>
          html,body{{margin:0;background:transparent;font-family:Arial,sans-serif;color:#36506B}}
          .user-title-row{{display:flex;align-items:center;gap:12px;min-height:48px}}
          h3{{margin:0;font-size:1.75rem;line-height:1.2;letter-spacing:-.035em;color:#152B42}}
          button{{display:inline-flex;align-items:center;gap:7px;padding:7px 11px;border:1px solid #B9C8D8;border-radius:8px;background:#FFF;color:#30598F;font-size:.82rem;font-weight:600;cursor:pointer}}
          button:hover{{border-color:#30598F;background:#F4F8FC}}
          button:focus-visible{{outline:3px solid rgba(48,89,143,.25);outline-offset:2px}}
          button.copied{{border-color:#2E7D32;color:#2E7D32;background:#F0F8F2}}
        </style>
        """,
        height=58,
        alt=f"ID de usuario {safe_id} con botón para copiar",
    )


def chart(fig, key=None, height=320, top_margin=15, plot_background="rgba(0,0,0,0)"):
    fig.update_layout(template="plotly_white", height=height, margin=dict(l=12, r=12, t=top_margin, b=15), font=dict(family="Arial", color="#36506B"), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor=plot_background, colorway=COLORS, legend_title_text="", separators=",.")
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(gridcolor="#E6EDF2")
    st.plotly_chart(fig, width="stretch", key=key, config={"displaylogo": False})


@st.cache_resource(ttl=3600, show_spinner=False)
def cached_load(mode, model_version):
    raw, fetched_at = load_automatic() if mode == "Actualización automática" else load_local()
    return build_dataset(raw), fetched_at


def source_controls(options, mode):
    with st.sidebar:
        st.divider()
        st.caption("FUENTES Y ACTUALIZACIÓN")
        st.selectbox(filter_label("Fuente de datos"), options, index=options.index(mode), key="source_mode")
        if st.button("↻ Actualizar datos", width="stretch"):
            cached_load.clear()
            st.rerun()


with st.sidebar:
    st.markdown("### ◉ EdERSA")
    st.caption("EXPLORADOR DE USUARIOS")
    options = []
    if automatic_available():
        options.append("Actualización automática")
    if local_available():
        options.append("Copia de respaldo")
    if not options:
        st.info("Falta configurar el acceso a las fuentes.")
        st.markdown("Consultá la guía de conexión del proyecto.")
        st.stop()
    mode = st.session_state.get("source_mode", options[0])
    if mode not in options:
        mode = options[0]
        st.session_state["source_mode"] = mode

try:
    with st.spinner("Relacionando usuarios, barrios y consumos…"):
        dataset, fetched_at = cached_load(mode, "automatic-sources-v4-bimonthly-billing")
except DataError as exc:
    source_controls(options, mode)
    st.error(str(exc))
    st.info("Se detuvo la consulta para evitar resultados duplicados o cruces incorrectos. Corregí la fuente y actualizá los datos.")
    st.stop()
except Exception:
    source_controls(options, mode)
    st.error("No se pudieron leer las fuentes automáticas. La aplicación no muestra datos parciales ni mezcla actualizaciones.")
    st.info("Podés volver a intentar con ‘Actualizar datos’.")
    st.stop()

if mode == "Actualización automática":
    st.info(f"Actualización automática cada hora · última salida: {fetched_at} · el DNI se usa solo para el cruce y no se publica. Intervenciones y Pagos conservan sus resúmenes vigentes hasta la próxima actualización específica de esas fuentes.")
else:
    st.warning(f"Se está usando la copia de respaldo · lectura: {fetched_at}.")

u, c, interventions = dataset.users, dataset.consumption, dataset.interventions
all_periods = sorted(c.periodo.unique())
all_periods = [pd.Timestamp(p) for p in all_periods]

with st.sidebar:
    st.divider()
    section = st.radio("Navegación", ["General", "Ficha usuarios", "Ficha hogares", "Barrios", "Comparar grupos", "Intervenciones", "Pagos", "Encuestas hogares", "Fuente y metodología"], label_visibility="collapsed", key="navigation")
    st.divider()
    st.markdown("#### Selección de encuestas" if section in ("Ficha hogares", "Encuestas hogares") else "#### Selección de barrios" if section == "Barrios" else "#### Selección de usuarios")
    if st.button("Limpiar filtros", width="stretch"):
        for key in list(st.session_state):
            if key.startswith(("filter_", "survey_filter_", "barrio_filter_", "user_median_")) or key == "barrio_detail":
                del st.session_state[key]
        st.rerun()

    filtered = u.copy()

    def multiselect_filter(label, column, format_func=str, order=None):
        global filtered
        values = sorted(filtered[column].dropna().astype(str).unique())
        if order:
            values = [value for value in order if value in values] + [value for value in values if value not in order]
        key = f"filter_{column}"
        if key in st.session_state:
            st.session_state[key] = [v for v in st.session_state[key] if v in values]
        selected = st.multiselect(filter_label(label), values, key=key, placeholder="Todos", format_func=format_func)
        if selected:
            filtered = filtered.loc[filtered[column].isin(selected)]

    if section in ("Ficha hogares", "Encuestas hogares"):
        survey_selected = dataset.surveys.records.copy()
        def survey_filter(label, column):
            global survey_selected
            values = sorted(survey_selected[column].dropna().astype(str).unique())
            key = "survey_filter_" + column
            if key in st.session_state:
                st.session_state[key] = [v for v in st.session_state[key] if v in values]
            selection = st.multiselect(filter_label(label), values, key=key, placeholder="Todos")
            if selection:
                survey_selected = survey_selected.loc[survey_selected[column].astype(str).isin(selection)]
        survey_filter("Departamento", "departamento_encuesta")
        survey_filter("Localidad", "localidad_encuesta")
        survey_filter("Barrio de la encuesta", "barrio_encuesta")
        survey_filter("Tipo PASE del barrio", "tipo_pase_encuesta")
        with st.expander("Ubicación y vínculo al padrón"):
            survey_filter("Manzana", "manzana")
            survey_filter("Lote", "lote")
            scope = st.selectbox(filter_label("Universo de lectura"), ["Todas las encuestas", "Solo vínculo confirmado con el padrón"], key="survey_filter_scope")
            if scope != "Todas las encuestas":
                survey_selected = survey_selected.loc[survey_selected.usuario_id.ne("")]
        st.caption(f"{fmt(survey_selected.residencial.sum())} encuestas residenciales completas")
        st.caption("Esta sección utiliza filtros de encuestas y conserva los hogares sin vínculo confirmado al padrón.")
    elif section == "Barrios":
        neighborhoods_selected = dataset.neighborhoods.copy()
        neighborhoods_selected["etiqueta_barrio"] = neighborhoods_selected.barrio + " · " + neighborhoods_selected.localidad + " · " + neighborhoods_selected.renabap
        def barrio_filter(label, column, format_func=str):
            global neighborhoods_selected
            values = sorted(neighborhoods_selected[column].dropna().astype(str).unique())
            key = "barrio_filter_" + column
            if key in st.session_state:
                st.session_state[key] = [value for value in st.session_state[key] if value in values]
            selected = st.multiselect(filter_label(label), values, key=key, placeholder="Todos", format_func=format_func)
            if selected:
                neighborhoods_selected = neighborhoods_selected.loc[neighborhoods_selected[column].isin(selected)]
        barrio_filter("Departamento", "departamento_barrio")
        barrio_filter("Localidad", "localidad")
        barrio_filter("Barrio RENABAP", "etiqueta_barrio", format_func=barrio_renabap_label)
        barrio_filter("Tipo PASE", "tipo_pase")
        st.caption(f"{fmt(len(neighborhoods_selected))} de {fmt(len(dataset.neighborhoods))} barrios. Se incluyen también los que no tienen usuarios en el padrón.")
    else:
        multiselect_filter("Departamento", "departamento")
        multiselect_filter("Localidad", "localidad")
        multiselect_filter("Barrio RENABAP", "barrio_etiqueta", format_func=barrio_renabap_label)
        multiselect_filter("PASE", "tipo_pase", format_func=pase_filter_label)
        multiselect_filter("Estado del suministro", "estado_suministro")
        multiselect_filter("Situación de deuda", "estado_deuda", order=FINANCIAL_STATUS_ORDER)
        survey_status = st.selectbox(
            filter_label("Encuesta de hogar vinculada"),
            ["Todos", "Sí", "No"],
            key="filter_household_survey",
            help="Sí indica que el usuario tiene al menos una encuesta residencial vinculada de forma confirmada.",
        )
        filtered = filter_household_survey_status(filtered, survey_status)
        multiselect_filter("Programa", "programa_grupo")
        multiselect_filter("Ejecución registrada · cualquier fecha", "intervencion_grupo")
        with st.expander("Más filtros"):
            multiselect_filter("Registro de gas", "gas")
            for label, col in [("Con consumo ≥100 en algún período", "tiene_consumo_estadistico")]:
                choice = st.selectbox(filter_label(label), ["Todos", "Sí", "No"], key=f"filter_{col}")
                if choice != "Todos":
                    filtered = filtered.loc[filtered[col].eq(choice == "Sí")]
        search = st.text_input(filter_label("Buscar Usua_ID o NIS"), key="filter_search", placeholder="Escribí parte del identificador")
        if search.strip():
            query = search.strip().casefold()
            filtered = filtered.loc[filtered.usuario_id.str.casefold().str.contains(query, regex=False) | filtered.nis.str.casefold().str.contains(query, regex=False)]
        st.caption(f"{fmt(len(filtered))} de {fmt(len(u))} usuarios")

source_controls(options, mode)

if section == "Encuestas hogares":
    render_characterization(dataset.surveys, survey_selected, fetched_at, xlsx_bytes)
    st.stop()

if section == "Ficha hogares":
    render_household_sheet(dataset, survey_selected, fetched_at, xlsx_bytes)
    st.stop()

if section == "Barrios":
    render_neighborhoods(dataset, neighborhoods_selected, xlsx_bytes)
    st.stop()

section_labels = {"General": "General", "Ficha usuarios": "Ficha usuarios", "Comparar grupos": "Comparar grupos", "Intervenciones": "Intervenciones", "Pagos": "Pagos", "Fuente y metodología": "Fuente y metodología"}
st.markdown(f'<div class="section-sticky">{html.escape(section_labels[section])}</div>', unsafe_allow_html=True)
st.markdown('<div class="eyebrow">INFORMACIÓN TERRITORIAL Y CONSUMOS</div>', unsafe_allow_html=True)
st.title({"General": "Una mirada integrada", "Ficha usuarios": "Caracterización por usuario", "Comparar grupos": "Caracterizar y comparar", "Intervenciones": "Intervenciones en territorio", "Pagos": "Pagos y cobranzas", "Fuente y metodología": "Conocer la cobertura"}[section])
intro = "Analizá la evolución bimestral de los pagos y compará barrios, PASE y otros grupos." if section == "Pagos" else "Explorá los usuarios registrados, su contexto barrial y sus consumos. Los filtros de la izquierda se aplican a todas las vistas."
st.markdown(f'<p class="intro">{intro}</p>', unsafe_allow_html=True)
st.markdown(f'<span class="badge">{html.escape(mode)} · {fmt(len(filtered))} usuarios seleccionados</span>', unsafe_allow_html=True)
st.caption("Usuarios EdERSA con al menos un consumo.")

if section not in ("Fuente y metodología", "Intervenciones") and filtered.empty:
    st.info("No hay usuarios con esta combinación. Modificá los filtros o usá ‘Limpiar filtros’.")
    st.stop()

if section == "Pagos":
    render_payments(dataset, filtered, xlsx_bytes)
    st.stop()

periods = all_periods
needs_consumption_statistics = section not in ("Fuente y metodología", "Intervenciones")
if needs_consumption_statistics and all_periods:
    if len(all_periods) > 1:
        start, end = st.select_slider(filter_label("Períodos consumidos"), options=all_periods, value=(all_periods[0], all_periods[-1]), format_func=label_period, key="consumed_period_window")
        periods = [p for p in all_periods if start <= p <= end]
    else:
        st.caption(f"Período disponible: {label_period(all_periods[0])}")

if needs_consumption_statistics:
    selected_c, summary = evolution_statistics(c, filtered, periods)
    raw_selected_c = c.loc[c.usuario_id.isin(filtered.usuario_id) & c.periodo.isin(periods)]
    latest = periods[-1] if periods else None
    latest_c = selected_c.loc[selected_c.periodo.eq(latest)] if latest is not None else selected_c
    latest_raw = raw_selected_c.loc[raw_selected_c.periodo.eq(latest)] if latest is not None else raw_selected_c
    tenure_snapshot = user_tenure_snapshot(filtered, latest) if latest is not None else filtered.copy()
else:
    selected_c = pd.DataFrame(columns=c.columns)
    summary = pd.DataFrame()
    raw_selected_c = pd.DataFrame(columns=c.columns)
    latest = None
    latest_c = selected_c
    latest_raw = raw_selected_c
    tenure_snapshot = filtered.copy()
if needs_consumption_statistics:
    st.caption("Estadísticas: solo consumos ≥100; los menores a 100 se conservan en las fichas. Período consumido = los dos meses anteriores al mes facturado: feb-26 → dic-25 / ene-26. No se imputan faltantes como cero.")


def distribution(df, column, title, key, top=12):
    st.markdown(f"#### {title}")
    table = df.groupby(column, dropna=False).size().rename("Usuarios").reset_index().sort_values("Usuarios", ascending=False)
    if table.empty:
        st.info("Sin datos para esta selección.")
        return
    visible = table.head(top).sort_values("Usuarios")
    fig = px.bar(visible, y=column, x="Usuarios", orientation="h", color_discrete_sequence=COLORS, labels={column: ""}, text="Usuarios")
    fig.update_traces(textposition="outside", texttemplate="%{x:,.0f}", cliponaxis=False)
    chart(fig, key)
    if len(table) > top:
        st.caption(f"Se muestran las {top} categorías con más usuarios de {len(table)}.")


def average_consumption_bands(selected_consumption):
    """Count each user once by mean consumption, using only eligible rows."""
    if selected_consumption.empty:
        return pd.DataFrame(columns=["rango", "usuarios"])
    user_means = selected_consumption.groupby("usuario_id").consumo.mean()
    labels = ["100–399", "400–799", "800–1.199", "1.200–1.599", "1.600–1.999", "2.000 o más"]
    bands = pd.cut(
        user_means,
        bins=[100, 400, 800, 1200, 1600, 2000, float("inf")],
        labels=labels,
        right=False,
    )
    result = bands.value_counts(sort=False).rename_axis("rango").reset_index(name="usuarios")
    result = result.loc[result.usuarios.gt(0)].copy()
    result["rango"] = result.rango.map(str)
    return result.reset_index(drop=True)


if section == "General":
    st.write("")
    a, b, d, e, f = st.columns(5)
    a.metric("Usuarios seleccionados", fmt(len(filtered)))
    b.metric("Barrios vinculados", fmt(filtered.loc[filtered.barrio_vinculado, "renabap"].nunique()))
    d.metric("Usuarios con consumo ≥100", fmt(latest_c.usuario_id.nunique()), help=f"Período consumido: {label_period(latest)}.")
    e.metric("Consumo mediano · último período", fmt(latest_c.consumo.median(), 2), help="Mediana entre usuarios con consumo ≥100; se excluyen faltantes y valores menores a 100.")
    f.metric("Consumo medio · último período", fmt(latest_c.consumo.mean(), 2), help="Media entre usuarios con consumo ≥100; se excluyen faltantes y valores menores a 100.")
    st.caption(f"Período consumido: {label_period(latest)} · Cobertura estadística: {fmt(100 * latest_c.usuario_id.nunique() / len(filtered), 2)}% · Mediciones de consumo menores a 100 excluidas: {fmt(latest_raw.consumo.lt(100).sum())}.")
    st.caption(f"En la selección: {fmt(filtered.intervenciones_registros.gt(0).sum())} usuarios con registros de soluciones vinculados y {fmt(filtered.intervenciones_ejecutadas.gt(0).sum())} con ejecución marcada ‘sí’ en alguna fecha. Sin registro no equivale a ausencia de intervención.")
    st.markdown("#### Evolución del consumo · mediana y media")
    if selected_c.empty:
        st.info("No hay consumos ≥100 para la selección y la ventana elegida.")
    else:
        chart(evolution_chart(summary), "evolution", height=680, top_margin=105, plot_background="#EEF3F8")
        st.caption("Arriba: mediana, media y 50% central del consumo bimestral, en la unidad de la fuente. Abajo: cantidad de usuarios (Usua_ID únicos) con consumo ≥100. Son ejes y magnitudes diferentes.")
        st.caption("❄️ Banda blanca: invierno austral (21 de junio–20 de septiembre). ☀️ Banda amarilla: verano austral (21 de diciembre–20 de marzo). Cada punto corresponde al total de un bimestre completo.")
        st.caption("El cursor informa la variación porcentual de la mediana respecto al período anterior y la cobertura de usuarios. La banda P25–P75 describe dispersión, no un intervalo de confianza.")
        st.caption("La cantidad de usuarios incluidos cambia por período. La evolución no representa necesariamente un grupo fijo de usuarios.")
    evolution_columns = {"periodo":"Período consumido", "mediana":"Consumo · mediana", "promedio":"Consumo · media", "p25":"Consumo · P25", "p75":"Consumo · P75", "total":"Consumo · total de valores ≥100", "usuarios_padron":"Usuarios · padrón seleccionado", "usuarios_observados":"Usuarios · con registro en período", "usuarios":"Usuarios · incluidos (consumo ≥100)", "menores_100":"Usuarios · excluidos por consumo <100", "sin_registro_periodo":"Usuarios · sin registro en período", "cobertura":"Usuarios · cobertura estadística %", "variacion_mediana_pct":"Consumo · variación de mediana %"}
    evolution_export = summary.assign(periodo=summary.periodo.map(label_period))[list(evolution_columns)].rename(columns=evolution_columns)
    st.download_button("Descargar evolución de consumo y usuarios · Excel",xlsx_bytes(evolution_export),"edersa_evolucion_consumo_usuarios.xlsx","application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    st.markdown("#### Usuarios por media de consumo")
    average_bands = average_consumption_bands(selected_c)
    if average_bands.empty:
        st.info("No hay consumos ≥100 para calcular la media por usuario en la ventana seleccionada.")
    else:
        average_pie = px.pie(
            average_bands,
            names="rango",
            values="usuarios",
            color="rango",
            color_discrete_sequence=COLORS,
            category_orders={"rango": average_bands.rango.tolist()},
        )
        average_pie.update_traces(
            textposition="inside",
            textinfo="label+percent",
            hovertemplate="Media de consumo: %{label}<br>Usuarios: %{value:,.0f}<br>Participación: %{percent}<extra></extra>",
            marker=dict(line=dict(color="white", width=2)),
        )
        average_pie.update_layout(showlegend=True)
        chart(average_pie, "average_consumption_bands", height=430, top_margin=35)
        st.caption(f"Cada usuario se cuenta una vez según la media de sus consumos ≥100 dentro de la ventana seleccionada. Base del gráfico: {fmt(average_bands.usuarios.sum())} usuarios. Los consumos menores a 100 no participan del cálculo.")
    left, right = st.columns(2)
    with left:
        distribution(filtered, "localidad", "Distribución por localidad", "locality", 10)
    with right:
        distribution(filtered, "tipo_pase", "Tipo PASE del barrio", "pase_type")
    with st.expander("Ver cifras de la evolución"):
        evolution_display = evolution_export.copy()
        decimal_columns = ["Consumo · mediana", "Consumo · media", "Consumo · P25", "Consumo · P75", "Consumo · total de valores ≥100", "Usuarios · cobertura estadística %", "Consumo · variación de mediana %"]
        integer_columns = ["Usuarios · padrón seleccionado", "Usuarios · con registro en período", "Usuarios · incluidos (consumo ≥100)", "Usuarios · excluidos por consumo <100", "Usuarios · sin registro en período"]
        for column in decimal_columns:
            evolution_display[column] = evolution_display[column].map(lambda value: fmt(value, 2))
        for column in integer_columns:
            evolution_display[column] = evolution_display[column].map(lambda value: fmt(value, 0))
        st.dataframe(evolution_display, hide_index=True, width="stretch")

elif section == "Ficha usuarios":
    view = enrich_user_view(filtered, latest_raw, selected_c, raw_selected_c, tenure_snapshot, interventions)
    st.markdown("### Elegí cómo querés trabajar")
    table_mode = st.segmented_control(
        "Modo de uso de la tabla",
        ["Ver ficha individual", "Seleccionar y descargar"],
        default="Ver ficha individual",
        required=True,
        format_func=lambda mode: "👤  Ficha individual" if mode == "Ver ficha individual" else "☑  Seleccionar y descargar",
        label_visibility="collapsed",
        width="stretch",
        key="user_table_mode",
    )
    mode_is_multiple = table_mode == "Seleccionar y descargar"
    mode_accent = "#B27D00" if mode_is_multiple else "#30598F"
    mode_soft = "#FFF7D6" if mode_is_multiple else "#EEF5FC"
    mode_title = "Selección múltiple de usuarios" if mode_is_multiple else "Ficha individual de usuario"
    mode_description = (
        "Marcá uno, varios o todos los usuarios y descargá únicamente esa selección. La selección se conserva al cambiar filtros."
        if mode_is_multiple
        else "Elegí un usuario de la tabla para abrir su ficha completa, con consumo, deuda e intervenciones."
    )
    st.markdown(
        f'<style>.st-key-user_table_mode button[aria-checked="true"]{{background:{mode_accent}!important;border-color:{mode_accent}!important;color:white!important}}</style>'
        f'<div class="mode-banner" style="--mode-accent:{mode_accent};--mode-soft:{mode_soft}"><h3>{mode_title}</h3><p>{mode_description}</p></div>',
        unsafe_allow_html=True,
    )
    st.markdown("#### Filtros del universo")
    st.caption("Filtrá por la mediana de consumo de cada usuario dentro de la ventana seleccionada. Podés completar uno o ambos límites.")
    median_from_col, median_to_col = st.columns(2)
    median_from = median_from_col.number_input(
        "Mediana de consumo · entre · Desde",
        min_value=0.0,
        value=None,
        step=100.0,
        format="%.0f",
        placeholder="Sin mínimo",
        key="user_median_from",
    )
    median_to = median_to_col.number_input(
        "Mediana de consumo · entre · Hasta",
        min_value=0.0,
        value=None,
        step=100.0,
        format="%.0f",
        placeholder="Sin máximo",
        key="user_median_to",
    )
    invalid_median_range = median_from is not None and median_to is not None and median_from > median_to
    if invalid_median_range:
        st.warning("El valor ‘Desde’ debe ser menor o igual que ‘Hasta’.")
        view = view.iloc[0:0]
    else:
        view = filter_user_median_range(view, median_from, median_to)
    listing = user_listing(view)
    total_user_universe = dataset.users.usuario_id.nunique()
    if view.empty:
        st.markdown(
            f'<div class="universe-counter"><span>Usuarios en la tabla</span><strong>0 sobre {fmt(total_user_universe)} del universo</strong></div>',
            unsafe_allow_html=True,
        )
        st.info("No hay usuarios con una mediana dentro de este rango.")
        st.stop()
    st.caption("Situación de deuda: Al día sin deuda vencida; Recuperable de 1 a 90 días; Moroso de más de 90 a 270; Crónico con más de 270 días y servicio; Difícil recupero con más de 270 días y suministro cortado o suspendido; Sin datos cuando no hay información de deuda. En plan de pago requiere una marca explícita en la fuente.")
    table_options = ["Situación de deuda", "Deuda +60", "Suministro", "Mediana", "Mediciones", "Consumo", "Barrio", "Localidad", "PASE", "Programa", "Soluciones", "Ejecutadas"]
    with st.popover(
        "Columnas visibles",
        icon=":material/view_column:",
        help="ID y NIS permanecen siempre visibles. El resto de las columnas se puede activar o desactivar.",
    ):
        st.caption("Todas están visibles por defecto.")
        visibility_columns = st.columns(2)
        visible_optional_columns = []
        for position, column in enumerate(table_options):
            with visibility_columns[position % 2]:
                if st.checkbox(column, value=True, key=f"user_table_column_{position}"):
                    visible_optional_columns.append(column)

    table_listing = pd.DataFrame({
        "ID": listing["Usua_ID"],
        "NIS": listing["NIS"],
        "Situación de deuda": listing["Situación de deuda"],
        "Deuda +60": listing["Deuda >60 días"].map(debt_in_thousands),
        "Suministro": listing["Estado del suministro"].map(short_supply),
        "Mediana": listing["Mediana"],
        "Mediciones": listing["Mediciones de consumo"],
        "Consumo": listing["Tipo de consumo"].map(short_consumption),
        "Barrio": listing["Barrio"].map(short_barrio),
        "Localidad": listing["Localidad"].replace({UNKNOWN: "Sin info."}),
        "PASE": listing["Tipo PASE"].map(short_pase),
        "Programa": listing["Programa"],
        "Soluciones": listing["Soluciones registradas"].map(short_solutions),
        "Ejecutadas": listing["Intervenciones ejecutadas"].map(lambda value: short_solutions(value, "ejecuciones")),
    })
    visible_columns = ["ID", "NIS", *[column for column in table_options if column in visible_optional_columns]]
    visible_listing = table_listing[visible_columns]
    styled_listing = style_user_table(visible_listing, visible_columns)

    configs = {
        "ID": st.column_config.Column(width=115,pinned=True,help="Identificador del usuario. Permanece visible al desplazarse horizontalmente."),
        "NIS": st.column_config.Column(width=82,pinned=True,help="Número de identificación del suministro. Permanece visible al desplazarse horizontalmente."),
        "Situación de deuda": st.column_config.TextColumn(width=125,help="Clasificación según antigüedad de la deuda, plan de pago y estado del suministro."),
        "Deuda +60": st.column_config.NumberColumn(width=85,help="Importe vencido de más de 60 días expresado en miles. Tocá la celda para ver el valor completo.",format="%.0f mil"),
        "Suministro": st.column_config.TextColumn(width=88),
        "Mediana": st.column_config.NumberColumn(width=70,help="Mediana de consumos ≥100 en la ventana seleccionada.",format="%.0f"),
        "Mediciones": st.column_config.NumberColumn(width=72,help="Cantidad de registros de consumo en la ventana seleccionada.",format="%d"),
        "Consumo": st.column_config.TextColumn(width=78),
        "Barrio": st.column_config.TextColumn(width=112,help="Tocá la celda para ver barrio, localidad e ID RENABAP."),
        "Localidad": st.column_config.TextColumn(width=95),
        "PASE": st.column_config.TextColumn(width=68),
        "Programa": st.column_config.TextColumn(width=72),
        "Soluciones": st.column_config.TextColumn(width=105,help="Las celdas con varias soluciones muestran solo la cantidad. Tocá para ver el detalle."),
        "Ejecutadas": st.column_config.TextColumn(width=105,help="Las celdas con varias ejecuciones muestran solo la cantidad. Tocá para ver el detalle."),
    }
    table_data_hash = str(pd.util.hash_pandas_object(listing[["Usua_ID"]]).sum())
    columns_signature = "-".join(str(table_options.index(column)) for column in visible_optional_columns)
    listing_export = user_export(view, latest)
    st.markdown(
        f'<div class="universe-counter"><span>Usuarios en la tabla</span><strong>{fmt(len(view))} sobre {fmt(total_user_universe)} del universo</strong></div>',
        unsafe_allow_html=True,
    )
    if table_mode == "Seleccionar y descargar":
        visible_ids = view.usuario_id.astype(str).tolist()
        valid_ids = set(dataset.users.usuario_id.astype(str))
        selection_key = "selected_user_ids"
        selected_ids = set(st.session_state.get(selection_key, [])) & valid_ids
        version_key = "selected_user_ids_version"
        action_columns = st.columns([1.35, 1, 1.2, 3])
        action = None
        if action_columns[0].button("Todos visibles", key="select_all_visible_users", width="stretch"):
            action = "all_visible"
        if action_columns[1].button("Ninguno", key="select_no_users", width="stretch"):
            action = "none"
        if action_columns[2].button("Invertir visibles", key="invert_visible_users", width="stretch"):
            action = "invert_visible"
        if action:
            selected_ids = selection_action(selected_ids, visible_ids, action)
            st.session_state[version_key] = st.session_state.get(version_key, 0) + 1
        st.session_state[selection_key] = sorted(selected_ids)
        editable_listing = visible_listing.copy()
        editable_listing.insert(0, "Elegir", [user_id in selected_ids for user_id in visible_ids])
        editable_styled = style_user_table(editable_listing, visible_columns)
        editor = st.data_editor(
            editable_styled,
            hide_index=True,
            width="stretch",
            height=460,
            row_height=26,
            disabled=visible_columns,
            column_config={
                "Elegir": st.column_config.CheckboxColumn(width=72, pinned=True, help="Marcá los usuarios que querés descargar."),
                **configs,
            },
            key=f"user_multi_table_{columns_signature}_{table_data_hash}_{st.session_state.get(version_key, 0)}",
        )
        checked_ids = {visible_ids[position] for position, checked in enumerate(editor["Elegir"].fillna(False)) if checked}
        selected_ids = merge_visible_selection(selected_ids, visible_ids, checked_ids)
        st.session_state[selection_key] = sorted(selected_ids)
        selected_total, selected_visible, selected_hidden = selection_counts(selected_ids, visible_ids)
        hidden_note = f" · {fmt(selected_hidden)} fuera de los filtros actuales" if selected_hidden else ""
        st.caption(f"{fmt(selected_total)} usuarios seleccionados · {fmt(selected_visible)} visibles{hidden_note}.")
        if selected_ids:
            all_statistical_consumption, _ = evolution_statistics(c, u, periods)
            all_raw_consumption = c.loc[c.periodo.isin(periods)]
            all_latest_raw = all_raw_consumption.loc[all_raw_consumption.periodo.eq(latest)] if latest is not None else all_raw_consumption
            all_tenure = user_tenure_snapshot(u, latest) if latest is not None else u.copy()
            all_user_view = enrich_user_view(u, all_latest_raw, all_statistical_consumption, all_raw_consumption, all_tenure, interventions)
            all_user_view = all_user_view.loc[all_user_view.usuario_id.astype(str).isin(selected_ids)].copy()
            selected_export = user_export(all_user_view, latest)
        else:
            selected_export = listing_export.iloc[0:0].copy()
        st.download_button(
            "Descargar usuarios seleccionados · Excel",
            xlsx_bytes(selected_export),
            "edersa_usuarios_seleccionados.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            disabled=selected_export.empty,
            key="download_selected_users",
        )
        st.stop()

    st.caption("Tocá una celda para ver el dato completo y abrir la ficha de ese usuario.")
    event = st.dataframe(
        styled_listing,
        hide_index=True,
        width="stretch",
        height=460,
        row_height=26,
        on_select="rerun",
        selection_mode=["single-row", "single-cell"],
        column_config=configs,
        key=f"user_table_{columns_signature}_{table_data_hash}",
    )

    selected_cells = event.selection.cells
    if selected_cells:
        selected_cell_row, selected_cell_column = selected_cells[0]
        detail_row = listing.iloc[selected_cell_row]
        detail_source = {
            "ID": "Usua_ID", "NIS": "NIS", "Situación de deuda": "Situación de deuda", "Deuda +60": "Deuda >60 días", "Suministro": "Estado del suministro",
            "Mediana": "Mediana", "Mediciones": "Mediciones de consumo", "Consumo": "Tipo de consumo",
            "Barrio": "Barrio", "Localidad": "Localidad", "PASE": "Tipo PASE", "Programa": "Programa",
            "Soluciones": "Soluciones registradas", "Ejecutadas": "Intervenciones ejecutadas",
        }
        detail_value = detail_row[detail_source[selected_cell_column]]
        if selected_cell_column == "Deuda +60":
            detail_value = fmt(detail_value, 2)
        elif selected_cell_column == "Mediana":
            detail_value = fmt(detail_value, 2)
        elif selected_cell_column == "Mediciones":
            detail_value = fmt(detail_value, 0)
        elif selected_cell_column == "Barrio":
            selected_view_row = view.iloc[selected_cell_row]
            detail_value = "Sin barrio vinculado" if not selected_view_row.barrio_vinculado else f"{selected_view_row.barrio} · {selected_view_row.localidad} · RENABAP {selected_view_row.renabap}"
        detail_token = f"{table_data_hash}:{selected_cell_row}:{selected_cell_column}"
        if st.session_state.get("last_user_table_cell") != detail_token:
            st.toast(f"{selected_cell_column}: {detail_value}", icon="ℹ️")
            st.session_state["last_user_table_cell"] = detail_token
    else:
        st.session_state["last_user_table_cell"] = None
    st.download_button("Descargar resultados filtrados · Excel", xlsx_bytes(listing_export), "edersa_usuarios.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key="download_users")
    selected_rows = event.selection.rows
    selected_index = selected_rows[0] if selected_rows else selected_cells[0][0] if selected_cells else 0
    default_index = selected_index if selected_index < len(view) else 0
    options_ids = view.usuario_id.tolist()
    selected_id = st.selectbox("Ficha de usuario", options_ids, index=default_index, key="selected_user_" + str(default_index), help="La ficha muestra las mediciones de consumo dentro de la ventana seleccionada.")
    row = view.loc[view.usuario_id.eq(selected_id)].iloc[0]
    st.divider()
    user_title_with_copy(selected_id)
    st.markdown("#### Ubicación y suministro")
    barrio_col, locality_col, supply_col = st.columns(3)
    barrio_col.metric("Barrio", row.barrio)
    locality_col.metric("Localidad", row.localidad)
    with supply_col:
        signal_card("Estado del suministro", row.estado_suministro)

    st.markdown("#### Consumo")
    full_history = c.loc[c.usuario_id.eq(selected_id)].sort_values("periodo")
    trend_values = general_consumption_trend(full_history, full_history.periodo).dropna().tolist()
    median_col, type_col, measurements_col = st.columns(3)
    with median_col:
        sparkline = trend_sparkline_svg(trend_values)
        st.markdown(
            '<div style="background:white;border:1px solid #E1E8EF;padding:18px;border-radius:12px;min-height:108px;box-sizing:border-box" '
            'title="Mediana de consumos ≥100 en la ventana seleccionada. La línea muestra la tendencia general de todo el historial.">'
            '<div style="color:#5B6E80;font-size:.82rem;margin-bottom:4px">Consumo mediano</div>'
            '<div style="display:flex;align-items:center;justify-content:space-between;gap:10px">'
            '<span style="font-size:1.9rem;font-weight:600;white-space:nowrap">' + fmt(row.mediana_usuario, 2) + '</span>'
            '<div style="flex:0 0 38%;max-width:110px;height:44px">' + sparkline + '</div></div></div>',
            unsafe_allow_html=True,
        )
    with type_col:
        signal_card("Tipo de consumo", row.tipo_consumo)
    measurements_col.metric("Mediciones de consumo", fmt(raw_selected_c.usuario_id.eq(selected_id).sum()))

    st.markdown("#### Deuda")
    debt_state_col, debt_col, aging_col, receipts_col = st.columns(4)
    with debt_state_col:
        signal_card("Situación de deuda", row.estado_deuda)
    debt_col.metric("Deuda vencida · >60 días", f"$ {fmt(row.deuda_60_mas, 2)}", help="Suma neta de los tramos vencidos desde 60 días. No incluye deuda reciente ni Subtotal I.")
    aging_value = f"{fmt(row.deuda_90_mas_pct, 2)}%" if row.tiene_deuda and pd.notna(row.deuda_90_mas_pct) else "No aplica"
    aging_col.metric("Deuda con 90 días o más", aging_value, help="Porcentaje del saldo positivo vencido que está en los tramos de 90 días o más. Los créditos o ajustes negativos no reducen esta proporción.")
    receipts_col.metric("Comprobantes adeudados", fmt(row.comp_deuda) if pd.notna(row.comp_deuda) else "Sin información", help="Cantidad informada en la columna Comp deuda. No se estima a partir de los tramos de antigüedad.")
    if row.deuda_fuente_disponible:
        debt_detail = pd.DataFrame([
            ("Vencido 30 días",row.deuda_30),
            ("Vencido 30–60 días",row.deuda_30_60),
            ("Vencido 60–90 días",row.deuda_60_90),
            ("Vencido 90–120 días",row.deuda_90_120),
            ("Vencido 120–270 días",row.deuda_120_270),
            ("Vencido más de 270 días",row.deuda_270_mas),
        ],columns=["Antigüedad","Importe"])
        debt_detail["Proporción del saldo positivo"] = debt_detail.Importe.clip(lower=0).div(row.deuda_positiva_bruta if row.deuda_positiva_bruta > 0 else float("nan")).mul(100)
        debt_detail["Importe"] = debt_detail.Importe.map(lambda value: f"$ {fmt(value,2)}")
        debt_detail["Proporción del saldo positivo"] = debt_detail["Proporción del saldo positivo"].map(lambda value: f"{fmt(value, 2)}%" if pd.notna(value) else "No aplica")
        with st.expander("Ver composición por antigüedad"):
            st.dataframe(debt_detail,hide_index=True,width="stretch")
            st.caption("La proporción se calcula sobre saldos positivos para que los créditos o ajustes negativos no oculten deuda antigua. Subtotal II se usa para validar la suma, pero no se agrega nuevamente. Los importes anteriores a 30 días y Subtotal I se excluyen.")

    left, right = st.columns([1, 1.5])
    with left:
        st.markdown("#### Caracterización disponible")
        attrs = {"NIS": row.nis, "Fecha de alta": row.fecha_alta.strftime("%d/%m/%Y") if pd.notna(row.fecha_alta) else UNKNOWN, f"Antigüedad al cierre · {label_period(latest)}": format_tenure(row.antiguedad_meses), "Gas":row.gas, "Localidad": row.localidad, "Departamento": row.departamento, "RENABAP": row.renabap or UNKNOWN, "Uso": row.uso, "Categoría · código": row.categoria, "Programa": row.programa_grupo, "Tipo PASE": row.tipo_pase}
        st.dataframe(pd.DataFrame(attrs.items(), columns=["Variable", "Valor"]), hide_index=True, width="stretch")
        if row.nis_repetido:
            st.warning("Este NIS aparece en más de un usuario. No se asume que representan hogares distintos.")
    with right:
        st.markdown("#### Historial de consumo")
        history = raw_selected_c.loc[raw_selected_c.usuario_id.eq(selected_id)].sort_values("periodo")
        if history.empty:
            st.info("Sin consumo disponible en esta ventana.")
        else:
            # Reindexar para que un período sin medición de consumo se vea como un hueco.
            complete = history.set_index("periodo")["consumo"].reindex(periods).rename_axis("periodo").reset_index()
            fig = individual_history_chart(complete,full_history)
            chart(fig, "individual_history",height=420,top_margin=75,plot_background="#EEF3F8")
            st.caption("La línea punteada muestra la tendencia lineal general, calculada con todo el historial del usuario y consumos ≥100. Se dibuja solo entre registros válidos, sin proyectar a futuro. No es un ajuste por estacionalidad. Con menos de dos registros aptos no se calcula.")
            st.caption("❄️ Banda blanca: invierno austral (21 de junio–20 de septiembre). ☀️ Banda amarilla: verano austral (21 de diciembre–20 de marzo). Cada punto corresponde al total de un bimestre completo.")
            complete["criterio"] = complete.consumo.map(lambda v: "Sin dato" if pd.isna(v) else "Excluido de estadísticas (<100)" if v < 100 else "Incluido en estadísticas")
            history_display = complete.assign(periodo=complete.periodo.map(label_period)).rename(columns={"periodo": "Período consumido", "consumo": "Consumo", "criterio": "Uso estadístico"})
            history_display["Consumo"] = history_display["Consumo"].map(lambda value: fmt(value, 2))
            st.dataframe(history_display, hide_index=True, width="stretch")
    st.markdown("#### Soluciones e intervenciones vinculadas")
    user_events = interventions.loc[interventions.usuario_id.eq(selected_id)].copy()
    if user_events.empty:
        st.info("No hay soluciones con vínculo confirmado para este usuario. Esto no acredita que no haya recibido intervenciones; los cruces pendientes se muestran en Intervenciones.")
    else:
        history_columns = {"fila_fuente": "Fila fuente", "solucion": "Solución / propuesta", "estado": "Estado", "fecha": "Fecha", "fecha_fuente": "Fecha o nota original", "barrio_fuente": "Barrio informado", "criterio": "Criterio del vínculo", "duplicado_exacto": "Duplicado exacto"}
        st.dataframe(user_events.sort_values("fecha", ascending=False, na_position="last")[list(history_columns)].rename(columns=history_columns), hide_index=True, width="stretch")
        st.caption("‘Ejecutada’ requiere ‘sí’ explícito en la fuente. Las propuestas no se cuentan como obras realizadas. Una fila puede describir más de una solución; el contador es de registros.")
    st.markdown("#### Encuesta residencial vinculada")
    household_surveys = dataset.surveys.records.loc[dataset.surveys.records.residencial & dataset.surveys.records.usuario_id.eq(selected_id)].sort_values("fecha_encuesta", ascending=False)
    if household_surveys.empty:
        st.caption("Sin encuesta residencial con NIS o DNI confirmado para este usuario. La información territorial completa está disponible en Encuestas hogares.")
    else:
        survey_row = household_surveys.iloc[0]
        render_linked_household(survey_row)
        st.caption(f"{len(household_surveys)} encuestas asociadas por NIS o DNI. Se muestra la más reciente; el suministro puede corresponder a más de una vivienda.")

elif section == "Comparar grupos":
    comparison_users = filtered.copy()
    comparison_users["encuesta_vinculada_grupo"] = comparison_users.encuestas_vinculadas.fillna(0).gt(0).map({True: "Sí", False: "No"})
    comparison_users["consumo_estadistico_grupo"] = comparison_users.tiene_consumo_estadistico.fillna(False).map({True: "Sí", False: "No"})
    group_options = {
        "Departamento": "departamento",
        "Localidad": "localidad",
        "Barrio RENABAP": "barrio_etiqueta",
        "Tipo PASE del barrio": "tipo_pase",
        "PASE del barrio": "pase_barrio",
        "Estado del suministro": "estado_suministro",
        "Situación de deuda": "estado_deuda",
        "Encuesta de hogar vinculada": "encuesta_vinculada_grupo",
        "Programa · 300 / No 300": "programa_grupo",
        "Ejecución de intervenciones · cualquier fecha": "intervencion_grupo",
        "Registro de gas": "gas",
        "Con consumo ≥100 en algún período": "consumo_estadistico_grupo",
        "Categoría · código": "categoria",
    }
    chosen = st.selectbox("Comparar por", list(group_options), key="compare_groupby")
    group = group_options[chosen]
    available_groups = comparison_users.groupby(group).size().sort_values(ascending=False).index.tolist()
    available_groups = sorted(available_groups, key=lambda name: name == UNKNOWN)
    selection_key = f"compare_selection_{group}"
    if selection_key in st.session_state:
        st.session_state[selection_key] = [v for v in st.session_state[selection_key] if v in available_groups]
    selected_groups = st.multiselect("Grupos a contrastar", available_groups, default=available_groups[:12], max_selections=12, key=selection_key)
    st.caption("Podés contrastar hasta 12 grupos. Si hay muchos, se proponen inicialmente los doce con más usuarios.")
    compare_users = comparison_users.loc[comparison_users[group].isin(selected_groups)]
    if not selected_groups or not periods:
        st.info("Seleccioná al menos un grupo y un período para comparar sus consumos.")
    else:
        observations, stats = group_statistics(c, compare_users, group, periods)
        color_map = {name: COLORS[i] for i, name in enumerate(selected_groups)}
        debt_stats = group_debt_statistics(compare_users, group).set_index("grupo").reindex(selected_groups).reset_index()
        st.markdown("#### Nivel de deuda media por grupo")
        fig = px.bar(debt_stats, x="deuda_media_60_mas", y="grupo", orientation="h", color="grupo",
                     color_discrete_map=color_map, text="deuda_media_60_mas",
                     custom_data=["usuarios_deuda_60_mas", "usuarios_con_deuda", "usuarios", "incidencia_deuda_pct"],
                     labels={"grupo": chosen, "deuda_media_60_mas": "Media de importe vencido +60"})
        fig.update_traces(texttemplate="%{text:,.0f}", textposition="inside", insidetextanchor="end", textfont_color="white",
                          hovertemplate="Media +60: %{x:,.2f}<br>Usuarios con saldo +60: %{customdata[0]:,.0f}<br>Usuarios con deuda: %{customdata[1]:,.0f}<br>Usuarios del grupo: %{customdata[2]:,.0f}<br>Incidencia de deuda: %{customdata[3]:,.2f}%<extra>%{fullData.name}</extra>")
        fig.update_layout(showlegend=False, yaxis={"categoryorder":"array", "categoryarray":selected_groups[::-1]})
        chart(fig, "group_debt_average", height=max(300, len(selected_groups)*42+90), top_margin=20)
        st.caption("Media calculada solo entre usuarios con saldo positivo de 60 días o más. Incluye los tramos 60-90, 90-120, 120-270 y +270; no incluye deuda reciente ni Subtotal I. El cursor muestra los denominadores de cada grupo.")

        st.markdown("#### Pagos por grupo")
        payment_source = dataset.payments.loc[dataset.payments.usuario_id.isin(compare_users.usuario_id)]
        if payment_source.empty:
            st.info("No hay información de pagos para los grupos seleccionados.")
        else:
            payment_source = with_bimonths(payment_source)
            payment_periods = sorted(pd.Timestamp(value) for value in payment_source.bimestre.unique())
            payment_period = st.selectbox("Bimestre de pagos", payment_periods, index=len(payment_periods)-1, format_func=bimonth_label, key=f"compare_payment_period_{group}")
            payment_stats = payment_group_table(compare_users, dataset.payments, group, payment_period)
            payment_stats = payment_stats.loc[payment_stats[group].isin(selected_groups)].copy()
            if payment_stats.empty:
                st.info("No hay usuarios con facturación positiva en ese bimestre para los grupos elegidos.")
            else:
                payment_stats["orden"] = pd.Categorical(payment_stats[group], categories=selected_groups, ordered=True)
                payment_stats = payment_stats.sort_values("orden").drop(columns="orden")
                for source_column, target_column in (
                    ("usuarios_pago_total", "% Pago total"),
                    ("usuarios_pago_parcial", "% Pago parcial"),
                    ("usuarios_sin_pago", "% Sin pago"),
                ):
                    payment_stats[target_column] = payment_stats[source_column].div(payment_stats.usuarios_facturados.where(payment_stats.usuarios_facturados.gt(0))).mul(100)
                payment_long = payment_stats.melt(
                    id_vars=[group, "usuarios_facturados"],
                    value_vars=["% Pago total", "% Pago parcial", "% Sin pago"],
                    var_name="Situación de pago",
                    value_name="Porcentaje",
                )
                payment_long["Situación de pago"] = payment_long["Situación de pago"].str.removeprefix("% ")
                fig = px.bar(
                    payment_long,
                    y=group,
                    x="Porcentaje",
                    color="Situación de pago",
                    orientation="h",
                    barmode="stack",
                    color_discrete_map={"Pago total":"#2E7D32", "Pago parcial":"#EBAE00", "Sin pago":"#D13C42"},
                    category_orders={group:selected_groups[::-1]},
                    labels={group:chosen, "Porcentaje":"% de usuarios"},
                )
                fig.update_xaxes(range=[0,118], ticksuffix="%")
                fig.update_traces(hovertemplate="%{y}<br>%{fullData.name}: %{x:.1f}%<extra></extra>")
                fig.add_scatter(x=[102]*len(payment_stats), y=payment_stats[group], mode="text", text=payment_stats.usuarios_facturados.map(lambda value:f"{fmt(value)} casos"), textposition="middle right", textfont=dict(color="#36506B",size=12), hoverinfo="skip", showlegend=False, cliponaxis=False)
                chart(fig, "compare_group_payment_status", height=max(320,len(payment_stats)*42+100), top_margin=55)

                coverage = payment_stats[[group,"porcentaje_con_pago","porcentaje_facturacion_pagada"]].rename(columns={"porcentaje_con_pago":"Usuarios que pagan","porcentaje_facturacion_pagada":"Facturación pagada"})
                coverage_long = coverage.melt(id_vars=group,var_name="Indicador",value_name="Porcentaje")
                fig = px.bar(coverage_long,y=group,x="Porcentaje",color="Indicador",orientation="h",barmode="group",color_discrete_map={"Usuarios que pagan":"#008DB8","Facturación pagada":"#6E86AF"},category_orders={group:selected_groups[::-1]},labels={group:chosen,"Porcentaje":"Porcentaje"},text="Porcentaje")
                fig.update_xaxes(ticksuffix="%")
                fig.update_traces(texttemplate="%{text:.1f}%",textposition="outside",cliponaxis=False,hovertemplate="%{y}<br>%{fullData.name}: %{x:.1f}%<extra></extra>")
                chart(fig,"compare_group_payment_coverage",height=max(320,len(payment_stats)*52+100),top_margin=55)

                payment_display = payment_stats.rename(columns={group:chosen,"usuarios_facturados":"Usuarios facturados","usuarios_pago_total":"Pago total","usuarios_pago_parcial":"Pago parcial","usuarios_sin_pago":"Sin pago","porcentaje_con_pago":"% usuarios que pagan","facturacion":"Facturación","facturacion_pagada":"Facturación pagada · $","porcentaje_facturacion_pagada":"% facturación pagada","importe_neto":"Importe neto","recibos":"Recibos"})
                payment_display = payment_display[[chosen,"Usuarios facturados","Pago total","Pago parcial","Sin pago","% usuarios que pagan","Facturación","Facturación pagada · $","% facturación pagada","Importe neto","Recibos"]]
                for column in ("Facturación","Facturación pagada · $","Importe neto"):
                    payment_display[column] = payment_display[column].map(lambda value:f"$ {fmt(value,0)}")
                for column in ("% usuarios que pagan","% facturación pagada"):
                    payment_display[column] = payment_display[column].map(lambda value:f"{fmt(value,1)}%")
                with st.expander("Ver tabla comparativa de pagos"):
                    st.dataframe(payment_display,hide_index=True,width="stretch")
                st.caption("Base: usuarios con facturación positiva en el bimestre. Pago total cubre 100% o más; pago parcial cubre más de 0% y menos de 100%; sin pago no registra importe aplicado.")

        st.markdown("#### Evolución del consumo de cada grupo")
        metric = st.radio("Estadístico de la evolución", ["Mediana", "Media"], horizontal=True, key="compare_metric")
        metric_col = "mediana" if metric == "Mediana" else "media"
        fig = px.line(stats, x="periodo", y=metric_col, color="grupo", markers=True, color_discrete_map=color_map, custom_data=["con_dato", "cobertura"], labels={"periodo": "Período consumido", metric_col: f"Consumo · {metric.lower()}", "grupo": chosen})
        fig.update_traces(connectgaps=False, hovertemplate="%{y:,.2f}<br>Usuarios ≥100: %{customdata[0]:,.0f}<br>Cobertura: %{customdata[1]:,.2f}%<extra>%{fullData.name}</extra>")
        ticks = periods[::max(1, (len(periods) + 5) // 6)]
        fig.update_xaxes(tickvals=ticks, ticktext=[label_period(p) for p in ticks], tickangle=-35)
        fig.update_layout(legend=dict(orientation="h", y=1.12, x=0))
        chart(fig, "group_evolution", height=440)
        st.caption("Cada línea representa un grupo. Los huecos indican ausencia de consumos ≥100; la composición observada puede cambiar entre períodos.")
        chosen_period = st.selectbox("Período consumido para comparar distribuciones", periods, index=len(periods)-1, format_func=label_period, key="compare_distribution_period")
        distribution_data = observations.loc[observations.periodo.eq(chosen_period)]
        st.markdown("#### Cómo se distribuyen los consumos dentro de cada grupo")
        if distribution_data.empty:
            st.info("Sin consumos ≥100 en este período para los grupos elegidos.")
        else:
            fig = px.box(distribution_data, x="grupo", y="consumo", color="grupo", color_discrete_map=color_map, points=False, labels={"grupo": chosen, "consumo": "Consumo registrado"})
            current_stats = stats.loc[stats.periodo.eq(chosen_period)]
            upper_fence = (current_stats.p75 + 1.5 * (current_stats.p75 - current_stats.p25)).max()
            if pd.notna(upper_fence):
                fig.update_yaxes(range=[0, upper_fence * 1.08])
            fig.update_layout(showlegend=False)
            chart(fig, "group_distribution", height=390)
            st.caption("La línea central es la mediana; la caja abarca P25–P75. Los bigotes alcanzan el último dato dentro de 1,5 veces el rango intercuartílico. El eje se ajusta a ese rango; los extremos no se dibujan individualmente, pero sí participan de las estadísticas.")
        reference_options = sorted(selected_groups, key=lambda name: name == UNKNOWN)
        reference = st.selectbox("Grupo de referencia para medir diferencias", reference_options, key=f"compare_reference_{group}")
        ref = stats.loc[stats.grupo.eq(reference), ["periodo", "mediana"]].rename(columns={"mediana": "mediana_referencia"})
        stats = stats.merge(ref, on="periodo", how="left", validate="many_to_one")
        stats["diferencia"] = stats.mediana - stats.mediana_referencia
        stats["diferencia_pct"] = stats.diferencia / stats.mediana_referencia * 100
        st.caption(f"Diferencias de mediana respecto a «{reference}», dentro de cada período. Positivo = mayor consumo que la referencia; negativo = menor.")
        renames = {"grupo": chosen, "periodo": "Período consumido", "usuarios": "Usuarios del grupo", "con_dato": "Usuarios ≥100", "mediana": "Mediana", "media": "Media", "p25": "P25", "p75": "P75", "desvio": "Desvío estándar", "cobertura": "Cobertura %", "diferencia": "Diferencia de mediana", "diferencia_pct": "Diferencia %", "mediana_referencia": "Mediana de referencia"}
        shown = stats.assign(periodo=stats.periodo.map(label_period)).rename(columns=renames)
        st.markdown(f"#### Diferencias entre grupos · {label_period(chosen_period)}")
        numeric_columns = ["Mediana", "Media", "P25", "P75", "Desvío estándar", "Cobertura %", "Diferencia de mediana", "Diferencia %", "Mediana de referencia"]
        shown_display = shown.copy()
        for column in numeric_columns:
            shown_display[column] = shown_display[column].map(lambda value: fmt(value, 2))
        for column in ["Usuarios del grupo", "Usuarios ≥100"]:
            shown_display[column] = shown_display[column].map(lambda value: fmt(value, 0))
        st.dataframe(shown_display.loc[stats.periodo.eq(chosen_period)], hide_index=True, width="stretch")
        with st.expander("Ver comparación en todos los períodos"):
            st.dataframe(shown_display, hide_index=True, width="stretch")
        st.download_button("Descargar comparación por grupo y período · Excel", xlsx_bytes(shown), "edersa_comparacion.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    st.info("Comparación descriptiva. El grupo de intervenciones indica ejecución registrada en cualquier fecha, no necesariamente anterior al período consumido. No estima efecto causal; sin ejecución registrada no significa ausencia confirmada de intervención.")

elif section == "Intervenciones":
    unique_interventions = interventions.loc[~interventions.duplicado_exacto].copy()
    confirmed_all = unique_interventions.loc[unique_interventions.vinculo.eq("Confirmado")].copy()
    pending = unique_interventions.loc[~unique_interventions.vinculo.eq("Confirmado")].copy()
    confirmed = confirmed_all.loc[confirmed_all.usuario_id.isin(filtered.usuario_id)].copy()
    incomplete_columns = [column for column in dataset.intervention_incomplete.columns if column not in ("fila_fuente", "registro_id")]
    incomplete_unique = dataset.intervention_incomplete.drop_duplicates(subset=incomplete_columns)
    a, b, c, d, e = st.columns(5)
    a.metric("Intervenciones", fmt(len(unique_interventions)), help="Registros únicos de toda la fuente que tienen una solución o propuesta informada. Es la suma de vinculadas y sin vinculación.")
    b.metric("Vinculadas", fmt(len(confirmed_all)), help="Intervenciones únicas asociadas de forma confirmada a un usuario del padrón. No significa que estén ejecutadas.")
    c.metric("Sin vinculación", fmt(len(pending)), help="Intervenciones únicas que no pudieron asociarse de forma confirmada a un usuario. Incluye conflictos, casos probables y registros sin coincidencia o identificadores.")
    d.metric("Ejecutadas", fmt(confirmed_all.estado.eq("Ejecutada").sum()), help="Intervenciones únicas, vinculadas a un usuario y marcadas explícitamente como ejecutadas en la fuente.")
    e.metric("Sin solución", fmt(len(incomplete_unique)), help="Filas únicas de la fuente que no informan una solución o propuesta. Se conservan para revisión y no forman parte del total de intervenciones.")
    st.caption(f"Los KPI corresponden a toda la fuente y excluyen duplicados exactos. Con los filtros actuales quedan {fmt(len(confirmed))} intervenciones vinculadas, correspondientes a {fmt(confirmed.usuario_id.nunique())} usuarios.")

    st.markdown("#### Intervenciones vinculadas de los usuarios filtrados")
    st.caption("Esta parte responde siempre a los filtros de usuarios de la barra lateral.")
    filter_a, filter_b = st.columns(2)
    with filter_a:
        chosen_type = st.multiselect("Solución / propuesta", sorted(confirmed.solucion.unique()), key="intervention_type")
    with filter_b:
        chosen_state = st.multiselect("Estado de la solución", sorted(confirmed.estado.unique()), key="intervention_state")
    explored = confirmed.copy()
    if chosen_type:
        explored = explored.loc[explored.solucion.isin(chosen_type)]
    if chosen_state:
        explored = explored.loc[explored.estado.isin(chosen_state)]

    explored_executed = int(explored.estado.eq("Ejecutada").sum())
    execution_rate = explored_executed / len(explored) * 100 if len(explored) else 0
    dated_count = int(explored.fecha.notna().sum())
    dated_rate = dated_count / len(explored) * 100 if len(explored) else 0
    x1, x2, x3, x4 = st.columns(4)
    x1.metric("Registros seleccionados", fmt(len(explored)), help="Intervenciones vinculadas que permanecen después de aplicar el universo y los filtros de esta sección.")
    x2.metric("Usuarios alcanzados", fmt(explored.usuario_id.nunique()), help="Usuarios distintos con al menos una intervención dentro de la selección dinámica.")
    x3.metric("Ejecución", f"{fmt(explored_executed)} · {fmt(execution_rate, 1)}%", help="Cantidad y proporción de registros seleccionados marcados explícitamente como ejecutados.")
    x4.metric("Con fecha válida", f"{fmt(dated_count)} · {fmt(dated_rate, 1)}%", help="Cantidad y proporción de registros cuya fecha puede interpretarse para construir la evolución temporal.")

    if explored.empty:
        st.info("No hay intervenciones vinculadas con esta combinación de filtros.")
    else:
        state_counts = explored.groupby("estado", as_index=False).size().rename(columns={"estado": "Estado", "size": "Registros"})
        state_counts["Porcentaje"] = state_counts.Registros / state_counts.Registros.sum() * 100
        state_counts["Etiqueta"] = state_counts.apply(lambda row: f"{fmt(row.Registros)} · {fmt(row.Porcentaje, 1)}%", axis=1)
        state_counts = state_counts.sort_values("Registros")
        solution_counts = explored.groupby("solucion", as_index=False).size().rename(columns={"solucion": "Solución", "size": "Registros"}).sort_values("Registros")
        solution_counts["Etiqueta"] = solution_counts.Registros.map(fmt)
        chart_a, chart_b = st.columns(2)
        with chart_a:
            st.markdown("##### Estado de las intervenciones")
            fig = px.bar(state_counts, x="Registros", y="Estado", orientation="h", text="Etiqueta", color="Estado", color_discrete_sequence=COLORS)
            fig.update_traces(textposition="outside", cliponaxis=False)
            fig.update_layout(showlegend=False)
            chart(fig, "intervention_states", height=max(300, 45 * len(state_counts) + 110), top_margin=10)
        with chart_b:
            st.markdown("##### Soluciones registradas")
            fig = px.bar(solution_counts, x="Registros", y="Solución", orientation="h", text="Etiqueta", color_discrete_sequence=["#30598F"])
            fig.update_traces(textposition="outside", cliponaxis=False)
            chart(fig, "intervention_solutions", height=max(300, 45 * len(solution_counts) + 110), top_margin=10)
        timeline = explored.loc[explored.fecha.notna()].copy()
        if not timeline.empty:
            timeline["Mes"] = timeline.fecha.dt.to_period("M").astype(str)
            timeline = timeline.groupby(["Mes", "estado"], as_index=False).size().rename(columns={"estado": "Estado", "size": "Registros"})
            st.markdown("##### Evolución mensual de los registros con fecha")
            fig = px.bar(timeline, x="Mes", y="Registros", color="Estado", barmode="stack", color_discrete_sequence=COLORS, text_auto=True)
            chart(fig, "intervention_timeline", height=350, top_margin=35)
            st.caption("La fecha corresponde al campo informado en la fuente. Los registros sin una fecha interpretable permanecen en los KPI y tablas, pero no aparecen en esta evolución.")

    linked_tab, pending_tab = st.tabs(["Detalle vinculado", "Vínculos a revisar"])
    with linked_tab:
        st.caption("La tabla responde a los filtros laterales y a los filtros de solución y estado. Solo incluye vínculos confirmados y cuenta una vez los duplicados exactos.")
        labels = {"fila_fuente": "Fila fuente", "usuario_id": "Usua_ID", "solucion": "Solución / propuesta", "estado": "Estado", "fecha": "Fecha", "fecha_fuente": "Fecha o nota original", "barrio_fuente": "Barrio informado", "criterio": "Criterio del vínculo"}
        shown_events = explored.sort_values("fecha", ascending=False, na_position="last")[list(labels)].rename(columns=labels)
        st.dataframe(shown_events, hide_index=True, width="stretch")
        st.download_button("Descargar intervenciones vinculadas · Excel", xlsx_bytes(shown_events), "edersa_intervenciones.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    with pending_tab:
        st.caption("Universo completo de soluciones pendientes de vincular. Estos registros no se asignan a los hogares ni entran en el filtro de ejecución. El barrio por sí solo no identifica a un usuario.")
        pending_status = st.multiselect("Situación del vínculo", sorted(pending.vinculo.unique()), key="intervention_pending_status")
        if pending_status:
            pending = pending.loc[pending.vinculo.isin(pending_status)]
        pending_counts = pending.groupby("vinculo", as_index=False).size().rename(columns={"vinculo": "Situación", "size": "Registros"}).sort_values("Registros")
        if not pending_counts.empty:
            pending_counts["Etiqueta"] = pending_counts.Registros.map(fmt)
            fig = px.bar(pending_counts, x="Registros", y="Situación", orientation="h", text="Etiqueta", color="Situación", color_discrete_sequence=COLORS)
            fig.update_traces(textposition="outside", cliponaxis=False)
            fig.update_layout(showlegend=False)
            chart(fig, "intervention_pending", height=max(280, 45 * len(pending_counts) + 100), top_margin=10)
        review_labels = {"fila_fuente": "Fila fuente", "solucion": "Solución / propuesta", "estado": "Estado", "barrio_fuente": "Barrio informado", "nis_fuente": "NIS informado", "persona": "Persona", "cuenta": "Cuenta", "sum_fuente": "Persona-Cuenta en sum", "vinculo": "Situación", "criterio": "Motivo", "candidatos": "Usuarios candidatos"}
        shown_pending = pending[list(review_labels)].rename(columns=review_labels)
        st.dataframe(shown_pending, hide_index=True, width="stretch")
        st.download_button("Descargar vínculos a revisar · Excel", xlsx_bytes(shown_pending), "edersa_intervenciones_revisar.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    st.caption("NIS exacto tiene prioridad; se contrastan también Persona/Cuenta, el campo sum y el barrio. Los conflictos de identificadores quedan sin asignar. Las fechas no interpretables se conservan como nota original.")

else:
    st.markdown("#### Fuentes conectadas")
    st.caption("Los controles de esta sección corresponden al universo completo, independientemente de los filtros laterales.")
    source_table = pd.DataFrame([{"Fuente": s["title"], "Pestaña": s["worksheet"], "Filas": dataset.raw_counts[key], "Archivo": None if s.get("private") else f"https://docs.google.com/spreadsheets/d/{s['id']}/edit"} for key, s in SOURCES.items()])
    st.dataframe(source_table, hide_index=True, width="stretch", column_config={"Archivo": st.column_config.LinkColumn("Abrir fuente", display_text="Abrir archivo")})
    st.markdown("#### Controles de vinculación y cobertura")
    st.dataframe(dataset.quality, hide_index=True, width="stretch")
    for title, issue in dataset.issues.items():
        if not issue.empty:
            with st.expander(f"{title} · {fmt(len(issue))} registros"):
                st.dataframe(issue, hide_index=True, width="stretch", height=280)
    st.markdown("#### Criterios de lectura")
    st.markdown("""
    - **Universo:** Usuarios general; una fila por Usua_ID. GPS no agrega nuevos usuarios.
    - **Vínculos:** Usua_ID une usuarios, GPS y consumos; RENABAP une usuarios y barrios. No se cruza por nombres.
    - **Períodos consumidos:** se toman los dos meses anteriores al mes facturado. feb-26 corresponde a dic-25 / ene-26. Se conserva el rótulo original en la base.
    - **Gas:** vacío significa sin información, no confirma acceso a gas.
    - **Programa:** se agrupa en 300 / No 300; un valor faltante permanece como sin información. Categoría conserva su código original.
    - **PASE:** clasificación del barrio; no prueba una intervención en cada suministro.
    - **Cobertura:** cada período informa cuántos usuarios tienen una medición de consumo. No se completan faltantes con ceros.
    - **Umbral estadístico:** se excluye cada medición de consumo menor a 100 de medias, medianas, percentiles, desvíos, totales y recuentos estadísticos. Los usuarios siguen en el padrón y esos valores se conservan en sus fichas.
    - **Dispersión:** P25–P75 contiene el 50% central; el desvío estándar es muestral y queda sin calcular cuando hay menos de dos mediciones de consumo.
    - **Intervenciones:** se lee únicamente A:L de CARGAR SOLUCIONES ACÁ del Excel de soluciones. Se conservan propuestas, ejecución, negativas y registros sin confirmar. Solo los vínculos confirmados se asignan al usuario.
    - **Pagos:** se cruzan cobranzas y facturación por el número final del comprobante y la ruta exacta del usuario. Se publica únicamente un resumen por Usua_ID y mes; nombres, domicilios, comprobantes y recibos individuales quedan fuera del tablero. Importe neto = pagos positivos menos ajustes negativos. Facturación pagada = importe aplicado a los comprobantes sobre la facturación positiva emitida; puede haberse pagado después del bimestre de emisión. Las visualizaciones agrupan meses calendario de a dos.
    - **Cruces de soluciones:** NIS exacto, Persona/Cuenta y corroboración con barrio. Conflictos y vínculos probables quedan pendientes. Nunca se identifica a un hogar solo por barrio.
    - **Encuestas:** la caracterización incluye todas las encuestas residenciales completas seleccionadas, también las que no tienen vínculo confirmado con el padrón. El vínculo se confirma por NIS o por un DNI único asociado al Usua_ID; identificadores contradictorios, documentos compartidos y barrios diferentes quedan sin asignar. Los DNI no se muestran ni se exportan. Sus filtros territoriales son independientes de los filtros de usuarios.
    - **Vulnerabilidad provisoria:** la ficha de hogares aplica la metodología exploratoria de CISUR: ingresos 50%, dimensión social 25% y materialidad INCALMAT 25%. La salida pública recibe únicamente el nivel económico; no publica ingresos ni gastos del hogar. Si falta alguna dimensión, el indicador general queda sin calcular.
    """)
    if mode == "Actualización automática":
        st.info("Las fuentes públicas se leen en vivo. Las fuentes privadas pasan por una salida depurada que se renueva cada hora: el DNI se utiliza solamente para resolver el cruce y nunca llega a Streamlit.")
    else:
        st.info("Esta vista usa la copia de respaldo incluida en la publicación.")

st.markdown(f'<div class="source-foot">EdERSA · Explorador de información · Lectura: {html.escape(str(fetched_at))} · Fuentes automáticas con caché de hasta 1 hora; Intervenciones y Pagos usan sus resúmenes vigentes.</div>', unsafe_allow_html=True)
