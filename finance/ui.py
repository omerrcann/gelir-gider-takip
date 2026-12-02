"""Streamlit helpers shared by all pages."""

from __future__ import annotations

import os
from datetime import date

import pandas as pd
import streamlit as st

from . import db

MONTHS_TR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]


def is_demo() -> bool:
    """Demo mode (used on the public deployment): every visitor gets a private,
    in-memory database pre-filled with sample data. Nothing is shared or persisted."""
    return os.environ.get("FINANCE_DEMO") == "1"


@st.cache_resource
def _shared_conn():
    return db.connect(os.environ.get("FINANCE_DB", "data/finance.db"))


def get_conn():
    if not is_demo():
        return _shared_conn()
    if "demo_conn" not in st.session_state:
        from .demo import load_into

        conn = db.connect(":memory:")
        load_into(conn)
        st.session_state.demo_conn = conn
    return st.session_state.demo_conn


def reset_demo() -> None:
    st.session_state.pop("demo_conn", None)


def transactions() -> pd.DataFrame:
    return db.list_transactions(get_conn())


def tl(value: float, decimals: int = 0) -> str:
    """Turkish money format: 12500.5 -> '₺12.500' (dot thousands, comma decimals)."""
    s = f"{abs(value):,.{decimals}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{'-' if value < 0 else ''}₺{s}"


def month_label(p: pd.Period) -> str:
    return f"{MONTHS_TR[p.month - 1]} {p.year}"


def month_picker(df: pd.DataFrame, key: str = "month") -> pd.Period:
    today = date.today()
    current = pd.Period(today, freq="M")
    months = sorted(set(df["date"].dt.to_period("M")) | {current}, reverse=True) if not df.empty else [current]
    # In the demo, early in the month the current month is nearly empty; open on the last full month instead.
    index = 1 if is_demo() and today.day < 15 and len(months) > 1 else 0
    return st.selectbox("Ay", months, index=index, format_func=month_label, key=key)


def empty_state() -> bool:
    """Show a call to action when there is no data. Returns True if the page should stop."""
    from .demo import load_into

    if db.count_transactions(get_conn()) > 0:
        return False
    st.info("Henüz kayıtlı işlem yok. **İşlem Ekle** sayfasından başlayabilir, bir banka ekstresi içe aktarabilir "
            "ya da uygulamayı denemek için örnek veri yükleyebilirsin.")
    if st.button("Örnek veri yükle (12 ay)", type="primary"):
        n = load_into(get_conn())
        st.toast(f"{n} örnek işlem yüklendi")
        st.rerun()
    return True
