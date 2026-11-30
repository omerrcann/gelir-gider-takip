from pathlib import Path

import streamlit as st

from finance import db, importer
from finance.ui import get_conn

conn = get_conn()
st.title("Ekstre İçe Aktar")
st.caption(
    "Bankadan indirdiğin CSV ekstresini yükle. Ayraç (`,` / `;`), Türkçe sayı biçimi (`1.234,50`) ve "
    "Windows-1254 kodlaması otomatik tanınır. Negatif tutarlar gider, pozitifler gelir sayılır. "
    "Kategori, açıklamadaki anahtar kelimelerden tahmin edilir; yüklemeden önce düzeltebilirsin."
)

sample = Path("examples/ornek_ekstre.csv")
uploaded = st.file_uploader("CSV dosyası", type=["csv"])
if uploaded is None and sample.exists():
    st.download_button("Örnek ekstreyi indir", sample.read_bytes(), file_name=sample.name, mime="text/csv")
if uploaded is None:
    st.stop()

try:
    raw = importer.read_csv(uploaded.getvalue())
except Exception as e:  # noqa: BLE001 - show any parse problem to the user
    st.error(f"Dosya okunamadı: {e}")
    st.stop()

detected = importer.detect_columns(raw)
cols = list(raw.columns)
c1, c2, c3 = st.columns(3)


def _idx(name):
    return cols.index(name) if name in cols else 0


date_col = c1.selectbox("Tarih sütunu", cols, index=_idx(detected["date"]))
amount_col = c2.selectbox("Tutar sütunu", cols, index=_idx(detected["amount"]))
desc_col = c3.selectbox("Açıklama sütunu", [None, *cols], index=_idx(detected["description"]) + 1 if detected["description"] else 0)

rows, skipped = importer.normalize(raw, date_col, amount_col, desc_col)
if skipped:
    st.warning(f"{skipped} satır tarih ya da tutar okunamadığı için atlandı.")
if rows.empty:
    st.error("İçe aktarılacak geçerli satır yok.")
    st.stop()

cats = db.list_categories(conn)
edited = st.data_editor(
    rows,
    hide_index=True,
    use_container_width=True,
    disabled=["date", "amount", "type"],
    column_config={
        "date": st.column_config.DateColumn("Tarih", format="DD.MM.YYYY"),
        "amount": st.column_config.NumberColumn("Tutar (₺)", format="%.2f"),
        "type": "Tür",
        "category": st.column_config.SelectboxColumn("Kategori", options=sorted(cats["name"].unique()), required=True),
        "description": "Açıklama",
    },
)

if st.button(f"{len(edited)} işlemi içe aktar", type="primary"):
    ids = {(r.name, r.type): r.id for r in cats.itertuples()}
    bad = [r.category for r in edited.itertuples() if (r.category, r.type) not in ids]
    if bad:
        st.error(f"Türüyle uyuşmayan kategori seçildi: {', '.join(sorted(set(bad)))}")
        st.stop()
    payload = [
        dict(date=r.date, amount=r.amount, type=r.type, category_id=ids[(r.category, r.type)], description=r.description)
        for r in edited.itertuples()
    ]
    n = db.add_transactions(conn, payload)
    st.success(f"{n} işlem eklendi.")
