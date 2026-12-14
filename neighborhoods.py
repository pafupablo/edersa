"""Indicadores barriales: usuarios observados y brechas estimadas por separado."""
import html
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st
from model import MIN_CONSUMPTION, label_period

CRITICAL_MEDIAN = 1000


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
        has_debt = bool(getattr(user, "tiene_deuda", debt_available))
        debt_status = getattr(user, "estado_deuda", "Deuda reciente" if debt_available else "Sin deuda")
        supply_status = getattr(user, "estado_suministro", "Sin información")
        known_supply_statuses = {"Conectado", "Aviso de corte", "Suspendido", "Corte"}
        records.append({"usuario_id": user.usuario_id, "nis": user.nis, "renabap": user.renabap, "barrio": user.barrio, "localidad": user.localidad, "consumo_ultimo": latest, "mediana_consumo_usuario": user_median, "usuario_critico": critical, "meses_bajos_consecutivos": consecutive * 2, "sin_historial": no_history, "bajo_persistente": persistent, "posible_irregularidad": no_history or persistent, "grafico_consumo_valido": chart_latest_eligible, "grafico_bajo_persistente": chart_persistent, "grafico_sin_historial": chart_no_history, "grafico_otros": chart_other, "estado": status, "deuda_fuente_disponible": debt_available, "deuda_60_mas": debt_amount, "estado_deuda": debt_status, "tiene_deuda": has_debt, "deuda_positiva": max(debt_amount, 0.0) if has_debt else 0.0, "deuda_mayor_60": has_debt and debt_amount > 0, "deuda_incobrable": debt_status == "Incobrable +270", "deuda_vencida": debt_status == "Deuda vencida", "deuda_reciente": debt_status == "Deuda reciente", "estado_suministro": supply_status, "deudor_conectado": has_debt and supply_status == "Conectado", "deudor_aviso_corte": has_debt and supply_status == "Aviso de corte", "deudor_suspendido": has_debt and supply_status == "Suspendido", "deudor_corte": has_debt and supply_status == "Corte", "deudor_otro_estado": has_debt and supply_status not in known_supply_statuses})
    detail = pd.DataFrame(records, columns=["usuario_id","nis","renabap","barrio","localidad","consumo_ultimo","mediana_consumo_usuario","usuario_critico","meses_bajos_consecutivos","sin_historial","bajo_persistente","posible_irregularidad","grafico_consumo_valido","grafico_bajo_persistente","grafico_sin_historial","grafico_otros","estado","deuda_fuente_disponible","deuda_60_mas","estado_deuda","tiene_deuda","deuda_positiva","deuda_mayor_60","deuda_incobrable","deuda_vencida","deuda_reciente","estado_suministro","deudor_conectado","deudor_aviso_corte","deudor_suspendido","deudor_corte","deudor_otro_estado"])
    table = neighborhoods.copy()
    table["etiqueta"] = table.barrio + " · " + table.localidad + " · " + table.renabap
    aggregation = detail.groupby("renabap").agg(
        usuarios_registrados=("usuario_id","nunique"), sin_historial=("sin_historial","sum"),
        bajo_persistente=("bajo_persistente","sum"), posibles_irregulares=("posible_irregularidad","sum"),
        usuarios_criticos=("usuario_critico","sum"), usuarios_estadistica_grafico=("grafico_consumo_valido","sum"),
        bajo_persistente_grafico=("grafico_bajo_persistente","sum"), sin_historial_grafico=("grafico_sin_historial","sum"),
        otros_registrados_grafico=("grafico_otros","sum"), usuarios_con_dato_deuda=("usuario_id","nunique"),
        usuarios_con_deuda=("tiene_deuda","sum"), usuarios_deuda_60_mas=("deuda_mayor_60","sum"),
        deuda_total=("deuda_positiva","sum"), deudas_incobrables=("deuda_incobrable","sum"),
        deudas_vencidas=("deuda_vencida","sum"), deudas_recientes=("deuda_reciente","sum"),
        deudores_conectados=("deudor_conectado","sum"), deudores_aviso_corte=("deudor_aviso_corte","sum"),
        deudores_suspendidos=("deudor_suspendido","sum"), deudores_corte=("deudor_corte","sum"),
        deudores_otro_estado=("deudor_otro_estado","sum"))
    table = table.merge(aggregation,on="renabap",how="left",validate="one_to_one")
    for column in ("usuarios_registrados","sin_historial","bajo_persistente","posibles_irregulares","usuarios_criticos","usuarios_estadistica_grafico","bajo_persistente_grafico","sin_historial_grafico","otros_registrados_grafico","usuarios_con_dato_deuda","usuarios_con_deuda","usuarios_deuda_60_mas","deudas_incobrables","deudas_vencidas","deudas_recientes","deudores_conectados","deudores_aviso_corte","deudores_suspendidos","deudores_corte","deudores_otro_estado"):
        table[column] = table[column].fillna(0).astype(int)
    table["deuda_total"] = table.deuda_total.fillna(0.0)
    table["deuda_media_60_mas"] = table.deuda_total / table.usuarios_deuda_60_mas.replace(0,float("nan"))
    table["usuarios_sin_deuda"] = table.usuarios_registrados - table.usuarios_con_deuda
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
    fig.update_layout(template="plotly_white",height=height,margin=dict(l=8,r=100,t=200,b=40),font=dict(color="#36506B",size=11),paper_bgcolor="white",plot_bgcolor="white",legend=dict(orientation="h",y=1.16,yanchor="bottom",x=0,font=dict(size=10)),legend_title_text="",separators=",.")
    return st.plotly_chart(fig,key=key,width="stretch",config={"displaylogo":False},on_select=on_select,selection_mode=selection_mode)


