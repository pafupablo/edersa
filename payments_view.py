"""Vista mensual de pagos y comparación territorial."""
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


def payment_group_table(users, payments, group_column, month):
    base = users[["usuario_id", group_column]].copy()
    base[group_column] = base[group_column].fillna("Sin información").astype(str)
    selected = payments.loc[payments.mes.eq(month)].copy()
    combined = base.merge(selected, on="usuario_id", how="left", validate="one_to_one")
    combined["con_pago"] = combined.importe_positivo.fillna(0).gt(0)
    grouped = combined.groupby(group_column, dropna=False).agg(
        usuarios=("usuario_id", "nunique"),
        usuarios_con_pago=("con_pago", "sum"),
        importe_neto=("importe_neto", "sum"),
        importe_positivo=("importe_positivo", "sum"),
        recibos=("recibos", "sum"),
    )
    medians = combined.loc[combined.con_pago].groupby(group_column).importe_positivo.median()
    grouped["mediana_usuario"] = grouped.index.map(medians)
    grouped["usuarios_sin_pago"] = grouped.usuarios - grouped.usuarios_con_pago
    grouped["porcentaje_con_pago"] = grouped.usuarios_con_pago.div(grouped.usuarios.where(grouped.usuarios.gt(0))).mul(100)
    return grouped.reset_index()


