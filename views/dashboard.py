"""Monthly dashboard: KPIs, budget status and spending charts."""

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from expense_tracker import analytics
from ui_helpers import current_user, get_connection, money, money_units, month_label, month_picker

conn = get_connection()
uid = current_user().id
month = month_picker()
summary = analytics.month_summary(conn, uid, month)
breakdown = analytics.category_breakdown(conn, uid, month)

st.title(f"📊 {month_label(month)}")

# ---- KPI row ---------------------------------------------------------------
k1, k2, k3, k4 = st.columns(4)
delta = None
if summary.previous_total_cents:
    delta = f"{summary.change_vs_previous_pct:+.1f}% vs last month"
k1.metric("Total spent", money(summary.total_cents), delta, delta_color="inverse")
k2.metric("Budget", money(summary.budget_cents) if summary.budget_cents else "Not set")
if summary.budget_cents:
    k3.metric(
        "Remaining",
        money(summary.remaining_cents),
        f"{summary.budget_used_pct:.0f}% used",
        delta_color="off",
    )
else:
    k3.metric("Remaining", "—")
k4.metric("Transactions", summary.transaction_count)

if summary.transaction_count == 0 and not summary.budget_cents:
    st.info(
        "No expenses or budgets for this month yet. Add some on the **Expenses** page, "
        "or run `python scripts/seed_data.py` to load demo data."
    )
    st.stop()

# ---- Budget alerts ---------------------------------------------------------
over = breakdown[breakdown["status"] == "Over budget"]
near = breakdown[breakdown["status"] == "Near limit"]
for _, row in over.iterrows():
    st.error(
        f"**{row['category']}** is over budget by {money_units(-row['remaining'])} "
        f"({row['used_pct']:.0f}% used)."
    )
for _, row in near.iterrows():
    st.warning(f"**{row['category']}** is at {row['used_pct']:.0f}% of its budget.")

# ---- Charts ----------------------------------------------------------------
left, right = st.columns([3, 2])

with left:
    st.subheader("Spent vs. budget by category")
    fig = go.Figure()
    fig.add_bar(
        name="Spent",
        x=breakdown["category"],
        y=breakdown["spent"],
        marker_color=breakdown["color"],
        hovertemplate="%{x}<br>Spent: %{y:,.2f}<extra></extra>",
    )
    budgeted = breakdown[breakdown["budget"] > 0]
    fig.add_scatter(
        name="Budget",
        x=budgeted["category"],
        y=budgeted["budget"],
        mode="markers",
        marker=dict(symbol="line-ew", size=36, line=dict(width=3, color="#222")),
        hovertemplate="%{x}<br>Budget: %{y:,.2f}<extra></extra>",
    )
    fig.update_layout(height=380, margin=dict(t=10, b=10), legend=dict(orientation="h"))
    st.plotly_chart(fig)

with right:
    st.subheader("Share of spending")
    spent_only = breakdown[breakdown["spent"] > 0]
    if spent_only.empty:
        st.caption("No spending recorded this month.")
    else:
        pie = px.pie(
            spent_only,
            names="category",
            values="spent",
            hole=0.55,
            color="category",
            color_discrete_map=dict(zip(spent_only["category"], spent_only["color"])),
        )
        pie.update_traces(textinfo="percent", hovertemplate="%{label}: %{value:,.2f}")
        pie.update_layout(height=380, margin=dict(t=10, b=10), showlegend=True)
        st.plotly_chart(pie)

st.subheader("Cumulative spending this month")
daily = analytics.daily_spending(conn, uid, month)
line = go.Figure()
line.add_bar(name="Daily", x=daily["date"], y=daily["spent"], marker_color="#B0C4DE", opacity=0.7)
line.add_scatter(name="Cumulative", x=daily["date"], y=daily["cumulative"], mode="lines",
                 line=dict(width=3, color="#29335C"))
if summary.budget_cents:
    line.add_hline(y=summary.budget_cents / 100, line_dash="dash", line_color="#E4572E",
                   annotation_text="Monthly budget", annotation_position="top left")
line.update_layout(height=340, margin=dict(t=10, b=10), legend=dict(orientation="h"))
st.plotly_chart(line)

st.subheader("Last 6 months")
trend = analytics.monthly_trend(conn, uid, month, months=6)
trend["label"] = trend["month"].map(month_label)
tfig = go.Figure()
tfig.add_bar(name="Spent", x=trend["label"], y=trend["spent"], marker_color="#29335C")
tfig.add_scatter(name="Budget", x=trend["label"], y=trend["budget"], mode="lines+markers",
                 line=dict(color="#E4572E", dash="dot"))
tfig.update_layout(height=320, margin=dict(t=10, b=10), legend=dict(orientation="h"))
st.plotly_chart(tfig)

# ---- Category table --------------------------------------------------------
st.subheader("Category details")
st.dataframe(
    breakdown[["category", "spent", "budget", "remaining", "used_pct", "status"]],
    hide_index=True,
    width="stretch",
    column_config={
        "category": "Category",
        "spent": st.column_config.NumberColumn("Spent", format="%.2f"),
        "budget": st.column_config.NumberColumn("Budget", format="%.2f"),
        "remaining": st.column_config.NumberColumn("Remaining", format="%.2f"),
        "used_pct": st.column_config.ProgressColumn(
            "Budget used", format="%.0f%%", min_value=0, max_value=100
        ),
        "status": "Status",
    },
)