def neighborhood_comparison_chart(visible):
    """Shared barrio rows across consumption, service and financial panels."""
    visible = visible.copy()
    visible["etiqueta"] = [f"{html.escape(str(row.barrio))} ({html.escape(str(row.renabap))})<br>{html.escape(str(row.localidad))}" for row in visible.itertuples()]
    fig = make_subplots(rows=1,cols=3,shared_yaxes=True,horizontal_spacing=.06,
                        subplot_titles=("Tipo de consumo", "Acceso al servicio", "Estado financiero"))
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
        ("usuarios_sin_deuda","Sin deuda","#B7D5AE"),
        ("deudas_recientes","Deuda reciente","#FFC600"),
        ("deudas_vencidas","Deuda vencida +60","#E98524"),
        ("deudas_incobrables","Incobrable +270","#A51E35"),
    ]
    for column,label,color in financial_categories:
        shares = visible[column] / visible.usuarios_registrados.replace(0,float("nan")) * 100
        fig.add_trace(go.Bar(y=visible.etiqueta,x=shares,name=label,
            orientation="h",marker_color=color,legendgroup="deuda",text=shares.where(shares.gt(0),""),texttemplate="%{text:.1f}%",textposition="inside",
            customdata=list(zip(visible.renabap,visible[column],visible.usuarios_registrados)),hovertemplate=f"%{{y}}<br>{label}: %{{customdata[1]:,.0f}} usuarios<br>%{{x:,.2f}}% de %{{customdata[2]:,.0f}} registrados<extra></extra>"),row=1,col=3)
    for row in visible.itertuples():
        fig.add_annotation(x=1.04,xref="x3 domain",y=row.etiqueta,yref="y3",text=fmt(row.usuarios_registrados),showarrow=False,xanchor="left",font=dict(size=11,color="#30598F"))
    fig.add_annotation(x=1.04,xref="x3 domain",y=1.04,yref="paper",text="Usuarios<br>EdERSA",showarrow=False,xanchor="left",yanchor="bottom",font=dict(size=11,color="#30598F"))
    fig.update_layout(barmode="stack",bargap=.28)
    fig.update_xaxes(title_text="Usuarios (%)",range=[0,100],ticksuffix="%",row=1,col=1)
    fig.update_xaxes(title_text="Cobertura estimada (%)",range=[0,100],ticksuffix="%",row=1,col=2)
    fig.update_xaxes(title_text="Usuarios (%)",range=[0,100],ticksuffix="%",row=1,col=3)
    fig.update_yaxes(categoryorder="array",categoryarray=visible.etiqueta.tolist())
    return fig


def neighborhood_export_table(ordered, labels):
    """Build the complete barrio table, without applying the chart page slice."""
    return ordered.loc[:, list(labels)].rename(columns=labels).reset_index(drop=True)


