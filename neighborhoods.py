"""Indicadores barriales: usuarios observados y brechas estimadas por separado."""
import html
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st
from model import MIN_CONSUMPTION, label_period

CRITICAL_MEDIAN = 1000
NEIGHBORHOOD_CHART_VISIBLE_ROWS = 30


@st.cache_resource(ttl=3600, show_spinner=False)
def neighborhood_indicators(users, consumption, neighborhoods):
    reference = consumption.periodo.max() if len(consumption) else pd.NaT
    history = {uid: dict(zip(group.periodo, group.consumo)) for uid, group in consumption.groupby("usuario_id")}
    records = []
    for user in users.itertuples():
        readings = history.get(user.usuario_id, {})
        latest = readings.get(reference, float("nan"))
        consecutive = 0
        current = reference
        while pd.notna(current) and current in readings and readings[current] < MIN_CONSUMPTION:
            consecutive += 1
            current -= pd.DateOffset(months=2)
        no_history = not readings
        persistent = consecutive * 2 > 3
        eligible_readings = [value for value in readings.values() if pd.notna(value) and value >= MIN_CONSUMPTION]
        user_median = pd.Series(eligible_readings, dtype="float64").median() if eligible_readings else float("nan")
        critical = pd.notna(user_median) and user_median > CRITICAL_MEDIAN
        latest_eligible = pd.notna(latest) and latest >= MIN_CONSUMPTION
        chart_latest_eligible = not critical and latest_eligible
        chart_persistent = not critical and persistent
        chart_no_history = not critical and no_history
        chart_other = not (critical or chart_latest_eligible or chart_persistent or chart_no_history)
        status = "Sin consumo en todo el historial" if no_history else "Consumo bajo persistente" if persistent else "Consumo ≥100 en el último período" if pd.notna(latest) and latest >= MIN_CONSUMPTION else "Otros usuarios registrados"
        debt_available = bool(getattr(user, "deuda_fuente_disponible", False))
        debt_amount = getattr(user, "deuda_60_mas", 0.0)
        debt_amount = debt_amount if pd.notna(debt_amount) else 0.0
        debt_status = getattr(user, "estado_deuda", "Al día" if debt_available else "Sin datos")
        has_debt = bool(getattr(user, "tiene_deuda", debt_status in {"En plan de pago", "Recuperable", "Moroso", "Crónico", "Difícil recupero"}))
        supply_status = getattr(user, "estado_suministro", "Sin información")
        known_supply_statuses = {"Conectado", "Aviso de corte", "Suspendido", "Corte"}
        records.append({"usuario_id": user.usuario_id, "nis": user.nis, "renabap": user.renabap, "barrio": user.barrio, "localidad": user.localidad, "consumo_ultimo": latest, "mediana_consumo_usuario": user_median, "usuario_critico": critical, "meses_bajos_consecutivos": consecutive * 2, "sin_historial": no_history, "bajo_persistente": persistent, "posible_irregularidad": no_history or persistent, "grafico_consumo_valido": chart_latest_eligible, "grafico_bajo_persistente": chart_persistent, "grafico_sin_historial": chart_no_history, "grafico_otros": chart_other, "estado": status, "deuda_fuente_disponible": debt_available, "deuda_60_mas": debt_amount, "estado_deuda": debt_status, "tiene_deuda": has_debt, "deuda_positiva": max(debt_amount, 0.0) if has_debt else 0.0, "deuda_mayor_60": has_debt and debt_amount > 0, "fin_al_dia": debt_status == "Al día", "fin_plan_pago": debt_status == "En plan de pago", "fin_recuperable": debt_status == "Recuperable", "fin_moroso": debt_status == "Moroso", "fin_cronico": debt_status == "Crónico", "fin_dificil": debt_status == "Difícil recupero", "fin_sin_datos": debt_status == "Sin datos", "estado_suministro": supply_status, "deudor_conectado": has_debt and supply_status == "Conectado", "deudor_aviso_corte": has_debt and supply_status == "Aviso de corte", "deudor_suspendido": has_debt and supply_status == "Suspendido", "deudor_corte": has_debt and supply_status == "Corte", "deudor_otro_estado": has_debt and supply_status not in known_supply_statuses})
    detail = pd.DataFrame(records, columns=["usuario_id","nis","renabap","barrio","localidad","consumo_ultimo","mediana_consumo_usuario","usuario_critico","meses_bajos_consecutivos","sin_historial","bajo_persistente","posible_irregularidad","grafico_consumo_valido","grafico_bajo_persistente","grafico_sin_historial","grafico_otros","estado","deuda_fuente_disponible","deuda_60_mas","estado_deuda","tiene_deuda","deuda_positiva","deuda_mayor_60","fin_al_dia","fin_plan_pago","fin_recuperable","fin_moroso","fin_cronico","fin_dificil","fin_sin_datos","estado_suministro","deudor_conectado","deudor_aviso_corte","deudor_suspendido","deudor_corte","deudor_otro_estado"])
    table = neighborhoods.copy()
    table["etiqueta"] = table.barrio + " · " + table.localidad + " · " + table.renabap
    aggregation = detail.groupby("renabap").agg(
        usuarios_registrados=("usuario_id","nunique"), sin_historial=("sin_historial","sum"),
        bajo_persistente=("bajo_persistente","sum"), posibles_irregulares=("posible_irregularidad","sum"),
        usuarios_criticos=("usuario_critico","sum"), usuarios_estadistica_grafico=("grafico_consumo_valido","sum"),
        bajo_persistente_grafico=("grafico_bajo_persistente","sum"), sin_historial_grafico=("grafico_sin_historial","sum"),
        otros_registrados_grafico=("grafico_otros","sum"), usuarios_con_dato_deuda=("usuario_id","nunique"),
        usuarios_con_deuda=("tiene_deuda","sum"), usuarios_deuda_60_mas=("deuda_mayor_60","sum"),
        deuda_total=("deuda_positiva","sum"), financieros_al_dia=("fin_al_dia","sum"),
        financieros_plan_pago=("fin_plan_pago","sum"), financieros_recuperables=("fin_recuperable","sum"),
        financieros_morosos=("fin_moroso","sum"), financieros_cronicos=("fin_cronico","sum"),
        financieros_dificiles=("fin_dificil","sum"), financieros_sin_datos=("fin_sin_datos","sum"),
        deudores_conectados=("deudor_conectado","sum"), deudores_aviso_corte=("deudor_aviso_corte","sum"),
        deudores_suspendidos=("deudor_suspendido","sum"), deudores_corte=("deudor_corte","sum"),
        deudores_otro_estado=("deudor_otro_estado","sum"))
    table = table.merge(aggregation,on="renabap",how="left",validate="one_to_one")
    for column in ("usuarios_registrados","sin_historial","bajo_persistente","posibles_irregulares","usuarios_criticos","usuarios_estadistica_grafico","bajo_persistente_grafico","sin_historial_grafico","otros_registrados_grafico","usuarios_con_dato_deuda","usuarios_con_deuda","usuarios_deuda_60_mas","financieros_al_dia","financieros_plan_pago","financieros_recuperables","financieros_morosos","financieros_cronicos","financieros_dificiles","financieros_sin_datos","deudores_conectados","deudores_aviso_corte","deudores_suspendidos","deudores_corte","deudores_otro_estado"):
        table[column] = table[column].fillna(0).astype(int)
    table["deuda_total"] = table.deuda_total.fillna(0.0)
    table["deuda_media_60_mas"] = table.deuda_total / table.usuarios_deuda_60_mas.replace(0,float("nan"))
    table["deudores_otro_suministro"] = table.usuarios_con_deuda - table.deudores_conectados
    table["incidencia_deuda_pct"] = table.usuarios_con_deuda / table.usuarios_registrados.replace(0,float("nan")) * 100
    table["cobertura_deuda_pct"] = table.usuarios_con_dato_deuda / table.usuarios_registrados.replace(0,float("nan")) * 100
    observed = detail.loc[detail.consumo_ultimo.notna()].groupby("renabap").usuario_id.nunique()
    eligible = detail.loc[detail.consumo_ultimo.ge(MIN_CONSUMPTION)].groupby("renabap").agg(usuarios_estadistica=("usuario_id","nunique"), mediana_consumo=("consumo_ultimo","median"))
    table = table.merge(eligible,on="renabap",how="left",validate="one_to_one")
    table["usuarios_estadistica"] = table.usuarios_estadistica.fillna(0).astype(int)
    table["consumidores_con_registro"] = table.renabap.map(observed).fillna(0).astype(int)
    table["sin_dato_ultimo_con_historia"] = table.usuarios_registrados - table.consumidores_con_registro - table.sin_historial
    table["otros_registrados"] = table.usuarios_registrados - table.usuarios_estadistica - table.posibles_irregulares
    table["incidencia_pct"] = table.posibles_irregulares / table.usuarios_registrados.replace(0,float("nan")) * 100
    estimates = table.viviendas_estimadas.where(table.viviendas_estimadas.ge(0))
    table["sin_medidor_estimado"] = (estimates - table.usuarios_registrados).clip(lower=0)
    table["brecha_sin_medidor_pct"] = table.sin_medidor_estimado / estimates.where(estimates.gt(0)) * 100
    table["cobertura_servicio_pct"] = table.usuarios_registrados.clip(upper=estimates) / estimates.where(estimates.gt(0)) * 100
    table["usuarios_sobre_estimacion"] = (table.usuarios_registrados - estimates).clip(lower=0)
    table["periodo_consumido"] = label_period(reference)
    return table, detail, reference


