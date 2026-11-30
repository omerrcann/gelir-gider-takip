from datetime import date

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

from finance import analytics, charts, db
from finance.ui import empty_state, month_label, tl, transactions

st.title("Raporlar")
if empty_state():
    st.stop()

df = transactions()
summary = analytics.monthly_summary(df)

tab_month, tab_cat, tab_fc, tab_anom = st.tabs(["Aylık özet", "Kategoriler", "Tahmin", "Olağandışı harcamalar"])

with tab_month:
    fig = charts.monthly_bars(summary)
    st.pyplot(fig)
    plt.close(fig)
    table = summary.copy()
    table.index = [month_label(p) for p in table.index]
    st.dataframe(
        table.iloc[::-1],
        use_container_width=True,
        column_config={
            "gelir": st.column_config.NumberColumn("Gelir (₺)", format="%.0f"),
            "gider": st.column_config.NumberColumn("Gider (₺)", format="%.0f"),
            "net": st.column_config.NumberColumn("Net (₺)", format="%.0f"),
            "tasarruf_orani": st.column_config.ProgressColumn("Tasarruf oranı", min_value=0, max_value=1, format="percent"),
        },
    )
    full = summary[summary.index < pd.Period(date.today(), freq="M")]
    if len(full):
        st.caption(
            f"Tamamlanmış {len(full)} ayda ortalama gelir {tl(full['gelir'].mean())}, ortalama gider "
            f"{tl(full['gider'].mean())}, ortalama tasarruf oranı %{full['tasarruf_orani'].mean() * 100:.0f}."
        )

with tab_cat:
    months = sorted(df["date"].dt.to_period("M").unique(), reverse=True)
    choice = st.selectbox("Dönem", ["Tümü", *months], format_func=lambda m: m if m == "Tümü" else month_label(m))
    sub = df if choice == "Tümü" else analytics.filter_month(df, choice)
    breakdown = analytics.category_breakdown(sub, db.EXPENSE)
    c1, c2 = st.columns([1, 1])
    with c1:
        if not breakdown.empty:
            fig = charts.category_donut(breakdown)
            st.pyplot(fig)
            plt.close(fig)
    with c2:
        st.dataframe(
            breakdown,
            hide_index=True,
            use_container_width=True,
            column_config={
                "category": "Kategori",
                "total": st.column_config.NumberColumn("Toplam (₺)", format="%.0f"),
                "share": st.column_config.ProgressColumn("Pay", min_value=0, max_value=1, format="percent"),
            },
        )

with tab_fc:
    fc = analytics.forecast_month(df)
    if fc is None:
        st.info("Tahmin için en az 2 tamamlanmış ay gerekiyor.")
    else:
        so_far = analytics.filter_month(df[df["type"] == db.EXPENSE], fc.month)["amount"].sum()
        c1, c2, c3 = st.columns(3)
        c1.metric(f"{month_label(fc.month)} tahmini", tl(fc.prediction), border=True)
        c2.metric(
            "%95 tahmin aralığı",
            f"±{tl((fc.upper - fc.lower) / 2)}",
            delta=f"{tl(fc.lower)} – {tl(fc.upper)}",
            delta_color="off",
            delta_arrow="off",
            border=True,
        )
        c3.metric("Aylık trend", f"{'+' if fc.slope >= 0 else ''}{tl(fc.slope)} / ay", border=True)
        fig = charts.forecast_chart(fc, actual_so_far=so_far)
        st.pyplot(fig)
        plt.close(fig)
        st.caption(
            f"Yöntem: son {fc.n_months} tamamlanmış ayın toplam giderine {fc.method} uyduruldu. Aralık, tek bir "
            "yeni gözlem için **tahmin aralığıdır** (ortalamanın güven aralığından geniştir): "
            "ŷ ± t·s·√(1 + 1/n + (x₀−x̄)²/Sxx). Devam eden ay eksik olduğu için modele katılmadı."
        )

with tab_anom:
    st.caption(
        "Her harcama kendi kategorisiyle kıyaslanır. Harcama tutarları sağa çarpık olduğu için log(tutar) "
        "üzerinden **değiştirilmiş z-skoru** hesaplanır: 0.6745·(x − medyan)/MAD. Medyan ve MAD, ortalama ve "
        "standart sapmanın aksine aykırı değerin kendisinden etkilenmez. Eşik: z > 3.5."
    )
    anomalies = analytics.detect_anomalies(df)
    if anomalies.empty:
        st.success("Olağandışı harcama bulunamadı.")
    else:
        anomalies["kat"] = (anomalies["amount"] / anomalies["category_median"]).round(1)
        st.dataframe(
            anomalies[["date", "category", "description", "amount", "category_median", "kat", "z_score"]],
            hide_index=True,
            use_container_width=True,
            column_config={
                "date": st.column_config.DateColumn("Tarih", format="DD.MM.YYYY"),
                "category": "Kategori",
                "description": "Açıklama",
                "amount": st.column_config.NumberColumn("Tutar (₺)", format="%.2f"),
                "category_median": st.column_config.NumberColumn("Kategori medyanı (₺)", format="%.2f"),
                "kat": st.column_config.NumberColumn("Medyanın katı", format="%.1fx"),
                "z_score": st.column_config.NumberColumn("z", format="%.2f"),
            },
        )
