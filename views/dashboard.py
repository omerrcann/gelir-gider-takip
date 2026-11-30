from datetime import date

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

from finance import analytics, charts, db
from finance.ui import empty_state, get_conn, month_label, month_picker, tl, transactions

st.title("Gelir Gider Takip")
if empty_state():
    st.stop()

df = transactions()
month = month_picker(df)
this = analytics.filter_month(df, month)
prev = analytics.filter_month(df, month - 1)


def total(frame: pd.DataFrame, type_: str) -> float:
    return float(frame.loc[frame["type"] == type_, "amount"].sum())


inc, exp = total(this, db.INCOME), total(this, db.EXPENSE)
p_inc, p_exp = total(prev, db.INCOME), total(prev, db.EXPENSE)

c1, c2, c3 = st.columns(3)
c1.metric("Toplam Gelir", tl(inc), delta=tl(inc - p_inc) if p_inc else None, border=True)
c2.metric("Toplam Gider", tl(exp), delta=tl(exp - p_exp) if p_exp else None, delta_color="inverse", border=True)
c3.metric(
    "Kalan",
    tl(inc - exp),
    delta=f"Tasarruf oranı %{(inc - exp) / inc * 100:.0f}" if inc else None,
    delta_color="normal" if inc - exp >= 0 else "inverse",
    border=True,
)

# Budget alerts
status = analytics.budget_status(df, db.list_budgets(get_conn()), month)
over = status[status["status"] == analytics.OVER]
warn = status[status["status"] == analytics.WARN]
for r in over.itertuples():
    st.error(f"**{r.category}** bütçesi aşıldı: {tl(r.spent)} / {tl(r.monthly_limit)} (%{r.ratio * 100:.0f})", icon="🚨")
for r in warn.itertuples():
    reason = (
        f"bu hızla ay sonunda **{tl(r.projected)}** olacak"
        if r.projected > r.monthly_limit
        else f"limitin %{r.ratio * 100:.0f}'i kullanıldı"
    )
    st.warning(f"**{r.category}**: {reason} (limit {tl(r.monthly_limit)})", icon="⚠️")

left, right = st.columns([1, 1.3])
with left:
    st.subheader(f"{month_label(month)} harcama dağılımı")
    breakdown = analytics.category_breakdown(this, db.EXPENSE)
    if breakdown.empty:
        st.caption("Bu ay gider yok.")
    else:
        fig = charts.category_donut(breakdown)
        st.pyplot(fig)
        plt.close(fig)
with right:
    st.subheader("Aylık gelir ve gider")
    fig = charts.monthly_bars(analytics.monthly_summary(df))
    st.pyplot(fig)
    plt.close(fig)

if month == pd.Period(date.today(), freq="M"):
    fc = analytics.forecast_month(df)
    if fc:
        st.info(
            f"Bu ayın gider tahmini **{tl(fc.prediction)}** "
            f"(%95 aralık {tl(fc.lower)} – {tl(fc.upper)}). Şu ana kadar {tl(exp)} harcandı. "
            "Ayrıntılar için **Raporlar** sayfasına bak.",
            icon="📈",
        )

st.subheader("Son işlemler")
recent = this.head(8)[["date", "type", "category", "description", "amount"]]
st.dataframe(
    recent,
    hide_index=True,
    use_container_width=True,
    column_config={
        "date": st.column_config.DateColumn("Tarih", format="DD.MM.YYYY"),
        "type": "Tür",
        "category": "Kategori",
        "description": "Açıklama",
        "amount": st.column_config.NumberColumn("Tutar (₺)", format="%.2f"),
    },
)