def fmt(value, digits=0):
    if pd.isna(value):
        return "—"
    return f"{value:,.{digits}f}".replace(",","_").replace(".",",").replace("_",".")


NEIGHBORHOOD_CHART_KEY = "barrio_consumption_and_service"
NEIGHBORHOOD_DETAIL_KEY = "barrio_detail"


def selected_neighborhood_from_event(event):
    """Return the RENABAP stored in the custom data of a selected chart point."""
    if not event:
        return None
    selection = getattr(event, "selection", None)
    if selection is None and isinstance(event, dict):
        selection = event.get("selection", event)
    points = getattr(selection, "points", None)
    if points is None and isinstance(selection, dict):
        points = selection.get("points", [])
    if not points:
        return None
    point = points[-1]
    customdata = point.get("customdata") if isinstance(point, dict) else getattr(point, "customdata", None)
    if not customdata:
        return None
    return str(customdata[0])


def select_neighborhood_from_chart():
    chosen = selected_neighborhood_from_event(st.session_state.get(NEIGHBORHOOD_CHART_KEY))
    if chosen:
        st.session_state[NEIGHBORHOOD_DETAIL_KEY] = chosen


def plot(fig, key, height=530, *, on_select="ignore", selection_mode=("points", "box", "lasso")):
    legend_y = 1 + 24 / max(height - 180, 1)
    fig.update_layout(template="plotly_white",height=height,margin=dict(l=8,r=100,t=140,b=40,autoexpand=False),font=dict(color="#36506B",size=11),paper_bgcolor="white",plot_bgcolor="white",legend=dict(orientation="h",y=legend_y,yanchor="bottom",x=0,xanchor="left",entrywidth=175,entrywidthmode="pixels",font=dict(size=9)),legend_title_text="",separators=",.")
    return st.plotly_chart(fig,key=key,width="stretch",config={"displaylogo":False},on_select=on_select,selection_mode=selection_mode)


