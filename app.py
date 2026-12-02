"""Gelir Gider Takip: entry point. Run with `streamlit run app.py`."""

import streamlit as st

from finance.ui import is_demo, reset_demo

st.set_page_config(page_title="Gelir Gider Takip", page_icon="💰", layout="wide")

pages = [
    st.Page("views/dashboard.py", title="Ana Sayfa", icon=":material/home:", default=True),
    st.Page("views/add.py", title="İşlem Ekle", icon=":material/add_circle:"),
    st.Page("views/transactions.py", title="İşlemler", icon=":material/receipt_long:"),
    st.Page("views/budgets.py", title="Bütçe", icon=":material/savings:"),
    st.Page("views/reports.py", title="Raporlar", icon=":material/insights:"),
    st.Page("views/import_csv.py", title="Ekstre İçe Aktar", icon=":material/upload_file:"),
]

if is_demo():
    with st.sidebar:
        st.info(
            "Bu bir **demo**. Gördüğün veriler uydurma. Ekleyip silebilirsin; değişiklikler sadece sana görünür "
            "ve sekmeyi kapatınca silinir. Lütfen gerçek bilgilerini girme.",
            icon="ℹ️",
        )
        if st.button("Örnek veriyi sıfırla", use_container_width=True):
            reset_demo()
            st.rerun()

st.navigation(pages).run()