def render_payments(dataset, users, csv_bytes):
    payments = dataset.payments.loc[dataset.payments.usuario_id.isin(users.usuario_id)].copy()
    if payments.empty:
        st.info("No hay pagos vinculados para los usuarios seleccionados.")
        return

    months = sorted(pd.Timestamp(value) for value in payments.mes.unique())
    default_start = months[max(0, len(months) - 12)]
    if len(months) > 1:
        start, end = st.select_slider(
            "Meses de pago",
            options=months,
            value=(default_start, months[-1]),
            format_func=month_label,
            key="payment_month_window",
        )
    else:
        start = end = months[0]
        st.caption(f"Mes disponible: {month_label(start)}")
    selected = payments.loc[payments.mes.between(start, end)].copy()
    paying = selected.loc[selected.importe_positivo.gt(0)]
    paying_users = paying.usuario_id.nunique()
    coverage = paying_users / len(users) * 100 if len(users) else 0

    a, b, c, d, e = st.columns(5)
    a.metric("Usuarios con pago", fmt(paying_users), help="Usuarios seleccionados con al menos un importe positivo en el período.")
    b.metric("Cobertura", f"{fmt(coverage, 1)}%", help="Usuarios con pago sobre el total del universo filtrado.")
    c.metric("Importe neto", money(selected.importe_neto.sum()), help="Pagos positivos menos ajustes y créditos negativos imputados.")
    d.metric("Recibos", fmt(selected.recibos.sum()), help="Cantidad de números de recibo distintos dentro de cada usuario y mes.")
    e.metric("Ajustes", money(selected.ajustes_negativos.sum()), help="Suma de imputaciones negativas. Se muestran separadas de los pagos positivos.")

    st.caption(
        f"{fmt(paying_users)} de {fmt(len(users))} usuarios filtrados registran pagos positivos entre {month_label(start)} y {month_label(end)}. "
        "Los importes son imputaciones contables; no equivalen a facturación ni a deuda."
    )

    monthly = selected.groupby("mes", as_index=False).agg(
        importe_neto=("importe_neto", "sum"),
        importe_positivo=("importe_positivo", "sum"),
        usuarios=("usuario_id", "nunique"),
        recibos=("recibos", "sum"),
    )
    # La mediana se calcula entre usuarios con pago positivo en cada mes.
    medians = paying.groupby("mes").importe_positivo.median()
    users_by_month = paying.groupby("mes").usuario_id.nunique()
    monthly["usuarios"] = monthly.mes.map(users_by_month).fillna(0).astype(int)
    monthly["mediana_usuario"] = monthly.mes.map(medians)
    monthly["Mes"] = monthly.mes.map(month_label)

    left, center, right = st.columns(3)
    with left:
        st.markdown("#### Importe neto mensual")
        fig = px.bar(monthly, x="Mes", y="importe_neto", labels={"importe_neto": "Importe neto ($)"}, color_discrete_sequence=[COLORS[0]])
        fig.update_traces(hovertemplate="%{x}<br>$ %{y:,.0f}<extra></extra>")
        chart(fig, "payments_monthly_amount")
    with center:
        st.markdown("#### Usuarios con pago por mes")
        fig = px.line(monthly, x="Mes", y="usuarios", markers=True, labels={"usuarios": "Usuarios"}, color_discrete_sequence=[COLORS[1]])
        fig.update_traces(hovertemplate="%{x}<br>%{y:,.0f} usuarios<extra></extra>")
        chart(fig, "payments_monthly_users")
    with right:
        st.markdown("#### Pago mediano por usuario")
        fig = px.line(monthly, x="Mes", y="mediana_usuario", markers=True, labels={"mediana_usuario": "Mediana ($)"}, color_discrete_sequence=[COLORS[2]])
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
        "Estado financiero": "estado_deuda",
    }
    control_a, control_b = st.columns([2, 1])
    with control_a:
        dimension = st.selectbox("Agrupar por", list(dimensions), key="payment_group_dimension")
    with control_b:
        comparison_month = st.selectbox("Mes a comparar", months, index=len(months) - 1, format_func=month_label, key="payment_comparison_month")
    group_column = dimensions[dimension]
    table = payment_group_table(users, payments, group_column, comparison_month)
    table = table.sort_values(["porcentaje_con_pago", "usuarios"], ascending=False)

    plot = table.head(20).copy()
    long = plot.melt(
        id_vars=[group_column, "usuarios"],
        value_vars=["usuarios_con_pago", "usuarios_sin_pago"],
        var_name="Estado",
        value_name="Cantidad",
    )
    long["Porcentaje"] = long.Cantidad.div(long.usuarios.where(long.usuarios.gt(0))).mul(100)
    long["Estado"] = long.Estado.map({"usuarios_con_pago": "Con pago", "usuarios_sin_pago": "Sin pago"})
    fig = px.bar(
        long,
        y=group_column,
        x="Porcentaje",
        color="Estado",
        orientation="h",
        barmode="stack",
        color_discrete_map={"Con pago": "#EBAE00", "Sin pago": "#30598F"},
        labels={group_column: "", "Porcentaje": "% de usuarios"},
        category_orders={group_column: list(reversed(plot[group_column].tolist()))},
    )
    fig.update_xaxes(range=[0, 100], ticksuffix="%")
    fig.update_traces(hovertemplate="%{y}<br>%{fullData.name}: %{x:.1f}%<extra></extra>")
    chart(fig, "payments_group_coverage", height=max(360, 34 * len(plot) + 90))

    display = table.rename(columns={
        group_column: dimension,
        "usuarios": "Usuarios del grupo",
        "usuarios_con_pago": "Con pago",
        "porcentaje_con_pago": "% con pago",
        "importe_neto": "Importe neto",
        "importe_positivo": "Pagos positivos",
        "mediana_usuario": "Mediana por usuario",
        "recibos": "Recibos",
    })[[dimension, "Usuarios del grupo", "Con pago", "% con pago", "Importe neto", "Pagos positivos", "Mediana por usuario", "Recibos"]]
    st.dataframe(
        display,
        width="stretch",
        hide_index=True,
        column_config={
            "% con pago": st.column_config.NumberColumn(format="%.1f%%"),
            "Importe neto": st.column_config.NumberColumn(format="$ %.0f"),
            "Pagos positivos": st.column_config.NumberColumn(format="$ %.0f"),
            "Mediana por usuario": st.column_config.NumberColumn(format="$ %.0f"),
        },
    )
    st.download_button(
        "Descargar comparación",
        csv_bytes(display),
        file_name=f"pagos_{dimension.lower().replace(' ', '_')}_{pd.Timestamp(comparison_month):%Y_%m}.csv",
        mime="text/csv",
        width="stretch",
    )
    st.caption(
        "Fuente derivada: cobranzas y facturación. El tablero conserva únicamente Usua_ID, mes y totales agregados. "
        "No publica clientes, domicilios, números de comprobante ni recibos individuales."
    )
