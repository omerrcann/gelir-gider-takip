"""Matplotlib figures used by the Streamlit pages."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import FuncFormatter

from .analytics import Forecast

INCOME_COLOR = "#2e9e6b"
EXPENSE_COLOR = "#d9558b"
PALETTE = ["#d9558b", "#f08bb0", "#9b5de5", "#f6a04d", "#3a86c8", "#2e9e6b", "#c9a227", "#7d8597", "#e76f51", "#57cc99"]

plt.rcParams.update(
    {
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.alpha": 0.25,
        "font.size": 10,
    }
)

_tl = FuncFormatter(lambda v, _: f"₺{v:,.0f}".replace(",", "."))
_MONTHS = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]


def _label(p: pd.Period) -> str:
    """Turkish short month label independent of the OS locale: Period('2026-11') -> 'Kas 26'."""
    return f"{_MONTHS[p.month - 1]} {p.year % 100:02d}"


def category_donut(breakdown: pd.DataFrame, title: str = ""):
    fig, ax = plt.subplots(figsize=(5, 4))
    data = breakdown.copy()
    if len(data) > 7:  # keep the legend readable
        head, tail = data.iloc[:6], data.iloc[6:]
        data = pd.concat([head, pd.DataFrame([{"category": "Diğerleri", "total": tail["total"].sum()}])])
    ax.pie(
        data["total"],
        labels=None,
        colors=PALETTE[: len(data)],
        startangle=90,
        counterclock=False,
        wedgeprops={"width": 0.38, "edgecolor": "white"},
    )
    shares = data["total"] / data["total"].sum()
    ax.legend(
        [f"{c}  %{s * 100:.0f}" for c, s in zip(data["category"], shares)],
        loc="center left",
        bbox_to_anchor=(1, 0.5),
        frameon=False,
    )
    ax.set_title(title)
    ax.axis("equal")
    fig.tight_layout()
    return fig


def monthly_bars(summary: pd.DataFrame, months: int = 12):
    data = summary.tail(months)
    labels = [_label(p) for p in data.index]
    x = range(len(data))
    fig, ax = plt.subplots(figsize=(8, 3.6))
    w = 0.4
    ax.bar([i - w / 2 for i in x], data["gelir"], w, label="Gelir", color=INCOME_COLOR)
    ax.bar([i + w / 2 for i in x], data["gider"], w, label="Gider", color=EXPENSE_COLOR)
    ax.set_xticks(list(x), labels, rotation=0)
    ax.yaxis.set_major_formatter(_tl)
    ax.legend(frameon=False, ncols=2, loc="upper left")
    ax.grid(axis="x", visible=False)
    fig.tight_layout()
    return fig


def forecast_chart(fc: Forecast, actual_so_far: float | None = None):
    hist = fc.history
    x = list(range(len(hist)))
    labels = [_label(p) for p in hist.index] + [_label(fc.month)]
    fig, ax = plt.subplots(figsize=(8, 3.6))
    ax.plot(x, hist.values, marker="o", color=EXPENSE_COLOR, label="Gerçekleşen gider")
    if fc.slope != 0 and len(hist) >= 4:
        trend_start = fc.prediction - fc.slope * len(hist)
        ax.plot([0, len(hist)], [trend_start, fc.prediction], ls="--", color="#7d8597", lw=1, label="Trend")
    n = len(hist)
    ax.errorbar(
        [n],
        [fc.prediction],
        yerr=[[fc.prediction - fc.lower], [fc.upper - fc.prediction]],
        fmt="D",
        color="#9b5de5",
        capsize=6,
        label="Tahmin (%95 tahmin aralığı)",
    )
    if actual_so_far is not None:
        ax.scatter([n], [actual_so_far], color=EXPENSE_COLOR, marker="x", s=60, zorder=3, label="Bu ay şu ana kadar")
    ax.set_xticks(range(n + 1), labels, rotation=0)
    ax.yaxis.set_major_formatter(_tl)
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    ax.grid(axis="x", visible=False)
    fig.tight_layout()
    return fig