def render_neighborhoods(dataset, selected_neighborhoods, csv_bytes):
    table, detail, reference = neighborhood_indicators(dataset.users,dataset.consumption,selected_neighborhoods)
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
    uncollectible = int(table.deudas_incobrables.sum())
    a,b,c,d = st.columns(4)
    a.metric("Con deuda",fmt(debtors),help="Cantidad de usuarios clasificados con Deuda reciente, Deuda vencida o Incobrable +270. Incluye a quienes tienen comprobantes adeudados aunque todavía no registren saldo mayor a 60 días.")
    b.metric("Incidencia",fmt(debtors / registered * 100 if registered else float("nan"),2)+"%" if registered else "Sin base",help="Porcentaje de usuarios con deuda sobre el total de usuarios registrados en los barrios seleccionados.")
    c.metric("Media +60",fmt(debt_mean,2),help="Importe vencido promedio por usuario con saldo positivo de 60 días o más. Se suman los saldos positivos de 60-90, 90-120, 120-270 y +270 días y se dividen por la cantidad de usuarios con deuda +60. No incluye deuda reciente ni Subtotal I.")
    d.metric("Incobrable +270",fmt(uncollectible),help="Cantidad de usuarios con saldo positivo en el tramo de más de 270 días. Estos usuarios se clasifican como Incobrable +270 aunque también tengan deuda en tramos anteriores.")
    st.caption("Estado de deuda: Incobrable +270 cuando existe saldo positivo en ese tramo; Deuda vencida cuando existe saldo positivo de más de 60 días; Deuda reciente para los demás usuarios con deuda o comprobantes adeudados; Sin deuda cuando no se registra ninguno de esos conceptos.")
    a,b = st.columns(2)
    connected_debtors = int(table.deudores_conectados.sum())
    a.metric("Conectados con deuda",fmt(connected_debtors),help="Usuarios con deuda cuyo estado de suministro es CONE (Conectado).")
    b.metric("Otro estado con deuda",fmt(debtors-connected_debtors),help="Usuarios con deuda cuyo suministro no está Conectado. Engloba Aviso de corte (AVIS), Suspendido (SUSP), Corte (CORT) y cualquier otro código no definido.")
    st.markdown("#### Usuarios por estado financiero")
    a,b,c,d = st.columns(4)
    a.metric("Sin deuda",fmt(table.usuarios_sin_deuda.sum()),help="Usuarios que no registran deuda en los tramos analizados ni comprobantes adeudados.")
    b.metric("Reciente",fmt(table.deudas_recientes.sum()),help="Usuarios con deuda de hasta 60 días o con comprobantes adeudados, sin saldo positivo mayor a 60 días.")
    c.metric("Vencida +60",fmt(table.deudas_vencidas.sum()),help="Usuarios con saldo positivo de más de 60 días, siempre que no tengan saldo en el tramo de más de 270 días.")
    d.metric("Incobrable +270",fmt(uncollectible),help="Usuarios con saldo positivo en el tramo de más de 270 días. Es la categoría de mayor prioridad.")

    st.markdown("### Consumo, acceso y estado financiero, barrio por barrio")
    st.caption("Una fila por barrio: los tres paneles van de 0 a 100%. A la izquierda, tipos de consumo entre usuarios registrados; en el centro, acceso al servicio sobre familias estimadas; y a la derecha, estado financiero entre usuarios registrados. Las etiquetas dentro de las barras muestran porcentajes; al final de cada fila figura el total de Usuarios EdERSA del barrio.")
    order = st.radio("Ordenar barrios por",["Casos a revisar","Usuarios con deuda","% de usuarios con servicio","Viviendas sin servicio estimadas","Usuarios registrados"],horizontal=True,key="barrio_ranking",help="Usuarios registrados = Usua_ID únicos del padrón vinculados al barrio, tengan o no consumo o deuda. El porcentaje con servicio compara esos usuarios con las viviendas estimadas del barrio y se limita a 100%.")
    direction = st.radio("Sentido del orden",["Mayor a menor","Menor a mayor"],horizontal=True,key="barrio_ranking_direction")
    sort_column = {"Casos a revisar":"posibles_irregulares","Usuarios con deuda":"usuarios_con_deuda","% de usuarios con servicio":"cobertura_servicio_pct","Viviendas sin servicio estimadas":"sin_medidor_estimado","Usuarios registrados":"usuarios_registrados"}[order]
    ascending = direction == "Menor a mayor"
    ordered = table.sort_values([sort_column,"renabap"],ascending=[ascending,True],na_position="last")
    page_size = 15
    signature = (sort_column,ascending,tuple(ordered.renabap))
    if st.session_state.get("barrio_chart_selection") != signature:
        st.session_state.barrio_chart_selection = signature
        st.session_state.barrio_chart_page = 0
    total_pages = max(1,(len(ordered)+page_size-1)//page_size)
    page = min(st.session_state.get("barrio_chart_page",0),total_pages-1)
    st.session_state.barrio_chart_page = page
    def move_page(step):
        st.session_state.barrio_chart_page = max(0,min(total_pages-1,st.session_state.barrio_chart_page+step))
    first,previous,status,following,last = st.columns([1,1,2,1,1])
    first.button("⇤ Primero",key="barrio_chart_first",disabled=page==0,on_click=move_page,args=(-total_pages,),width="stretch")
    previous.button("← Anterior",key="barrio_chart_previous",disabled=page==0,on_click=move_page,args=(-1,),width="stretch")
    start = page*page_size
    stop = min(start+page_size,len(ordered))
    status.markdown(f"<div style='text-align:center;padding:7px 0;color:#30598F'>Barrios <b>{start+1}–{stop}</b> de <b>{len(ordered)}</b> · Página {page+1}/{total_pages}</div>",unsafe_allow_html=True)
    following.button("Siguiente →",key="barrio_chart_next",disabled=page==total_pages-1,on_click=move_page,args=(1,),width="stretch")
    last.button("Último ⇥",key="barrio_chart_last",disabled=page==total_pages-1,on_click=move_page,args=(total_pages,),width="stretch")
    visible = ordered.iloc[start:stop].iloc[::-1]
    if visible.empty:
        st.info("No hay barrios para comparar.")
    else:
        fig = neighborhood_comparison_chart(visible)
        plot(fig,NEIGHBORHOOD_CHART_KEY,max(560,len(visible)*48+300),on_select=select_neighborhood_from_chart,selection_mode="points")
        st.caption("Recorré todos los barrios con las flechas, de a 15 y en el mismo orden en los tres paneles. Cada usuario aparece una sola vez dentro del panel de consumo y una sola vez dentro del panel financiero. En rojo se muestran los usuarios con mediana histórica mayor a 1.000, calculada sobre sus consumos ≥100. ‘Sin registros de consumo’ significa que existe en el padrón pero no tiene consumo en todo el historial.")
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
        a.metric("Con deuda",fmt(row.usuarios_con_deuda),help="Cantidad de usuarios del barrio clasificados con Deuda reciente, Deuda vencida o Incobrable +270.")
        b.metric("Incidencia",fmt(row.incidencia_deuda_pct,2)+"%" if pd.notna(row.incidencia_deuda_pct) else "Sin base",help="Porcentaje de usuarios con deuda sobre todos los usuarios registrados en este barrio.")
        c.metric("Media +60",fmt(row.deuda_media_60_mas,2),help="Importe vencido promedio por usuario del barrio con saldo positivo de 60 días o más. No incluye deuda reciente ni Subtotal I.")
        d.metric("Incobrable +270",fmt(row.deudas_incobrables),help="Cantidad de usuarios del barrio con saldo positivo en el tramo de más de 270 días.")
        a,b = st.columns(2)
        a.metric("Conectados con deuda",fmt(row.deudores_conectados),help="Usuarios con deuda cuyo estado de suministro es CONE (Conectado).")
        b.metric("Otro estado con deuda",fmt(row.deudores_otro_suministro),help="Usuarios con deuda cuyo suministro no está Conectado. Engloba Aviso de corte (AVIS), Suspendido (SUSP), Corte (CORT) y cualquier otro código no definido.")
        st.markdown("##### Usuarios por estado financiero")
        a,b,c,d = st.columns(4)
        a.metric("Sin deuda",fmt(row.usuarios_sin_deuda),help="Usuarios del barrio sin deuda registrada ni comprobantes adeudados.")
        b.metric("Reciente",fmt(row.deudas_recientes),help="Usuarios con deuda de hasta 60 días o con comprobantes adeudados, sin saldo positivo mayor a 60 días.")
        c.metric("Vencida +60",fmt(row.deudas_vencidas),help="Usuarios con saldo positivo mayor a 60 días, sin saldo en el tramo de más de 270 días.")
        d.metric("Incobrable +270",fmt(row.deudas_incobrables),help="Usuarios con saldo positivo en el tramo de más de 270 días.")

    labels = {"renabap":"RENABAP","barrio":"Barrio","localidad":"Localidad","tipo_pase":"Tipo PASE","periodo_consumido":"Período consumido de referencia","viviendas_estimadas":"Viviendas estimadas · fuente","usuarios_registrados":"Usuarios registrados","usuarios_con_deuda":"Usuarios con deuda","usuarios_sin_deuda":"Sin deuda · usuarios","incidencia_deuda_pct":"Deuda · % de usuarios registrados","deuda_media_60_mas":"Media de importe vencido +60 días","deudas_incobrables":"Incobrable +270 · usuarios","deudas_vencidas":"Deuda vencida · usuarios","deudas_recientes":"Deuda reciente · usuarios","deudores_conectados":"Conectados con deuda","deudores_otro_suministro":"Otro estado con deuda","consumidores_con_registro":"Usuarios con registro · último período","usuarios_estadistica":"Usuarios con consumo ≥100 · último período","mediana_consumo":"Mediana de consumo · ≥100","usuarios_criticos":"Usuarios críticos · mediana histórica >1.000","bajo_persistente":"Consumo <100 persistente · usuarios","sin_historial":"Sin registros en todo el historial · usuarios","posibles_irregulares":"Casos a revisar · usuarios","incidencia_pct":"Incidencia · % de usuarios registrados","sin_medidor_estimado":"Sin medidor · brecha estimada","brecha_sin_medidor_pct":"Brecha · % de viviendas estimadas","cobertura_servicio_pct":"Servicio registrado · % de viviendas estimadas","sin_dato_ultimo_con_historia":"Sin dato último período · con historial","usuarios_sobre_estimacion":"Usuarios por encima de viviendas estimadas"}
    export = neighborhood_export_table(ordered,labels)
    st.markdown("### Tabla completa de barrios")
    st.caption(f"Se muestran los {fmt(len(export))} barrios de la selección, no solo los 15 de la página actual del gráfico. La descarga contiene estas mismas {fmt(len(export))} filas.")
    table_height = 38 + 35 * (len(export) + 1)
    st.dataframe(export,hide_index=True,width="stretch",height=table_height,column_config={"Incidencia · % de usuarios registrados":st.column_config.ProgressColumn(format="%.2f%%",min_value=0,max_value=100),"Deuda · % de usuarios registrados":st.column_config.ProgressColumn(format="%.2f%%",min_value=0,max_value=100),"Brecha · % de viviendas estimadas":st.column_config.ProgressColumn(format="%.2f%%",min_value=0,max_value=100),"Servicio registrado · % de viviendas estimadas":st.column_config.ProgressColumn(format="%.2f%%",min_value=0,max_value=100),"Mediana de consumo · ≥100":st.column_config.NumberColumn(format="%.2f"),"Media de importe vencido +60 días":st.column_config.NumberColumn(format="%.2f")})
    st.download_button("Descargar indicadores por barrio · CSV",csv_bytes(export),"edersa_indicadores_barrios.csv","text/csv")
    cases = scoped.loc[scoped.posible_irregularidad].copy()
    with st.expander("Ver usuarios que cumplen el criterio de revisión"):
        st.dataframe(cases,hide_index=True,width="stretch")
        st.download_button("Descargar usuarios a revisar · CSV",csv_bytes(cases),"edersa_usuarios_barrios_revisar.csv","text/csv")
    with st.expander("Cómo se calcula cada indicador"):
        st.markdown("""
        - **Usuarios registrados:** identificadores Usua_ID distintos en el padrón. No equivale necesariamente a familias o viviendas.
        - **Consumo bajo persistente:** menos de 100 en al menos dos bimestres consecutivos, terminando en el último período disponible. Son cuatro meses; un período faltante corta la secuencia.
        - **Sin consumo:** sin registros válidos en todo el historial disponible. Tener historial y no tener dato en el último período se informa aparte.
        - **Casos a revisar:** unión sin duplicados de bajo consumo persistente y ausencia de historial. Es el criterio solicitado para identificar posibles ‘colgados’, no una constatación de conexión irregular.
        - **Usuarios críticos:** usuarios cuya mediana histórica individual es mayor a 1.000, calculada solo con sus consumos ≥100. En el gráfico se muestran en rojo y se priorizan como una categoría exclusiva, para que cada usuario se cuente una sola vez.
        - **Usuarios con deuda:** usuarios clasificados con Deuda reciente, Deuda vencida o Incobrable +270. Quienes no registran deuda ni comprobantes adeudados se clasifican como Sin deuda. La incidencia usa como base todos los usuarios registrados.
        - **Media +60:** promedio del importe vencido únicamente entre usuarios con saldo positivo de 60 días o más. Suma los tramos 60-90, 90-120, 120-270 y +270; no incluye deuda reciente ni Subtotal I.
        - **Estado del suministro con deuda:** CONE se muestra como Conectados con deuda. Otro estado con deuda engloba AVIS, SUSP, CORT y cualquier código no definido.
        - **Sin medidor estimado:** máximo(viviendas estimadas − usuarios registrados, 0), barrio por barrio. Los datos no permiten contar medidores ausentes de forma directa.
        - **Mediana:** consumo del último bimestre entre usuarios con valor ≥100. Los valores bajos se usan para las incidencias, pero no para la mediana.
        """)
    unknown = (~dataset.users.renabap.isin(dataset.neighborhoods.renabap)).sum()
    st.caption(f"Usuarios sin barrio vinculado en el padrón completo: {fmt(unknown)}. No se distribuyen entre barrios por suposición. Los indicadores se refieren al último bimestre disponible, no a una verificación territorial actual.")
