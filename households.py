"""Ficha de hogares e indicadores provisorios derivados de las encuestas."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import html

import pandas as pd
import streamlit as st

from charts import individual_history_chart
from characterization import render_linked_household
from interventions import normalized
from model import label_period
from selection_state import merge_visible_selection, selection_action, selection_counts
from surveys import PROBLEMS, yes_no


RISK_VALUE = {"Bajo": 1, "Medio": 2, "Alto": 3}
GENERAL_LABELS = {
    1: "Muy baja vulnerabilidad",
    2: "Vulnerabilidad baja",
    3: "Vulnerabilidad media-baja",
    4: "Vulnerabilidad media",
    5: "Vulnerabilidad media alta",
    6: "Vulnerabilidad media-alta",
    7: "Alta vulnerabilidad",
}
GENERAL_SHORT_LABELS = {
    1: "Muy baja",
    2: "Baja",
    3: "Media-baja",
    4: "Media",
    5: "Media alta",
    6: "Media-alta",
    7: "Alta",
}
RISK_COLORS = {
    "Bajo": ("#2E7D32", "#E2F3E6"),
    "Medio": ("#B87400", "#FFF1BF"),
    "Alto": ("#B4232F", "#FDE2E2"),
    "Sin datos suficientes": ("#667788", "#E9EEF2"),
}
HEATING_CATEGORIES = {
    "A1": "Eléctrica sin leña, sin AA",
    "A2": "Eléctrica sin leña (incluye AA en invierno), con AA",
    "B1": "Leña + eléctrica, sin AA",
    "B2": "Leña + eléctrica (incluye AA en invierno), con AA",
    "C1": "Sólo leña, sin AA",
    "C2": "Sólo leña, con AA no utilizado en invierno",
}
HEATING_COLORS = {
    "A1": ("#3B2A00", "#F2C14E"),
    "A2": ("#3B2A00", "#D8B24B"),
    "B1": ("#263442", "#B5A064"),
    "B2": ("#FFFFFF", "#7A8490"),
    "C1": ("#FFFFFF", "#486B8A"),
    "C2": ("#FFFFFF", "#173F5F"),
}


def _number(value):
    number = pd.to_numeric(value, errors="coerce")
    return None if pd.isna(number) else float(number)


def _risk_max(*values):
    valid = [value for value in values if value in RISK_VALUE]
    return max(valid, key=RISK_VALUE.get) if len(valid) == len(values) else None


def social_vulnerability(adults, people, rooms):
    """Return composition risk, crowding risk and the maximum social risk."""
    adults, people, rooms = _number(adults), _number(people), _number(rooms)
    composition = None
    if adults is not None and people is not None and adults >= 1 and people >= adults:
        minors = people - adults
        composition = "Alto" if minors > 0 and adults == 1 else "Medio" if minors > 0 else "Bajo"
    crowding = None
    if people is not None and rooms is not None and people > 0 and rooms > 0:
        ratio = people / rooms
        crowding = "Alto" if ratio >= 3 else "Medio" if ratio >= 2 else "Bajo"
    return composition, crowding, _risk_max(composition, crowding)


def _material_group(value, groups):
    key = normalized(value)
    for group, fragments in groups.items():
        if any(fragment in key for fragment in fragments):
            return group
    return None


def materiality_vulnerability(wall, floor, roof):
    """Apply the INCALMAT matrix from the supplied methodology."""
    wall_group = _material_group(wall, {
        0: ("ladrillo", "piedra", "bloque", "hormigon"),
        1: ("adobe", "madera"),
        2: ("carton", "palma", "paja", "desecho", "chapa", "fibrocemento"),
    })
    floor_group = _material_group(floor, {
        0: ("mosaico", "baldosa", "ceramica", "microcemento", "cemento alisado", "ladrillo fijo", "marmol"),
        1: ("madera",),
        2: ("alfombra", "goma", "ladrillo suelto", "tierra"),
    })
    roof_group = _material_group(roof, {
        0: ("losa", "teja", "pizarra"),
        1: ("chapa de metal",),
        2: ("chapa de plastico", "paja", "cana", "palma", "tabla", "carton", "cubierta provisoria"),
    })
    if None in (wall_group, floor_group, roof_group):
        return None, None
    matrix = (
        ((1, 1, 2), (1, 2, 3), (2, 3, 4)),
        ((1, 2, 3), (2, 3, 4), (3, 4, 5)),
        ((2, 3, 4), (3, 4, 5), (4, 5, 5)),
    )
    category = matrix[wall_group][floor_group][roof_group]
    return category, "Bajo" if category == 1 else "Medio" if category in (2, 3) else "Alto"


def general_vulnerability(social, materiality, economic):
    """Combine dimensions with weights 0.25, 0.25 and 0.50 into grades 1–7."""
    if any(value not in RISK_VALUE for value in (social, materiality, economic)):
        return None, "Sin datos suficientes", None
    weighted = 0.25 * RISK_VALUE[social] + 0.25 * RISK_VALUE[materiality] + 0.50 * RISK_VALUE[economic]
    raw_grade = Decimal(str(1 + (weighted - 1) * 3))
    grade = int(raw_grade.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return grade, GENERAL_LABELS[grade], weighted


def electrical_problem_indicator(row):
    answers = {field: yes_no(row.get(field)) for field in PROBLEMS}
    known = sum(value is not None for value in answers.values())
    count = sum(value is True for value in answers.values())
    if not known:
        return None, "Sin datos suficientes"
    severe = answers.get("principio_incendio_prob_electr") is True or answers.get("descarga_electrica_personas") is True
    short_circuit = answers.get("existen_corto_circuitos_sobrecarga") is True
    level = "Crítico" if severe else "Alto" if short_circuit or count >= 3 else "Medio" if count else "Sin problemas"
    return count, level


def disconnector_status(value):
    key = normalized(value)
    if "disyuntor" in key or "completo" in key:
        return "Sí"
    if key == "no" or ("solo" in key and "termica" in key):
        return "No"
    return "Sin dato"


def _disconnector_label(value):
    return "🟢 Sí" if value == "Sí" else "🔴 No" if value == "No" else "⚪ Sin dato"


def heating_category(row):
    """Classify the declared heating combination without inferring unknown answers."""
    wood = yes_no(row.get("estufa_lena"))
    electric_count = _number(row.get("calefactor_electrico_cantidad"))
    electric = electric_count > 0 if electric_count is not None else None
    air_count = _number(row.get("aire_acondicionado_cantidad"))
    air_answer = yes_no(row.get("aire_acondicionado_hay"))
    air = True if air_count is not None and air_count > 0 else False if air_count == 0 else air_answer
    if wood is None or electric is None or air is None:
        return None
    if wood is False:
        if air:
            return "A2"
        return "A1" if electric else None
    if electric:
        return "B2" if air else "B1"
    return "C2" if air else "C1"


def _heating_cell_style(value):
    if value not in HEATING_COLORS:
        return ""
    foreground, background = HEATING_COLORS[value]
    return f"background-color:{background};color:{foreground};font-weight:800"


def build_household_view(records, users, consumption, interventions):
    view = records.loc[records.residencial].copy()
    social_parts = view.apply(
        lambda row: social_vulnerability(row.get("personas_mayores_edad_cantidad"), row.get("personas_cantidad"), row.get("ambientes_totales")),
        axis=1,
    )
    view[["riesgo_composicion", "riesgo_hacinamiento", "vulnerabilidad_social"]] = pd.DataFrame(social_parts.tolist(), index=view.index)
    material_parts = view.apply(
        lambda row: materiality_vulnerability(row.get("vivienda_pared_material"), row.get("vivienda_piso_material"), row.get("vivienda_techo_exterior_material")),
        axis=1,
    )
    view[["incalmat", "vulnerabilidad_materialidad"]] = pd.DataFrame(material_parts.tolist(), index=view.index)
    view["vulnerabilidad_economica"] = view.get("ingreso_riesgo", pd.Series(index=view.index, dtype="object")).map(
        lambda value: str(value).strip().capitalize() if str(value).strip().capitalize() in RISK_VALUE else None
    )
    view["vulnerabilidad_economica_metodo"] = view.get("ingreso_metodo", pd.Series(index=view.index, dtype="object")).map(
        lambda value: str(value).strip().capitalize() if str(value).strip() else None
    )
    general = view.apply(lambda row: general_vulnerability(row.vulnerabilidad_social, row.vulnerabilidad_materialidad, row.vulnerabilidad_economica), axis=1)
    view[["vulnerabilidad_grado", "vulnerabilidad_general", "vulnerabilidad_puntaje"]] = pd.DataFrame(general.tolist(), index=view.index)
    electrical = view.apply(electrical_problem_indicator, axis=1)
    view[["problemas_electricos_cantidad", "problemas_electricos_indicador"]] = pd.DataFrame(electrical.tolist(), index=view.index)
    view["disyuntor"] = view.tablero_hay.map(disconnector_status)
    view["calefaccion_codigo"] = view.apply(heating_category, axis=1)
    view["hogar_id"] = view.apply(
        lambda row: str(row.get("_id")).strip() if pd.notna(row.get("_id")) and str(row.get("_id")).strip() else str(row.survey_uuid)[:8],
        axis=1,
    )
    view["ubicacion"] = view.apply(
        lambda row: " · ".join(part for part in (
            f"Mz. {str(row.get('manzana') or '').strip()}" if str(row.get("manzana") or "").strip() else "",
            f"Lote {str(row.get('lote') or '').strip()}" if str(row.get("lote") or "").strip() else "",
            f"Viv. {str(row.get('vivienda_n') or '').strip()}" if str(row.get("vivienda_n") or "").strip() else "",
        ) if part) or "Sin ubicación detallada",
        axis=1,
    )
    linked = view.usuario_id.ne("")
    view["usuario_vinculado"] = linked
    user_map = users.set_index("usuario_id") if not users.empty else pd.DataFrame()
    view["nis"] = view.usuario_id.map(user_map.nis) if not user_map.empty and "nis" in user_map else ""
    valid_consumption = consumption.loc[consumption.consumo.ge(100)]
    medians = valid_consumption.groupby("usuario_id").consumo.median()
    counts = consumption.groupby("usuario_id").size()
    view["consumo_mediano"] = view.usuario_id.map(medians)
    view["mediciones_consumo"] = view.usuario_id.map(counts).fillna(0).astype(int)
    view["tiene_consumo"] = view.mediciones_consumo.gt(0)
    confirmed = interventions.loc[interventions.vinculo.eq("Confirmado")].copy() if not interventions.empty else interventions.copy()
    if "duplicado_exacto" in confirmed:
        confirmed = confirmed.loc[~confirmed.duplicado_exacto]
    event_counts = confirmed.groupby("usuario_id").size() if not confirmed.empty else pd.Series(dtype="int64")
    view["intervenciones_cantidad"] = view.usuario_id.map(event_counts).fillna(0).astype(int)
    view["tiene_intervenciones"] = view.intervenciones_cantidad.gt(0)
    return view


def _fmt(value, decimals=0):
    if value is None or pd.isna(value):
        return "—"
    return f"{value:,.{decimals}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _yes_no(value):
    result = yes_no(value)
    return "Sí" if result is True else "No" if result is False else "Sin dato"


def _board_label(value):
    if pd.isna(value) or not str(value).strip():
        return "Sin dato"
    label = str(value).replace("_", " ").strip()
    key = normalized(label)
    if "completo" in key:
        return "Sí, completo"
    if "solo" in key and "termica" in key:
        return "Sí, térmicas"
    if "solo" in key and "disyuntor" in key:
        return "Sí, disyuntor"
    return "No" if key == "no" else label


def _water_electric_label(row):
    result = yes_no(row.get("energia_calefaccion_agua/Electricidad"))
    if result is None and "electricidad" in normalized(row.get("energia_calefaccion_agua")):
        result = True
    return "Sí" if result is True else "No" if result is False else "Sin dato"


def _air_conditioning_label(row):
    count = _number(row.get("aire_acondicionado_cantidad"))
    present = yes_no(row.get("aire_acondicionado_hay"))
    if count is not None and count > 0:
        return f"{_fmt(count)} equipo{'s' if count != 1 else ''}"
    return "Sí" if present is True else "No" if present is False or count == 0 else "Sin dato"


def general_semaphore(grade):
    if grade is None or pd.isna(grade):
        return "⚪", "Sin datos suficientes"
    if grade <= 2:
        return "🟢", "Bajo"
    if grade <= 5:
        return "🟡", "Medio"
    return "🔴", "Alto"


def _general_grade_label(grade):
    semaphore, _ = general_semaphore(grade)
    return f"{semaphore} {GENERAL_SHORT_LABELS[int(grade)]}" if grade is not None and pd.notna(grade) else "⚪ Sin datos"


def _vulnerability_card(label, value, note="", risk_override=None):
    risk = risk_override or (value if value in RISK_COLORS else "Sin datos suficientes")
    color, background = RISK_COLORS[risk]
    shown = value or "Sin datos suficientes"
    st.markdown(
        f'<div class="household-card" style="border-top-color:{color};background:{background}">'
        f'<small>{html.escape(label)}</small><strong>{html.escape(str(shown))}</strong><span>{html.escape(note)}</span></div>',
        unsafe_allow_html=True,
    )


def _chart(fig, key):
    fig.update_layout(template="plotly_white", height=390, margin=dict(l=12, r=12, t=70, b=20), font=dict(family="Arial", color="#36506B"), paper_bgcolor="white", plot_bgcolor="#EEF3F8", separators=",.")
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(gridcolor="#DCE5EF")
    st.plotly_chart(fig, width="stretch", key=key, config={"displaylogo": False})


def _household_listing(view):
    return pd.DataFrame({
        "Encuesta": view.hogar_id,
        "Barrio": view.barrio_encuesta,
        "Ubicación": view.ubicacion,
        "Personas": view.personas_cantidad.round().astype("Int64"),
        "Vulnerab.": view.vulnerabilidad_grado.map(_general_grade_label),
        "Calefacción": view.calefaccion_codigo.fillna("Sin clasif."),
        "Social": view.vulnerabilidad_social.fillna("Sin datos"),
        "Material": view.vulnerabilidad_materialidad.fillna("Sin datos"),
        "Económica": view.vulnerabilidad_economica.fillna("Sin datos"),
        "Prob. eléctr.": view.problemas_electricos_indicador,
        "Disyuntor": view.disyuntor.map(_disconnector_label),
        "Tablero": view.tablero_hay.map(_board_label),
        "Tierra": view.puesta_tierra_hay.map(_yes_no),
        "Estufa leña": view.estufa_lena.map(_yes_no),
        "Agua cal. eléct.": view.apply(_water_electric_label, axis=1),
        "Estufa gas": view.estufa_gas.map(_yes_no),
        "Aire acond.": view.apply(_air_conditioning_label, axis=1),
        "Usuario": view.usuario_vinculado.map({True: "Sí", False: "No"}),
        "Consumo": view.tiene_consumo.map({True: "Sí", False: "No"}),
        "Interv.": view.tiene_intervenciones.map({True: "Sí", False: "No"}),
    }).reset_index(drop=True)


def _household_export(view):
    export = _household_listing(view)
    export.insert(1, "Fecha encuesta", view.fecha_encuesta.map(lambda date: date.strftime("%d/%m/%Y") if pd.notna(date) else "Sin fecha").reset_index(drop=True))
    return export


def _style_household_listing(listing):
    return listing.style.map(
        lambda value: "background-color:#FDE2E2;color:#8D1E2B;font-weight:700" if value in ("Alto", "Crítico") else "background-color:#FFF1BF;color:#725000;font-weight:700" if value == "Medio" else "",
        subset=["Social", "Material", "Económica", "Prob. eléctr."],
    ).map(_heating_cell_style, subset=["Calefacción"]).set_properties(**{"text-align": "center"}).set_table_styles([{"selector": "th", "props": [("text-align", "center")]}])


def render_household_sheet(dataset, selected_records, fetched_at, xlsx_bytes):
    view = build_household_view(selected_records, dataset.users, dataset.consumption, dataset.interventions)
    st.markdown("""<style>
    .household-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin:14px 0 20px}
    .household-card{border:1px solid #DCE5EF;border-top:4px solid #91B2D6;border-radius:12px;padding:16px;min-height:112px;box-sizing:border-box}
    .household-card small{display:block;color:#536D84;font-weight:650;margin-bottom:9px}
    .household-card strong{display:block;color:#234B7B;font-size:1.12rem;line-height:1.25}
    .household-card span{display:block;color:#60788D;font-size:.76rem;line-height:1.35;margin-top:7px}
    @media(max-width:900px){.household-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
    @media(max-width:520px){.household-grid{grid-template-columns:1fr}}
    </style>""", unsafe_allow_html=True)
    st.markdown('<div class="section-sticky">Ficha hogares</div>', unsafe_allow_html=True)
    st.markdown('<div class="eyebrow">ENCUESTAS, VULNERABILIDAD Y VÍNCULOS</div>', unsafe_allow_html=True)
    st.title("Caracterización por hogar")
    st.markdown('<p class="intro">Una ficha por encuesta residencial completa. Integra vulnerabilidad provisoria, condiciones eléctricas y, cuando el vínculo está confirmado, consumo e intervenciones del suministro.</p>', unsafe_allow_html=True)
    st.markdown(f'<span class="badge">{html.escape(str(fetched_at))} · {_fmt(len(view))} hogares seleccionados</span>', unsafe_allow_html=True)
    if view.empty:
        st.info("No hay hogares residenciales completos con esta selección.")
        return

    st.markdown("### Elegí cómo querés trabajar")
    household_mode = st.segmented_control(
        "Modo de uso de la tabla",
        ["Ver ficha individual", "Seleccionar y descargar"],
        default="Ver ficha individual",
        required=True,
        format_func=lambda mode: "👤  Ficha individual" if mode == "Ver ficha individual" else "☑  Seleccionar y descargar",
        label_visibility="collapsed",
        width="stretch",
        key="household_table_mode",
    )
    mode_is_multiple = household_mode == "Seleccionar y descargar"
    mode_accent = "#B27D00" if mode_is_multiple else "#30598F"
    mode_soft = "#FFF7D6" if mode_is_multiple else "#EEF5FC"
    mode_title = "Selección múltiple de hogares" if mode_is_multiple else "Ficha individual de hogar"
    mode_description = (
        "Marcá uno, varios o todos los hogares y descargá únicamente esa selección. La selección se conserva al cambiar filtros."
        if mode_is_multiple
        else "Elegí un hogar de la tabla para abrir su ficha completa, con encuesta, vulnerabilidad y vínculos disponibles."
    )
    st.markdown(
        f'<style>.st-key-household_table_mode button[aria-checked="true"]{{background:{mode_accent}!important;border-color:{mode_accent}!important;color:white!important}}</style>'
        f'<div class="mode-banner" style="--mode-accent:{mode_accent};--mode-soft:{mode_soft}"><h3>{mode_title}</h3><p>{mode_description}</p></div>',
        unsafe_allow_html=True,
    )
    st.markdown("#### Filtros del universo")
    view["_filtro_vulnerabilidad"] = view.vulnerabilidad_grado.map(_general_grade_label)
    view["_filtro_calefaccion"] = view.calefaccion_codigo.fillna("Sin clasif.")
    view["_filtro_problemas"] = view.problemas_electricos_indicador.fillna("Sin datos suficientes")
    view["_filtro_tablero"] = view.tablero_hay.map(_board_label)
    view["_filtro_disyuntor"] = view.disyuntor.map(_disconnector_label)
    view["_filtro_estufa_lena"] = view.estufa_lena.map(_yes_no)
    available_view = view.copy()
    filter_columns = st.columns([1.2, 1, 1.1, 1.15, 1, 1])
    filter_specs = (
        (filter_columns[0], "Vulnerabilidad", "_filtro_vulnerabilidad", "household_filter_vulnerability"),
        (filter_columns[1], "Calefacción", "_filtro_calefaccion", "household_filter_heating"),
        (filter_columns[2], "Prob. eléctr.", "_filtro_problemas", "household_filter_electrical"),
        (filter_columns[3], "Tablero", "_filtro_tablero", "household_filter_board"),
        (filter_columns[4], "Disyuntor", "_filtro_disyuntor", "household_filter_disconnector"),
        (filter_columns[5], "Estufa leña", "_filtro_estufa_lena", "household_filter_wood_stove"),
    )
    for container, label, column, key in filter_specs:
        values = available_view[column].dropna().astype(str).unique().tolist()
        if column == "_filtro_vulnerabilidad":
            order = {f"{general_semaphore(grade)[0]} {label}": grade for grade, label in GENERAL_SHORT_LABELS.items()}
            values.sort(key=lambda value: order.get(value, 99))
        elif column == "_filtro_calefaccion":
            values.sort(key=lambda value: [*HEATING_CATEGORIES, "Sin clasif."].index(value))
        else:
            values.sort()
        selected = container.selectbox(label, ["Todos", *values], key=key)
        if selected != "Todos":
            view = view.loc[view[column].eq(selected)].copy()
    total_household_universe = dataset.surveys.records.loc[dataset.surveys.records.residencial, "survey_uuid"].nunique()
    if view.empty:
        st.markdown(
            f'<div class="universe-counter"><span>Hogares en la tabla</span><strong>0 sobre {_fmt(total_household_universe)} del universo</strong></div>',
            unsafe_allow_html=True,
        )
        st.info("No hay hogares que coincidan con estos filtros.")
        return
    st.markdown("#### Tabla de hogares")
    st.markdown(
        f'<div class="universe-counter"><span>Hogares en la tabla</span><strong>{_fmt(len(view))} sobre {_fmt(total_household_universe)} del universo</strong></div>',
        unsafe_allow_html=True,
    )
    listing = _household_listing(view)
    styled_listing = _style_household_listing(listing)
    table_config = {
        "Encuesta": st.column_config.TextColumn(width=86, pinned=True),
        "Barrio": st.column_config.TextColumn(width=165),
        "Ubicación": st.column_config.TextColumn(width=135),
        "Personas": st.column_config.NumberColumn(format="%d", width=75),
        "Vulnerab.": st.column_config.TextColumn(width=115),
        "Calefacción": st.column_config.TextColumn(width=92, help="A1–A2: eléctrica sin leña. B1–B2: leña + eléctrica. C1–C2: sólo leña. Los códigos 2 incluyen aire acondicionado."),
    }
    if household_mode == "Seleccionar y descargar":
        visible_ids = view.survey_uuid.astype(str).tolist()
        valid_ids = set(dataset.surveys.records.loc[dataset.surveys.records.residencial, "survey_uuid"].astype(str))
        selection_key = "selected_household_ids"
        selected_ids = set(st.session_state.get(selection_key, [])) & valid_ids
        version_key = "selected_household_ids_version"
        action_columns = st.columns([1.35, 1, 1.2, 3])
        action = None
        if action_columns[0].button("Todos visibles", key="select_all_visible_households", width="stretch"):
            action = "all_visible"
        if action_columns[1].button("Ninguno", key="select_no_households", width="stretch"):
            action = "none"
        if action_columns[2].button("Invertir visibles", key="invert_visible_households", width="stretch"):
            action = "invert_visible"
        if action:
            selected_ids = selection_action(selected_ids, visible_ids, action)
            st.session_state[version_key] = st.session_state.get(version_key, 0) + 1
        st.session_state[selection_key] = sorted(selected_ids)
        editable_listing = listing.copy()
        editable_listing.insert(0, "Elegir", [survey_id in selected_ids for survey_id in visible_ids])
        editor = st.data_editor(
            _style_household_listing(editable_listing),
            hide_index=True,
            width="stretch",
            height=440,
            row_height=28,
            disabled=list(listing.columns),
            column_config={
                "Elegir": st.column_config.CheckboxColumn(width=72, pinned=True, help="Marcá los hogares que querés descargar."),
                **table_config,
            },
            key=f"household_multi_table_{pd.util.hash_pandas_object(view[['survey_uuid']]).sum()}_{st.session_state.get(version_key, 0)}",
        )
        checked_ids = {visible_ids[position] for position, checked in enumerate(editor["Elegir"].fillna(False)) if checked}
        selected_ids = merge_visible_selection(selected_ids, visible_ids, checked_ids)
        st.session_state[selection_key] = sorted(selected_ids)
        selected_total, selected_visible, selected_hidden = selection_counts(selected_ids, visible_ids)
        hidden_note = f" · {_fmt(selected_hidden)} fuera de los filtros actuales" if selected_hidden else ""
        st.caption(f"{_fmt(selected_total)} hogares seleccionados · {_fmt(selected_visible)} visibles{hidden_note}.")
        if selected_ids:
            all_households = build_household_view(dataset.surveys.records, dataset.users, dataset.consumption, dataset.interventions)
            selected_households = all_households.loc[all_households.survey_uuid.astype(str).isin(selected_ids)].copy()
            selected_export = _household_export(selected_households)
        else:
            selected_export = _household_export(view).iloc[0:0].copy()
        st.download_button(
            "Descargar hogares seleccionados · Excel",
            xlsx_bytes(selected_export),
            "edersa_hogares_seleccionados.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            disabled=selected_export.empty,
            key="download_selected_households",
        )
        return

    st.caption("Seleccioná una fila para abrir la ficha. El índice general solo se calcula cuando están disponibles las tres dimensiones.")
    event = st.dataframe(
        styled_listing,
        hide_index=True, width="stretch", height=440, row_height=28, on_select="rerun", selection_mode="single-row",
        column_config=table_config,
        key="household_table_" + str(pd.util.hash_pandas_object(view[["survey_uuid"]]).sum()),
    )
    st.download_button("Descargar resultados filtrados · Excel", xlsx_bytes(_household_export(view)), "edersa_hogares.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key="download_households")
    selected_index = event.selection.rows[0] if event.selection.rows else 0
    row = view.iloc[selected_index]

    st.divider()
    st.subheader(f"Hogar · encuesta {row.hogar_id}")
    date_label = row.fecha_encuesta.strftime("%d/%m/%Y") if pd.notna(row.fecha_encuesta) else "Sin fecha"
    st.caption(f"{row.barrio_encuesta} · {row.ubicacion} · encuesta {date_label}")
    link_col, consumption_col, intervention_col = st.columns(3)
    link_col.metric("Usuario EdERSA vinculado", "Sí" if row.usuario_vinculado else "No")
    consumption_col.metric("Tiene consumo", "Sí" if row.tiene_consumo else "No")
    intervention_col.metric("Tiene intervenciones", "Sí" if row.tiene_intervenciones else "No")

    st.markdown("#### Vulnerabilidad provisoria")
    cols = st.columns(4)
    with cols[0]:
        semaphore, general_risk = general_semaphore(row.vulnerabilidad_grado)
        _vulnerability_card("Vulnerabilidad general", _general_grade_label(row.vulnerabilidad_grado), "" if pd.notna(row.vulnerabilidad_grado) else "Falta al menos una dimensión", general_risk)
    with cols[1]:
        _vulnerability_card("Dimensión social", row.vulnerabilidad_social, f"Composición: {row.riesgo_composicion or 'sin dato'} · Hacinamiento: {row.riesgo_hacinamiento or 'sin dato'}")
    with cols[2]:
        _vulnerability_card("Materialidad", row.vulnerabilidad_materialidad, f"INCALMAT {int(row.incalmat) if pd.notna(row.incalmat) else 'sin dato'}")
    with cols[3]:
        economic_note = f"Método {str(row.vulnerabilidad_economica_metodo).lower()} · no se publican montos" if row.vulnerabilidad_economica_metodo else "Se publica el nivel, no los montos del hogar"
        _vulnerability_card("Dimensión económica", row.vulnerabilidad_economica, economic_note)
    with st.expander("Cómo se construye el indicador"):
        st.markdown("""
        - **Social:** toma el mayor riesgo entre composición familiar y personas por ambiente.
        - **Materialidad:** aplica la matriz INCALMAT a pared, piso y techo exterior.
        - **Económica:** si se relevaron todos los adultos, compara ingresos y gastos con un margen de ±10%; de lo contrario usa la suficiencia declarada. La salida pública conserva solo el nivel.
        - **General:** pondera económica 50%, social 25% y materialidad 25%. Los niveles bajo/medio/alto se llevan a una escala de 1 a 7. Si falta una dimensión no se calcula.

        Es un índice exploratorio y provisorio: sirve para describir y priorizar revisión, no para decidir automáticamente tarifas, subsidios o asistencia.
        """)

    st.markdown("#### Calefacción")
    heating_code = row.calefaccion_codigo if pd.notna(row.calefaccion_codigo) else "Sin clasif."
    heating_description = HEATING_CATEGORIES.get(heating_code, "Faltan datos o el hogar no declaró leña, calefactor eléctrico ni aire acondicionado como combinación clasificable.")
    heating_col, heating_note_col = st.columns([1, 3])
    heating_foreground, heating_background = HEATING_COLORS.get(heating_code, ("#52697D", "#E9EEF2"))
    heating_col.markdown(
        f'<div class="household-card" style="border-top-color:{heating_background};background:{heating_background}">'
        f'<small style="color:{heating_foreground}">Código</small><strong style="color:{heating_foreground};font-size:1.55rem">{html.escape(heating_code)}</strong>'
        f'<span style="color:{heating_foreground}">Clasificación de calefacción</span></div>',
        unsafe_allow_html=True,
    )
    heating_note_col.markdown(f"**{html.escape(heating_description)}**")
    heating_note_col.caption("Cuando hay leña y aire, B2 requiere además calefactor eléctrico declarado; sin calefactor eléctrico se clasifica C2.")

    st.markdown("#### Instalación y problemas eléctricos")
    electric_cols = st.columns(4)
    electric_cols[0].metric("Indicador de problemas", row.problemas_electricos_indicador, help="Crítico: descarga a personas o principio de incendio. Alto: cortocircuitos/sobrecarga o 3 o más problemas. Medio: 1 o 2 problemas restantes. Sin problemas: todas las respuestas disponibles son negativas.")
    electric_cols[1].metric("Problemas declarados", _fmt(row.problemas_electricos_cantidad), help=f"Cantidad de respuestas afirmativas entre {len(PROBLEMS)} problemas relevados.")
    electric_cols[2].metric("Disyuntor", _disconnector_label(row.disyuntor))
    electric_cols[3].metric("Tablero", _board_label(row.tablero_hay))
    electrical_detail = pd.DataFrame([
        ("Pilar", _yes_no(row.pilar_hay)),
        ("Tablero", _board_label(row.tablero_hay)),
        ("Disyuntor", _disconnector_label(row.disyuntor)),
        ("Puesta a tierra", _yes_no(row.puesta_tierra_hay)),
        *[(label, _yes_no(row.get(field))) for field, label in PROBLEMS.items()],
    ], columns=["Variable", "Respuesta"])
    st.dataframe(electrical_detail, hide_index=True, width="stretch")

    st.markdown("#### Equipamiento y energía del hogar")
    equipment_cols = st.columns(4)
    equipment_cols[0].metric("Estufa a leña", _yes_no(row.estufa_lena))
    equipment_cols[1].metric("Agua caliente eléctrica", _water_electric_label(row), help="Indica si la electricidad es una de las fuentes utilizadas para calentar agua. El equipo específico queda en el detalle del relevamiento.")
    equipment_cols[2].metric("Estufa a gas", _yes_no(row.estufa_gas))
    equipment_cols[3].metric("Aire acondicionado", _air_conditioning_label(row))

    if row.tiene_consumo:
        with st.expander("Consumo vinculado", expanded=True):
            history = dataset.consumption.loc[dataset.consumption.usuario_id.eq(row.usuario_id)].sort_values("periodo")
            st.metric("Consumo mediano · mediciones ≥100", _fmt(row.consumo_mediano, 2))
            fig = individual_history_chart(history[["periodo", "consumo"]], history)
            _chart(fig, "household_consumption_" + row.survey_uuid)
            display = history.assign(periodo=history.periodo.map(label_period)).rename(columns={"periodo": "Período consumido", "consumo": "Consumo"})
            st.dataframe(display, hide_index=True, width="stretch")
    else:
        st.caption("Sin historial de consumo vinculado a este hogar.")

    if row.tiene_intervenciones:
        with st.expander("Intervenciones vinculadas", expanded=True):
            events = dataset.interventions.loc[dataset.interventions.usuario_id.eq(row.usuario_id) & dataset.interventions.vinculo.eq("Confirmado")].copy()
            if "duplicado_exacto" in events:
                events = events.loc[~events.duplicado_exacto]
            columns = {"solucion": "Solución / propuesta", "estado": "Estado", "fecha": "Fecha", "fecha_fuente": "Fecha o nota original", "barrio_fuente": "Barrio informado", "criterio": "Criterio del vínculo"}
            st.dataframe(events[[column for column in columns if column in events]].rename(columns=columns), hide_index=True, width="stretch")
    else:
        st.caption("Sin intervenciones con vínculo confirmado para este hogar.")

    st.markdown("#### Resto del relevamiento")
    render_linked_household(row)
