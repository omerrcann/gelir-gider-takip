import streamlit as st

from finance import db
from finance.ui import empty_state, get_conn, tl, transactions

conn = get_conn()
st.title("İşlemler")
if empty_state():
    st.stop()

df = transactions()

# --- filters ---
c1, c2, c3, c4 = st.columns([1.2, 1, 1.4, 1.4])
start, end = df["date"].min().date(), df["date"].max().date()
period = c1.date_input("Tarih aralığı", value=(start, end), format="DD.MM.YYYY")
type_filter = c2.selectbox("Tür", ["Hepsi", "Gider", "Gelir"])
cat_filter = c3.multiselect("Kategori", sorted(df["category"].unique()), placeholder="Hepsi")
search = c4.text_input("Açıklamada ara")

view = df
if isinstance(period, tuple) and len(period) == 2:
    view = view[(view["date"].dt.date >= period[0]) & (view["date"].dt.date <= period[1])]
if type_filter != "Hepsi":
    view = view[view["type"] == (db.EXPENSE if type_filter == "Gider" else db.INCOME)]
if cat_filter:
    view = view[view["category"].isin(cat_filter)]
if search:
    view = view[view["description"].str.contains(search, case=False, regex=False)]

inc = view.loc[view["type"] == db.INCOME, "amount"].sum()
exp = view.loc[view["type"] == db.EXPENSE, "amount"].sum()
st.caption(f"{len(view)} işlem · Gelir {tl(inc)} · Gider {tl(exp)} · Net {tl(inc - exp)}")

event = st.dataframe(
    view[["id", "date", "type", "category", "description", "amount"]],
    hide_index=True,
    use_container_width=True,
    on_select="rerun",
    selection_mode="single-row",
    column_config={
        "id": st.column_config.NumberColumn("#", width="small"),
        "date": st.column_config.DateColumn("Tarih", format="DD.MM.YYYY"),
        "type": "Tür",
        "category": "Kategori",
        "description": "Açıklama",
        "amount": st.column_config.NumberColumn("Tutar (₺)", format="%.2f"),
    },
)
st.download_button(
    "CSV olarak indir",
    view.drop(columns=["category_id"]).to_csv(index=False).encode("utf-8-sig"),
    file_name="islemler.csv",
    mime="text/csv",
)

# --- edit / delete the selected row ---
rows = event.selection.rows
if not rows:
    st.caption("Düzenlemek ya da silmek için tablodan bir satır seç.")
    st.stop()

tx = view.iloc[rows[0]]
st.subheader(f"İşlem #{tx['id']}")
cats = db.list_categories(conn, tx["type"])
with st.form("edit_tx"):
    c1, c2 = st.columns(2)
    when = c1.date_input("Tarih", value=tx["date"].date(), format="DD.MM.YYYY")
    amount = c2.number_input("Tutar (₺)", min_value=0.0, value=float(tx["amount"]), step=10.0, format="%.2f")
    ids = cats["id"].tolist()
    category = st.selectbox(
        "Kategori", ids, index=ids.index(tx["category_id"]), format_func=lambda i: cats.set_index("id").loc[i, "name"]
    )
    description = st.text_input("Açıklama", value=tx["description"])
    save, delete = st.columns(2)
    if save.form_submit_button("Güncelle", type="primary", use_container_width=True):
        try:
            db.update_transaction(conn, int(tx["id"]), when, amount, tx["type"], int(category), description)
            st.toast("İşlem güncellendi")
            st.rerun()
        except db.ValidationError as e:
            st.error(str(e))
    if delete.form_submit_button("Sil", use_container_width=True):
        db.delete_transaction(conn, int(tx["id"]))
        st.toast(f"#{tx['id']} silindi")
        st.rerun()