def neighborhood_comparison_chart(visible):
    """Shared barrio rows across consumption, service and financial panels."""
    visible = visible.copy()
    visible["etiqueta"] = [f"{html.escape(str(row.barrio))} ({html.escape(str(row.renabap))})<br>{html.escape(str(row.localidad))}" for row in visible.itertuples()]
    fig = make_subplots(rows=1,cols=3,shared_yaxes=True,horizontal_spacing=.06,
                        subplot_titles=("Tipo de consumo", "Acceso al servicio", "Situación de deuda"))
    fig.update_annotations(font_size=12)
    categories = [
        ("usuarios_estadistica_grafico","Consumo ≥100","#2E7D32"),
        ("otros_registrados_grafico","Bajo aislado / sin dato reciente","#CFD9E6"),
        ("bajo_persistente_grafico","Consumo <100 por ≥4 meses","#FFC600"),
        ("sin_historial_grafico","Sin registros de consumo","#8F6A6C"),
        ("usuarios_criticos","Crítico · mediana >1.000","#D13C42"),
    ]
    for column,label,color in categories:
        shares = visible[column] / visible.usuarios_registrados.replace(0,float("nan")) * 100
        fig.add_trace(go.Bar(y=visible.etiqueta,x=shares,name=label,
            orientation="h",marker_color=color,legendgroup="consumo",text=shares.where(shares.gt(0),""),texttemplate="%{text:.1f}%",textposition="inside",
            customdata=list(zip(visible.renabap,visible[column],visible.usuarios_registrados)),hovertemplate=f"%{{y}}<br>{label}: %{{customdata[1]:,.0f}} usuarios<br>%{{x:,.2f}}% de %{{customdata[2]:,.0f}} registrados<extra></extra>"),row=1,col=1)
    estimates = visible.viviendas_estimadas.where(visible.viviendas_estimadas.gt(0))
    covered = visible.usuarios_registrados.clip(upper=estimates)
    for column,label,color in [("usuarios_registrados","Con servicio registrado","#FFC600"),("sin_medidor_estimado","Sin medidor · estimación","#30598F")]:
        shares = (covered if column == "usuarios_registrados" else visible[column]) / estimates * 100
        custom = list(zip(visible.renabap,visible[column],visible.viviendas_estimadas,visible.usuarios_registrados))
        fig.add_trace(go.Bar(y=visible.etiqueta,x=shares,name=label,
            orientation="h",marker_color=color,legendgroup="servicio",text=shares.where(shares.gt(0),""),texttemplate="%{text:.1f}%",textposition="inside",
            customdata=custom,hovertemplate=f"%{{y}}<br>{label}: %{{customdata[1]:,.0f}}<br>Cobertura estimada: %{{x:,.2f}}%<br>Familias estimadas (base viviendas): %{{customdata[2]:,.0f}}<br>Usuarios registrados: %{{customdata[3]:,.0f}}<extra></extra>"),row=1,col=2)
    financial_categories = [
        ("financieros_al_dia","Al día","#66A96B"),
        ("financieros_plan_pago","En plan de pago","#2C7A9B"),
        ("financieros_recuperables","Recuperable","#FFC600"),
        ("financieros_morosos","Moroso","#E98524"),
        ("financieros_cronicos","Crónico","#D13C42"),
        ("financieros_dificiles","Difícil recupero","#7A1730"),
        ("financieros_sin_datos","Sin datos","#9AA6B2"),
    ]
    for column,label,color in financial_categories:
        shares = visible[column] / visible.usuarios_registrados.replace(0,float("nan")) * 100
        fig.add_trace(go.Bar(y=visible.etiqueta,x=shares,name=label,
            orientation="h",marker_color=color,legendgroup="deuda",text=shares.where(shares.gt(0),""),texttemplate="%{text:.1f}%",textposition="inside",
            customdata=list(zip(visible.renabap,visible[column],visible.usuarios_registrados)),hovertemplate=f"%{{y}}<br>{label}: %{{customdata[1]:,.0f}} usuarios<br>%{{x:,.2f}}% de %{{customdata[2]:,.0f}} registrados<extra></extra>"),row=1,col=3)
    # Una sola serie de texto reemplaza una anotaciÃ³n Plotly por barrio.
    # add_annotation en un bucle escala muy mal y hacÃ­a lento el grÃ¡fico con
    # el listado completo de barrios.
    if len(visible) == 1:
        fig.add_annotation(x=1.04, xref="x3 domain", y=visible.etiqueta.iloc[0], yref="y3", text=fmt(visible.usuarios_registrados.iloc[0]), showarrow=False, xanchor="left", font=dict(size=11, color="#30598F"))
    else:
        fig.add_trace(go.Scatter(
            x=[102] * len(visible),
            y=visible.etiqueta,
            mode="text",
            text=visible.usuarios_registrados.map(fmt),
            textposition="middle right",
            textfont=dict(size=11, color="#30598F"),
            customdata=list(zip(visible.renabap, visible.usuarios_registrados)),
            hoverinfo="skip",
            showlegend=False,
            cliponaxis=False,
            xaxis="x3",
            yaxis="y3",
        ))
    fig.add_annotation(x=1.04,xref="x3 domain",y=1.04,yref="paper",text="Usuarios<br>EdERSA",showarrow=False,xanchor="left",yanchor="bottom",font=dict(size=11,color="#30598F"))
    fig.update_layout(barmode="stack",bargap=.28)
    fig.update_xaxes(title_text="Usuarios (%)",range=[0,100],ticksuffix="%",row=1,col=1)
    fig.update_xaxes(title_text="Cobertura estimada (%)",range=[0,100],ticksuffix="%",row=1,col=2)
    fig.update_xaxes(title_text="Usuarios (%)",range=[0,118],ticksuffix="%",row=1,col=3)
    fig.update_yaxes(categoryorder="array",categoryarray=visible.etiqueta.tolist())
    return fig


