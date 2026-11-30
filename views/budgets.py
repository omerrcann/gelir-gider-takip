from datetime import date

import pandas as pd
import streamlit as st

from finance import analytics, db
from finance.ui import get_conn, month_label, tl, transactions

conn = get_conn()
st.title("Bütçe")
st.caption("Gider kategorilerine aylık limit koy. Limitin %80'ine gelince ya da bu harcama hızıyla ay sonunda "
           "aşacaksan uyarı alırsın. Limiti 0 yaparsan bütçe kaldırılır.")

cats = db.list_categories(conn, db.EXPENSE)
current = db.list_budgets(conn).set_index("category_id")["monthly_limit"].to_dict()

with st.form("budgets"):
    cols = st.columns(3)
    limits = {}
    for i, c in enumerate(cats.itertuples()):
        limits[c.id] = cols[i % 3].number_input(
            c.name, min_value=0.0, value=float(current.get(c.id, 0.0)), step=250.0, format="%.0f", key=f"b{c.id}"
        )
    if st.form_submit_button("Kaydet", type="primary"):
        for cid, limit in limits.items():
            db.set_budget(conn, cid, limit)
        st.toast("Bütçeler kaydedildi")
        st.rerun()

month = pd.Period(date.today(), freq="M")
status = analytics.budget_status(transactions(), db.list_budgets(conn), month)
st.subheader(f"{month_label(month)} durumu")
if status.empty:
    st.caption("Henüz bütçe tanımlanmadı.")
    st.stop()

icons = {analytics.OK: "🟢", analytics.WARN: "🟠", analytics.OVER: "🔴"}
for r in status.itertuples():
    c1, c2 = st.columns([3, 2])
    c1.markdown(f"{icons[r.status]} **{r.category}**: {tl(r.spent)} / {tl(r.monthly_limit)}")
    c1.progress(min(r.ratio, 1.0))
    if r.projected != r.spent:
        c2.metric("Ay sonu tahmini", tl(r.projected), delta=tl(r.projected - r.monthly_limit), delta_color="inverse")
    else:
        c2.metric("Kalan", tl(r.monthly_limit - r.spent))
