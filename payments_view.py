"""Vista bimestral de pagos, facturación y comparación territorial."""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st


COLORS = ["#30598F", "#EBAE00", "#008DB8", "#6E86AF", "#B27D00", "#8ABBD6"]


def fmt(value, decimals=0):
    if pd.isna(value):
        return "—"
    return f"{value:,.{decimals}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def money(value):
    value = float(value or 0)
    absolute = abs(value)
    if absolute >= 1_000_000_000:
        return f"$ {fmt(value / 1_000_000_000, 2)} mil M"
    if absolute >= 1_000_000:
        return f"$ {fmt(value / 1_000_000, 1)} M"
    if absolute >= 1_000:
        return f"$ {fmt(value / 1_000, 1)} mil"
    return f"$ {fmt(value, 0)}"


def month_label(value):
    months = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
    value = pd.Timestamp(value)
    return f"{months[value.month - 1]}-{str(value.year)[-2:]}"


def bimonth_start(value):
    value = pd.Timestamp(value)
    start_month = ((value.month - 1) // 2) * 2 + 1
    return pd.Timestamp(value.year, start_month, 1)


def bimonth_starts(values):
    """Calcula bimestres en bloque; evita mapear fila por fila cientos de miles de fechas."""
    dates = pd.to_datetime(values)
    months = dates.dt.month
    return pd.to_datetime({"year": dates.dt.year, "month": ((months - 1) // 2) * 2 + 1, "day": 1})


def with_bimonths(frame):
    if "bimestre" in frame.columns:
        return frame
    result = frame.copy()
    result["bimestre"] = bimonth_starts(result["mes"])
    return result


def bimonth_label(value):
    value = bimonth_start(value)
    return f"{month_label(value)} / {month_label(value + pd.DateOffset(months=1))}"


def default_bimonth_window(bimonths):
    """Show the complete available payment history by default."""
    return bimonths[0], bimonths[-1]


def chart(fig, key, height=340):
    fig.update_layout(
        template="plotly_white",
        height=height,
        margin=dict(l=12, r=12, t=20, b=15),
        font=dict(family="Arial", color="#36506B"),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        colorway=COLORS,
        legend_title_text="",
        separators=",.",
    )
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(gridcolor="#E6EDF2")
    st.plotly_chart(fig, width="stretch", key=key, config={"displaylogo": False})


def payment_group_table(users, payments, group_column, bimonth):
    base = users[["usuario_id", group_column]].copy()
    base[group_column] = base[group_column].fillna("Sin información").astype(str)
    source = with_bimonths(payments)
    selected = source.loc[source.bimestre.eq(bimonth)].groupby("usuario_id", as_index=False).agg(
        facturacion=("facturacion", "sum"),
        facturacion_pagada=("facturacion_pagada", "sum"),
        importe_neto=("importe_neto", "sum"),
        importe_positivo=("importe_positivo", "sum"),
        recibos=("recibos", "sum"),
    )
    combined = base.merge(selected, on="usuario_id", how="left", validate="one_to_one")
    combined = combined.loc[combined.facturacion.fillna(0).gt(0)].copy()
    paid = combined.facturacion_pagada.fillna(0).clip(lower=0)
    combined["pago_total"] = paid.ge(combined.facturacion)
    combined["pago_parcial"] = paid.gt(0) & paid.lt(combined.facturacion)
    combined["sin_pago"] = paid.le(0)
    combined["con_pago"] = combined.pago_total | combined.pago_parcial
    grouped = combined.groupby(group_column, dropna=False).agg(
        usuarios_facturados=("usuario_id", "nunique"),
        usuarios_con_pago=("con_pago", "sum"),
        usuarios_pago_total=("pago_total", "sum"),
        usuarios_pago_parcial=("pago_parcial", "sum"),
        usuarios_sin_pago=("sin_pago", "sum"),
        facturacion=("facturacion", "sum"),
        facturacion_pagada=("facturacion_pagada", "sum"),
        importe_neto=("importe_neto", "sum"),
        importe_positivo=("importe_positivo", "sum"),
        recibos=("recibos", "sum"),
    )
    grouped["porcentaje_con_pago"] = grouped.usuarios_con_pago.div(grouped.usuarios_facturados.where(grouped.usuarios_facturados.gt(0))).mul(100)
    grouped["porcentaje_facturacion_pagada"] = grouped.facturacion_pagada.div(grouped.facturacion.where(grouped.facturacion.gt(0))).mul(100)
    return grouped.reset_index()


def render_payments(dataset, users, xlsx_bytes):
    payments = dataset.payments.loc[dataset.payments.usuario_id.isin(users.usuario_id)]
    if payments.empty:
        st.info("No hay pagos vinculados para los usuarios seleccionados.")
        return

    payments = with_bimonths(payments)
    bimonths = sorted(pd.Timestamp(value) for value in payments.bimestre.unique())
    default_start, default_end = default_bimonth_window(bimonths)
    if len(bimonths) > 1:
        start, end = st.select_slider(
            "Bimestres",
            options=bimonths,
            value=(default_start, default_end),
            format_func=bimonth_label,
            key="payment_bimonth_window",
        )
    else:
        start = end = bimonths[0]
        st.caption(f"Bimestre disponible: {bimonth_label(start)}")
    st.caption("Los bimestres se agrupan como ene–feb, mar–abr, may–jun, jul–ago, sep–oct y nov–dic.")
    selected = payments.loc[payments.bimestre.between(start, end)].copy()
    user_window = selected.groupby("usuario_id", as_index=False).agg(
        facturacion=("facturacion", "sum"),
        facturacion_pagada=("facturacion_pagada", "sum"),
    )
    billed_users = user_window.loc[user_window.facturacion.gt(0)]
    paying_users = billed_users.loc[billed_users.facturacion_pagada.gt(0), "usuario_id"].nunique()
    coverage = paying_users / len(billed_users) * 100 if len(billed_users) else float("nan")
    billed_amount = selected.facturacion.sum()
    billed_paid = selected.facturacion_pagada.sum()
    billing_paid_pct = billed_paid / billed_amount * 100 if billed_amount > 0 else float("nan")

    a, b, c = st.columns(3)
    a.metric("Usuarios con pago", fmt(paying_users), help="Usuarios seleccionados con al menos un importe positivo en el período.")
    b.metric("% usuarios que pagan", f"{fmt(coverage, 1)}%", help="Usuarios con algún importe aplicado sobre el total de usuarios con facturación positiva en los bimestres seleccionados.")
    c.metric("Facturación pagada", f"{fmt(billing_paid_pct, 1)}%", help="Importe aplicado a comprobantes sobre facturación positiva emitida en los bimestres seleccionados. El pago puede haberse realizado después de la emisión.")
    d, e, f = st.columns(3)
    d.metric("Importe neto", money(selected.importe_neto.sum()), help="Pagos positivos menos ajustes y créditos negativos imputados en los bimestres seleccionados.")
    e.metric("Recibos", fmt(selected.recibos.sum()), help="Cantidad de números de recibo distintos dentro de cada usuario y mes.")
    f.metric("Ajustes", money(selected.ajustes_negativos.sum()), help="Suma de imputaciones negativas. Se muestran separadas de los pagos positivos.")

    st.caption(
        f"{fmt(paying_users)} de {fmt(len(billed_users))} usuarios con facturación positiva registran algún pago aplicado entre {bimonth_label(start)} y {bimonth_label(end)}. "
        f"De {money(billed_amount)} facturados, {money(billed_paid)} figuran aplicados a esos comprobantes."
    )

    user_bimonthly = selected.groupby(["usuario_id", "bimestre"], as_index=False).agg(
        importe_neto=("importe_neto", "sum"),
        importe_positivo=("importe_positivo", "sum"),
        recibos=("recibos", "sum"),
    )
    bimonthly = user_bimonthly.groupby("bimestre", as_index=False).agg(
        importe_neto=("importe_neto", "sum"),
        recibos=("recibos", "sum"),
    )
    paying_bimonthly = user_bimonthly.loc[user_bimonthly.importe_positivo.gt(0)]
    users_by_bimonth = paying_bimonthly.groupby("bimestre").usuario_id.nunique()
    medians = paying_bimonthly.groupby("bimestre").importe_positivo.median()
    bimonthly["usuarios"] = bimonthly.bimestre.map(users_by_bimonth).fillna(0).astype(int)
    bimonthly["mediana_usuario"] = bimonthly.bimestre.map(medians)
    bimonthly["Bimestre"] = bimonthly.bimestre.map(bimonth_label)

    left, center, right = st.columns(3)
    with left:
        st.markdown("#### Importe neto bimestral")
        fig = px.bar(bimonthly, x="Bimestre", y="importe_neto", labels={"importe_neto": "Importe neto ($)"}, color_discrete_sequence=[COLORS[0]])
        fig.update_traces(hovertemplate="%{x}<br>$ %{y:,.0f}<extra></extra>")
        chart(fig, "payments_monthly_amount")
    with center:
        st.markdown("#### Usuarios con pago por bimestre")
        fig = px.line(bimonthly, x="Bimestre", y="usuarios", markers=True, labels={"usuarios": "Usuarios"}, color_discrete_sequence=[COLORS[1]])
        fig.update_traces(hovertemplate="%{x}<br>%{y:,.0f} usuarios<extra></extra>")
        chart(fig, "payments_monthly_users")
    with right:
        st.markdown("#### Pago mediano por usuario y bimestre")
        fig = px.line(bimonthly, x="Bimestre", y="mediana_usuario", markers=True, labels={"mediana_usuario": "Mediana ($)"}, color_discrete_sequence=[COLORS[2]])
        fig.update_traces(hovertemplate="%{x}<br>$ %{y:,.0f}<extra></extra>")
        chart(fig, "payments_monthly_median")

    st.markdown("#### Comparación entre grupos")
    dimensions = {
        "Barrio": "barrio_etiqueta",
        "Localidad": "localidad",
        "PASE": "tipo_pase",
        "Programa": "programa_grupo",
        "Departamento": "departamento",
        "Estado del suministro": "estado_suministro",
        "Situación de deuda": "estado_deuda",
    }
    control_a, control_b = st.columns([2, 1])
    with control_a:
        dimension = st.selectbox("Agrupar por", list(dimensions), key="payment_group_dimension")
    with control_b:
        comparison_bimonth = st.selectbox("Bimestre a comparar", bimonths, index=len(bimonths) - 1, format_func=bimonth_label, key="payment_comparison_bimonth")
    group_column = dimensions[dimension]
    table = payment_group_table(users, payments, group_column, comparison_bimonth)
    table = table.sort_values(["porcentaje_con_pago", "usuarios_facturados"], ascending=False)
    st.caption("Los porcentajes incluyen solo usuarios con facturación positiva en el bimestre. Pago total = 100% o más cubierto; pago parcial = más de 0% y menos de 100%; sin pago = ningún importe aplicado.")
    if table.empty:
        st.info("No hay usuarios con facturación positiva para esta selección y bimestre.")
        return

    plot = table.head(20).copy()
    long = plot.melt(
        id_vars=[group_column, "usuarios_facturados"],
        value_vars=["usuarios_pago_total", "usuarios_pago_parcial", "usuarios_sin_pago"],
        var_name="Estado",
        value_name="Cantidad",
    )
    long["Porcentaje"] = long.Cantidad.div(long.usuarios_facturados.where(long.usuarios_facturados.gt(0))).mul(100)
    long["Estado"] = long.Estado.map({"usuarios_pago_total": "Pago total", "usuarios_pago_parcial": "Pago parcial", "usuarios_sin_pago": "Sin pago"})
    fig = px.bar(
        long,
        y=group_column,
        x="Porcentaje",
        color="Estado",
        orientation="h",
        barmode="stack",
        color_discrete_map={"Pago total": "#2E7D32", "Pago parcial": "#EBAE00", "Sin pago": "#D13C42"},
        labels={group_column: "", "Porcentaje": "% de usuarios"},
        category_orders={group_column: list(reversed(plot[group_column].tolist()))},
    )
    fig.update_xaxes(range=[0, 100], ticksuffix="%")
    fig.update_traces(hovertemplate="%{y}<br>%{fullData.name}: %{x:.1f}%<extra></extra>")
    fig.add_scatter(
        x=[102] * len(plot),
        y=plot[group_column],
        mode="text",
        text=plot.usuarios_facturados.map(lambda value: f"{fmt(value)} casos"),
        textposition="middle right",
        textfont=dict(color="#36506B", size=12),
        hoverinfo="skip",
        showlegend=False,
        cliponaxis=False,
    )
    fig.update_xaxes(range=[0, 118])
    chart(fig, "payments_group_coverage", height=max(360, 34 * len(plot) + 90))

    display = table.rename(columns={
        group_column: dimension,
        "usuarios_facturados": "Usuarios facturados",
        "usuarios_con_pago": "Con pago",
        "usuarios_pago_total": "Pago total",
        "usuarios_pago_parcial": "Pago parcial",
        "usuarios_sin_pago": "Sin pago",
        "porcentaje_con_pago": "% con pago",
        "facturacion": "Facturación",
        "facturacion_pagada": "Facturación pagada",
        "porcentaje_facturacion_pagada": "% facturación pagada",
        "importe_neto": "Importe neto",
        "importe_positivo": "Pagos positivos",
        "recibos": "Recibos",
    })[[dimension, "Usuarios facturados", "Pago total", "Pago parcial", "Sin pago", "Con pago", "% con pago", "Facturación", "Facturación pagada", "% facturación pagada", "Importe neto", "Recibos"]]
    display_table = display.copy()
    for column in ("Facturación", "Facturación pagada", "Importe neto"):
        display_table[column] = display_table[column].map(lambda value: f"$ {fmt(value, 0)}")
    st.dataframe(
        display_table,
        width="stretch",
        hide_index=True,
        column_config={
            "% con pago": st.column_config.NumberColumn(format="%.1f%%"),
            "% facturación pagada": st.column_config.NumberColumn(format="%.1f%%"),
            "Facturación": st.column_config.TextColumn(),
            "Facturación pagada": st.column_config.TextColumn(),
            "Importe neto": st.column_config.TextColumn(),
        },
    )
    st.download_button(
        "Descargar comparación",
        xlsx_bytes(display),
        file_name=f"pagos_{dimension.lower().replace(' ', '_')}_{pd.Timestamp(comparison_bimonth):%Y_%m}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width="stretch",
    )
    st.caption(
        "Fuente derivada: cobranzas y facturación. El tablero conserva únicamente Usua_ID, mes y totales agregados. "
        "No publica clientes, domicilios, números de comprobante ni recibos individuales."
    )