def neighborhood_export_table(ordered, labels):
    """Build the complete barrio table, without applying the chart page slice."""
    return ordered.loc[:, list(labels)].rename(columns=labels).reset_index(drop=True)


def neighborhood_chart_dimensions(row_count):
    """Return full chart height and a viewport capped at 30 visible rows."""
    full_height = max(560, row_count * 48 + 300)
    viewport_height = min(full_height, NEIGHBORHOOD_CHART_VISIBLE_ROWS * 48 + 300)
    return full_height, viewport_height


def render_neighborhoods(dataset, selected_neighborhoods, xlsx_bytes):
    # Los indicadores se calculan una vez para el padrÃ³n completo y luego se
    # recorta el resultado. AsÃ­ cambiar un filtro de barrio no vuelve a
    # recorrer los 9.500 usuarios.
    table, detail, reference = neighborhood_indicators(dataset.users,dataset.consumption,dataset.neighborhoods)
    table = table.loc[table.renabap.isin(selected_neighborhoods.renabap)].copy()
    st.markdown("""<style>
    .barrio-hero{background:#30598F;color:white;border-top:5px solid #FFC600;border-radius:16px;padding:25px 30px;margin:0 0 20px}
    .barrio-hero h1{color:white;font-size:2.1rem;margin:0 0 12px}
    .barrio-hero p{color:#E7EFF8;line-height:1.6;margin:0}
    .barrio-note{background:#FFF6D5;border-left:4px solid #FFC600;border-radius:0 10px 10px 0;padding:16px 20px;margin:20px 0;color:#624C10;line-height:1.6}
    </style>""",unsafe_allow_html=True)
    st.markdown('<div class="barrio-hero"><h1>Barrios: cobertura e incidencia</h1><p>Usuarios registrados, señales de consumo y una estimación de la brecha de medición. Cada indicador conserva su unidad y su denominador.</p></div>',unsafe_allow_html=True)
    if table.empty:
        st.info("No hay barrios para la selección territorial.")
        return
    scoped = detail.loc[detail.renabap.isin(table.renabap)]
    registered = int(table.usuarios_registrados.sum())
    flagged = int(table.posibles_irregulares.sum())
    median = scoped.loc[scoped.consumo_ultimo.ge(MIN_CONSUMPTION),"consumo_ultimo"].median()
    a,b,c,d = st.columns(4)
    a.metric("Usuarios registrados",fmt(registered),help="Usua_ID únicos del padrón, con o sin registros de consumo.")
    b.metric("Posibles colgados",fmt(flagged),delta=f"{fmt(flagged / registered * 100 if registered else float('nan'),2)}% de usuarios",delta_color="off",help="Criterio de datos: consumo <100 durante al menos dos bimestres consecutivos o sin registros en todo el historial. No constata conexión irregular.")
    gap_sum = table.sin_medidor_estimado.sum(min_count=1)
    estimated_sum = table.viviendas_estimadas.sum(min_count=1)
    c.metric("Sin medidor · estimación",fmt(gap_sum),delta=f"{fmt(gap_sum / estimated_sum * 100 if estimated_sum > 0 else float('nan'),2)}% de viviendas estimadas",delta_color="off",help="Suma por barrio de máximo(viviendas estimadas − usuarios registrados, 0). No es una observación de medidores.")
    d.metric("Mediana de consumo",fmt(median,2),help="Último período consumido; solo usuarios con consumo ≥100. No es el promedio de las medianas de los barrios.")
    st.caption(f"Referencia de consumo: {label_period(reference)} · {fmt(len(table))} barrios · Incidencia de casos a revisar: {fmt(flagged / registered * 100 if registered else float('nan'),2)}% de los usuarios registrados.")
    st.markdown('<div class="barrio-note"><b>Dos lecturas diferentes:</b> los casos a revisar se cuentan entre usuarios registrados; la cantidad sin medidor es una brecha estimada de viviendas frente al padrón. Tener consumo bajo o ausente no confirma una conexión irregular.</div>',unsafe_allow_html=True)

    st.markdown("### Deuda")
    debtors = int(table.usuarios_con_deuda.sum())
    debt_mean = scoped.loc[scoped.deuda_60_mas.gt(0),"deuda_60_mas"].mean()
    difficult = int(table.financieros_dificiles.sum())
    a,b,c,d = st.columns(4)
    a.metric("Con deuda vencida",fmt(debtors),help="Usuarios en plan de pago o clasificados como Recuperable, Moroso, Crónico o Difícil recupero.")
    b.metric("Incidencia",fmt(debtors / registered * 100 if registered else float("nan"),2)+"%" if registered else "Sin base",help="Porcentaje de usuarios con deuda sobre el total de usuarios registrados en los barrios seleccionados.")
    c.metric("Media +60",fmt(debt_mean,2),help="Importe vencido promedio por usuario con saldo positivo de 60 días o más. Se suman los saldos positivos de 60-90, 90-120, 120-270 y +270 días y se dividen por la cantidad de usuarios con deuda +60. No incluye deuda reciente ni Subtotal I.")
    d.metric("Difícil recupero",fmt(difficult),help="Más de 270 días de deuda y suministro cortado o suspendido.")
    st.caption("Situación de deuda: Al día sin deuda vencida; Recuperable de 1 a 90 días; Moroso de más de 90 a 270; Crónico con más de 270 días y servicio; Difícil recupero con más de 270 días y suministro cortado o suspendido; Sin datos cuando no hay información de deuda.")
    a,b = st.columns(2)
    connected_debtors = int(table.deudores_conectados.sum())
    a.metric("Conectados con deuda",fmt(connected_debtors),help="Usuarios con deuda cuyo estado de suministro es CONE (Conectado).")
    b.metric("Otro estado con deuda",fmt(debtors-connected_debtors),help="Usuarios con deuda cuyo suministro no está Conectado. Engloba Aviso de corte (AVIS), Suspendido (SUSP), Corte (CORT) y cualquier otro código no definido.")
    st.markdown("#### Usuarios por situación de deuda")
    a,b,c,d = st.columns(4)
    a.metric("Al día",fmt(table.financieros_al_dia.sum()))
    b.metric("En plan",fmt(table.financieros_plan_pago.sum()),help="Requiere una marca explícita de plan de pago en la fuente.")
    c.metric("Recuperable",fmt(table.financieros_recuperables.sum()),help="Deuda vencida de 1 a 90 días.")
    d.metric("Moroso",fmt(table.financieros_morosos.sum()),help="Deuda vencida de más de 90 y hasta 270 días.")
    a,b,c = st.columns(3)
    a.metric("Crónico",fmt(table.financieros_cronicos.sum()),help="Más de 270 días y con servicio.")
    b.metric("Difícil recupero",fmt(difficult),help="Más de 270 días, cortado o suspendido.")
    c.metric("Sin datos",fmt(table.financieros_sin_datos.sum()),help="No hay información de deuda suficiente para clasificar.")

    st.markdown("### Consumo, acceso y situación de deuda, barrio por barrio")
    st.caption("Una fila por barrio: los tres paneles van de 0 a 100%. A la izquierda, tipos de consumo entre usuarios registrados; en el centro, acceso al servicio sobre familias estimadas; y a la derecha, situación de deuda entre usuarios registrados. Las etiquetas dentro de las barras muestran porcentajes; al final de cada fila figura el total de Usuarios EdERSA del barrio.")
    order = st.radio("Ordenar barrios por",["Casos a revisar","Usuarios con deuda","% de usuarios con servicio","Viviendas sin servicio estimadas","Usuarios registrados"],horizontal=True,key="barrio_ranking",help="Usuarios registrados = Usua_ID únicos del padrón vinculados al barrio, tengan o no consumo o deuda. El porcentaje con servicio compara esos usuarios con las viviendas estimadas del barrio y se limita a 100%.")
    direction = st.radio("Sentido del orden",["Mayor a menor","Menor a mayor"],horizontal=True,key="barrio_ranking_direction")
    sort_column = {"Casos a revisar":"posibles_irregulares","Usuarios con deuda":"usuarios_con_deuda","% de usuarios con servicio":"cobertura_servicio_pct","Viviendas sin servicio estimadas":"sin_medidor_estimado","Usuarios registrados":"usuarios_registrados"}[order]
    ascending = direction == "Menor a mayor"
    ordered = table.sort_values([sort_column,"renabap"],ascending=[ascending,True],na_position="last")
    visible = ordered.iloc[::-1]
    if visible.empty:
        st.info("No hay barrios para comparar.")
    else:
        fig = neighborhood_comparison_chart(visible)
        chart_height, viewport_height = neighborhood_chart_dimensions(len(visible))
        if len(visible) > NEIGHBORHOOD_CHART_VISIBLE_ROWS:
            with st.container(height=viewport_height,border=False):
                plot(fig,NEIGHBORHOOD_CHART_KEY,chart_height,on_select=select_neighborhood_from_chart,selection_mode="points")
        else:
            plot(fig,NEIGHBORHOOD_CHART_KEY,chart_height,on_select=select_neighborhood_from_chart,selection_mode="points")
        st.caption(f"El gráfico incluye los {fmt(len(visible))} barrios de la selección. Cuando hay más de 30, recorré las filas con la barra vertical. Cada usuario aparece una sola vez dentro del panel de consumo y una sola vez dentro del panel financiero. En rojo se muestran los usuarios con mediana histórica mayor a 1.000, calculada sobre sus consumos ≥100. ‘Sin registros de consumo’ significa que existe en el padrón pero no tiene consumo en todo el historial.")
    st.caption("Familias estimadas: se usa ‘Viviendas Estimadas’ como aproximación, con un usuario por vivienda. Sin servicio estimado = máximo(viviendas estimadas − usuarios registrados, 0). Si el padrón supera la estimación, la cobertura se muestra en 100% y se conserva la cantidad real de usuarios. Sin estimación válida no se dibuja la barra de acceso. No es una verificación territorial del servicio.")

    st.markdown("### Ficha del barrio")
    names = table.set_index("renabap").etiqueta.to_dict()
    options = table.renabap.tolist()
    if NEIGHBORHOOD_DETAIL_KEY in st.session_state and st.session_state[NEIGHBORHOOD_DETAIL_KEY] not in options:
        st.session_state[NEIGHBORHOOD_DETAIL_KEY] = None
    chosen = st.selectbox("Barrio",options,index=None,placeholder="Seleccioná un barrio o tocá una barra del gráfico",format_func=lambda value:names[value],key=NEIGHBORHOOD_DETAIL_KEY)
    if chosen is None:
        st.info("No hay un barrio seleccionado. Elegí uno en la lista o tocá su fila en el gráfico para abrir la ficha.")
    else:
        row = table.loc[table.renabap.eq(chosen)].iloc[0]
        a,b,c,d = st.columns(4)
        a.metric("Consumidores con registro · último período",fmt(row.consumidores_con_registro))
        b.metric("Usuarios críticos · mediana >1.000",fmt(row.usuarios_criticos),help="Mediana histórica por usuario calculada con sus consumos ≥100.")
        c.metric("Consumo bajo persistente",fmt(row.bajo_persistente))
        d.metric("Sin registros en todo el historial",fmt(row.sin_historial))
        a,b,c = st.columns(3)
        a.metric("Mediana de consumo · ≥100",fmt(row.mediana_consumo,2))
        b.metric("Incidencia de casos a revisar",fmt(row.incidencia_pct,2)+"%" if pd.notna(row.incidencia_pct) else "Sin base")
        c.metric("Brecha sin medidor · estimada",fmt(row.sin_medidor_estimado))
        st.caption(f"{fmt(row.usuarios_registrados)} usuarios registrados · {fmt(row.viviendas_estimadas)} viviendas estimadas · {fmt(row.usuarios_estadistica)} usuarios incluidos en la mediana · Tipo PASE: {row.tipo_pase}.")

        st.markdown("#### Deuda y estado del suministro")
        a,b,c,d = st.columns(4)
        a.metric("Con deuda vencida",fmt(row.usuarios_con_deuda),help="Usuarios en plan de pago o clasificados como Recuperable, Moroso, Crónico o Difícil recupero.")
        b.metric("Incidencia",fmt(row.incidencia_deuda_pct,2)+"%" if pd.notna(row.incidencia_deuda_pct) else "Sin base",help="Porcentaje de usuarios con deuda sobre todos los usuarios registrados en este barrio.")
        c.metric("Media +60",fmt(row.deuda_media_60_mas,2),help="Importe vencido promedio por usuario del barrio con saldo positivo de 60 días o más. No incluye deuda reciente ni Subtotal I.")
        d.metric("Difícil recupero",fmt(row.financieros_dificiles),help="Más de 270 días de deuda y suministro cortado o suspendido.")
        a,b = st.columns(2)
        a.metric("Conectados con deuda",fmt(row.deudores_conectados),help="Usuarios con deuda cuyo estado de suministro es CONE (Conectado).")
        b.metric("Otro estado con deuda",fmt(row.deudores_otro_suministro),help="Usuarios con deuda cuyo suministro no está Conectado. Engloba Aviso de corte (AVIS), Suspendido (SUSP), Corte (CORT) y cualquier otro código no definido.")
        st.markdown("##### Usuarios por situación de deuda")
        a,b,c,d = st.columns(4)
        a.metric("Al día",fmt(row.financieros_al_dia))
        b.metric("En plan",fmt(row.financieros_plan_pago))
        c.metric("Recuperable",fmt(row.financieros_recuperables))
        d.metric("Moroso",fmt(row.financieros_morosos))
        a,b,c = st.columns(3)
        a.metric("Crónico",fmt(row.financieros_cronicos))
        b.metric("Difícil recupero",fmt(row.financieros_dificiles))
        c.metric("Sin datos",fmt(row.financieros_sin_datos))

    labels = {"renabap":"RENABAP","barrio":"Barrio","localidad":"Localidad","tipo_pase":"Tipo PASE","periodo_consumido":"Período consumido de referencia","viviendas_estimadas":"Viviendas estimadas · fuente","usuarios_registrados":"Usuarios registrados","usuarios_con_deuda":"Usuarios con deuda vencida","financieros_al_dia":"Al día · usuarios","financieros_plan_pago":"En plan de pago · usuarios","financieros_recuperables":"Recuperable · usuarios","financieros_morosos":"Moroso · usuarios","financieros_cronicos":"Crónico · usuarios","financieros_dificiles":"Difícil recupero · usuarios","financieros_sin_datos":"Sin datos · usuarios","incidencia_deuda_pct":"Deuda · % de usuarios registrados","deuda_media_60_mas":"Media de importe vencido +60 días","deudores_conectados":"Conectados con deuda","deudores_otro_suministro":"Otro estado con deuda","consumidores_con_registro":"Usuarios con registro · último período","usuarios_estadistica":"Usuarios con consumo ≥100 · último período","mediana_consumo":"Mediana de consumo · ≥100","usuarios_criticos":"Usuarios críticos · mediana histórica >1.000","bajo_persistente":"Consumo <100 persistente · usuarios","sin_historial":"Sin registros en todo el historial · usuarios","posibles_irregulares":"Casos a revisar · usuarios","incidencia_pct":"Incidencia · % de usuarios registrados","sin_medidor_estimado":"Sin medidor · brecha estimada","brecha_sin_medidor_pct":"Brecha · % de viviendas estimadas","cobertura_servicio_pct":"Servicio registrado · % de viviendas estimadas","sin_dato_ultimo_con_historia":"Sin dato último período · con historial","usuarios_sobre_estimacion":"Usuarios por encima de viviendas estimadas"}
    export = neighborhood_export_table(ordered,labels)
    st.markdown("### Tabla completa de barrios")
    st.caption(f"Se muestran los {fmt(len(export))} barrios de la selección. La descarga contiene estas mismas {fmt(len(export))} filas.")
    table_height = min(38 + 35 * (len(export) + 1), 600)
    display_export = export.copy()
    display_export["Media de importe vencido +60 días"] = display_export["Media de importe vencido +60 días"].map(lambda value: f"$ {fmt(value, 2)}" if pd.notna(value) else "—")
    st.dataframe(display_export,hide_index=True,width="stretch",height=table_height,column_config={"Incidencia · % de usuarios registrados":st.column_config.ProgressColumn(format="%.2f%%",min_value=0,max_value=100),"Deuda · % de usuarios registrados":st.column_config.ProgressColumn(format="%.2f%%",min_value=0,max_value=100),"Brecha · % de viviendas estimadas":st.column_config.ProgressColumn(format="%.2f%%",min_value=0,max_value=100),"Servicio registrado · % de viviendas estimadas":st.column_config.ProgressColumn(format="%.2f%%",min_value=0,max_value=100),"Mediana de consumo · ≥100":st.column_config.NumberColumn(format="%.2f"),"Media de importe vencido +60 días":st.column_config.TextColumn()})
    st.download_button("Descargar indicadores por barrio · Excel",xlsx_bytes(export),"edersa_indicadores_barrios.xlsx","application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    cases = scoped.loc[scoped.posible_irregularidad].copy()
    with st.expander("Ver usuarios que cumplen el criterio de revisión"):
        st.dataframe(cases,hide_index=True,width="stretch")
        st.download_button("Descargar usuarios a revisar · Excel",xlsx_bytes(cases),"edersa_usuarios_barrios_revisar.xlsx","application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    with st.expander("Cómo se calcula cada indicador"):
        st.markdown("""
        - **Usuarios registrados:** identificadores Usua_ID distintos en el padrón. No equivale necesariamente a familias o viviendas.
        - **Consumo bajo persistente:** menos de 100 en al menos dos bimestres consecutivos, terminando en el último período disponible. Son cuatro meses; un período faltante corta la secuencia.
        - **Sin consumo:** sin registros válidos en todo el historial disponible. Tener historial y no tener dato en el último período se informa aparte.
        - **Casos a revisar:** unión sin duplicados de bajo consumo persistente y ausencia de historial. Es el criterio solicitado para identificar posibles ‘colgados’, no una constatación de conexión irregular.
        - **Usuarios críticos:** usuarios cuya mediana histórica individual es mayor a 1.000, calculada solo con sus consumos ≥100. En el gráfico se muestran en rojo y se priorizan como una categoría exclusiva, para que cada usuario se cuente una sola vez.
        - **Usuarios con deuda vencida:** usuarios en plan de pago o clasificados como Recuperable, Moroso, Crónico o Difícil recupero. Al día significa que figura en la fuente sin deuda vencida; Sin datos significa que no hay información suficiente.
        - **Media +60:** promedio del importe vencido únicamente entre usuarios con saldo positivo de 60 días o más. Suma los tramos 60-90, 90-120, 120-270 y +270; no incluye deuda reciente ni Subtotal I.
        - **Estado del suministro con deuda:** CONE se muestra como Conectados con deuda. Otro estado con deuda engloba AVIS, SUSP, CORT y cualquier código no definido.
        - **Sin medidor estimado:** máximo(viviendas estimadas − usuarios registrados, 0), barrio por barrio. Los datos no permiten contar medidores ausentes de forma directa.
        - **Mediana:** consumo del último bimestre entre usuarios con valor ≥100. Los valores bajos se usan para las incidencias, pero no para la mediana.
        """)
    unknown = (~dataset.users.renabap.isin(dataset.neighborhoods.renabap)).sum()
    st.caption(f"Usuarios sin barrio vinculado en el padrón completo: {fmt(unknown)}. No se distribuyen entre barrios por suposición. Los indicadores se refieren al último bimestre disponible, no a una verificación territorial actual.")
