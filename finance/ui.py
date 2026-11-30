"""Streamlit helpers shared by all pages."""

from __future__ import annotations

import os
from datetime import date

import pandas as pd
import streamlit as st

from . import db

MONTHS_TR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]


@st.cache_resource
def get_conn():
    return db.connect(os.environ.get("FINANCE_DB", "data/finance.db"))


def transactions() -> pd.DataFrame:
    return db.list_transactions(get_conn())


def tl(value: float, decimals: int = 0) -> str:
    """Turkish money format: 12500.5 -> '₺12.500' (dot thousands, comma decimals)."""
    s = f"{abs(value):,.{decimals}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{'-' if value < 0 else ''}₺{s}"


def month_label(p: pd.Period) -> str:
    return f"{MONTHS_TR[p.month - 1]} {p.year}"


def month_picker(df: pd.DataFrame, key: str = "month") -> pd.Period:
    current = pd.Period(date.today(), freq="M")
    months = sorted(set(df["date"].dt.to_period("M")) | {current}, reverse=True) if not df.empty else [current]
    return st.selectbox("Ay", months, format_func=month_label, key=key)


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
