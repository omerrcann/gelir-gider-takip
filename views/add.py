from datetime import date

import streamlit as st

from finance import db
from finance.ui import get_conn

conn = get_conn()
st.title("İşlem Ekle")

# The type selector lives outside the form so the category list updates immediately.
type_ = st.segmented_control(
    "Tür", [db.EXPENSE, db.INCOME], default=db.EXPENSE, format_func=lambda t: "Gider" if t == db.EXPENSE else "Gelir"
) or db.EXPENSE
cats = db.list_categories(conn, type_)

with st.form("add_tx", clear_on_submit=True):
    c1, c2 = st.columns(2)
    when = c1.date_input("Tarih", value=date.today(), format="DD.MM.YYYY")
    amount = c2.number_input("Tutar (₺)", min_value=0.0, step=10.0, format="%.2f")
    category = st.selectbox("Kategori", cats["id"], format_func=lambda i: cats.set_index("id").loc[i, "name"])
    description = st.text_input("Açıklama", placeholder="ör. Migros alışverişi")
    if st.form_submit_button("Kaydet", type="primary"):
        try:
            db.add_transaction(conn, when, amount, type_, int(category), description)
            st.success(f"{'Gider' if type_ == db.EXPENSE else 'Gelir'} kaydedildi: ₺{amount:,.2f}")
        except db.ValidationError as e:
            st.error(str(e))

with st.expander("Yeni kategori ekle"):
    with st.form("add_cat", clear_on_submit=True):
        name = st.text_input("Kategori adı")
        if st.form_submit_button(f"{'Gider' if type_ == db.EXPENSE else 'Gelir'} kategorisi ekle"):
            try:
                db.add_category(conn, name, type_)
                st.success(f"'{name}' eklendi")
                st.rerun()
            except db.ValidationError as e:
                st.error(str(e))
