"""Pure functions over a transactions DataFrame.

Expected columns: ``date`` (datetime64), ``amount`` (TL, > 0), ``type`` ('gelir'/'gider'),
``category``. Nothing here touches the database, so everything is easy to test.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd
from scipy import stats

from .db import EXPENSE, INCOME


def _month(df: pd.DataFrame) -> pd.Series:
    return df["date"].dt.to_period("M")


def filter_month(df: pd.DataFrame, month: pd.Period) -> pd.DataFrame:
    return df[_month(df) == month]


# --- summaries --------------------------------------------------------------

def monthly_summary(df: pd.DataFrame) -> pd.DataFrame:
    """One row per month: income, expense, net and savings rate (net / income)."""
    if df.empty:
        return pd.DataFrame(columns=[INCOME, EXPENSE, "net", "tasarruf_orani"])
    table = df.assign(month=_month(df), amount=df["amount"].astype(float)).pivot_table(
        index="month", columns="type", values="amount", aggfunc="sum", fill_value=0.0
    )
    # Months with no activity still belong on a time axis.
    table = table.reindex(pd.period_range(table.index.min(), table.index.max(), freq="M"), fill_value=0.0)
    for col in (INCOME, EXPENSE):
        if col not in table:
            table[col] = 0.0
    table = table[[INCOME, EXPENSE]]
    table["net"] = table[INCOME] - table[EXPENSE]
    table["tasarruf_orani"] = np.where(table[INCOME] > 0, table["net"] / table[INCOME].replace(0, np.nan), np.nan)
    table.index.name = "ay"
    table.columns.name = None
    return table.round(2)


def category_breakdown(df: pd.DataFrame, type_: str = EXPENSE) -> pd.DataFrame:
    """Total and share per category, largest first."""
    sub = df[df["type"] == type_]
    if sub.empty:
        return pd.DataFrame(columns=["category", "total", "share"])
    out = sub.groupby("category", as_index=False)["amount"].sum().rename(columns={"amount": "total"})
    out["share"] = out["total"] / out["total"].sum()
    return out.sort_values("total", ascending=False).reset_index(drop=True)


# --- budgets ----------------------------------------------------------------

OK, WARN, OVER = "iyi", "uyarı", "aşıldı"


def budget_status(
    df: pd.DataFrame,
    budgets: pd.DataFrame,
    month: pd.Period,
    today: date | None = None,
    warn_ratio: float = 0.8,
    min_tx_for_projection: int = 4,
) -> pd.DataFrame:
    """Spending vs. limit for every budgeted category in ``month``.

    For the current month a run-rate projection is added: spent so far / days elapsed
    x days in month. It is only used for categories with ``min_tx_for_projection``+
    transactions this month: a one-off payment (rent on the 1st) or a few monthly bills
    would otherwise be extrapolated as if they recurred every day.
    """
    cols = ["category", "monthly_limit", "spent", "ratio", "projected", "status"]
    if budgets.empty:
        return pd.DataFrame(columns=cols)

    today = today or date.today()
    expenses = filter_month(df[df["type"] == EXPENSE], month)
    spent = expenses.groupby("category")["amount"].sum()
    counts = expenses.groupby("category")["amount"].count()

    is_current = month == pd.Period(today, freq="M")
    days_in_month = calendar.monthrange(month.year, month.month)[1]

    rows = []
    for b in budgets.itertuples(index=False):
        s = float(spent.get(b.category, 0.0))
        projected = s
        if is_current and counts.get(b.category, 0) >= min_tx_for_projection:
            projected = s / today.day * days_in_month
        ratio = s / b.monthly_limit
        if s > b.monthly_limit:
            status = OVER
        elif ratio >= warn_ratio or projected > b.monthly_limit:
            status = WARN
        else:
            status = OK
        rows.append((b.category, b.monthly_limit, round(s, 2), round(ratio, 4), round(projected, 2), status))
    out = pd.DataFrame(rows, columns=cols)
    out["_rank"] = out["status"].map({OVER: 0, WARN: 1, OK: 2})
    return out.sort_values(["_rank", "ratio"], ascending=[True, False]).drop(columns="_rank").reset_index(drop=True)


# --- forecasting ------------------------------------------------------------

@dataclass
class Forecast:
    month: pd.Period
    prediction: float
    lower: float
    upper: float
    n_months: int
    slope: float  # TL change per month
    method: str
    history: pd.Series  # monthly totals the model was fitted on


def forecast_month(
    df: pd.DataFrame,
    type_: str = EXPENSE,
    today: date | None = None,
    window: int = 12,
    confidence: float = 0.95,
) -> Forecast | None:
    """Total for the running month, from a linear trend over the last ``window`` complete months.

    The running month itself is excluded from fitting because it is incomplete.

    The interval is the OLS *prediction* interval (not the narrower confidence
    interval of the mean): ŷ ± t(n-2) · s · sqrt(1 + 1/n + (x0 - x̄)² / Sxx).
    With fewer than 4 months there are too few degrees of freedom for a trend,
    so the mean ± t · s · sqrt(1 + 1/n) is used instead.
    """
    today = today or date.today()
    current = pd.Period(today, freq="M")
    sub = df[(df["type"] == type_) & (_month(df) < current)]  # the running month is incomplete
    if sub.empty:
        return None
    totals = sub.groupby(_month(sub))["amount"].sum()
    totals = totals.reindex(pd.period_range(totals.index.min(), current - 1, freq="M"), fill_value=0.0)
    totals = totals.iloc[-window:]
    n = len(totals)
    if n < 2:
        return None

    y = totals.to_numpy(dtype=float)
    x = np.arange(n, dtype=float)
    alpha = 1 - confidence

    if n >= 4:
        slope, intercept = np.polyfit(x, y, 1)
        resid = y - (intercept + slope * x)
        s = np.sqrt(resid @ resid / (n - 2))
        x0 = n
        pred = intercept + slope * x0
        sxx = ((x - x.mean()) ** 2).sum()
        se = s * np.sqrt(1 + 1 / n + (x0 - x.mean()) ** 2 / sxx)
        t = stats.t.ppf(1 - alpha / 2, n - 2)
        method = "doğrusal trend (OLS)"
    else:
        slope = 0.0
        pred = y.mean()
        s = y.std(ddof=1)
        se = s * np.sqrt(1 + 1 / n)
        t = stats.t.ppf(1 - alpha / 2, n - 1)
        method = "ortalama (az veri)"

    pred = max(float(pred), 0.0)
    return Forecast(
        month=current,
        prediction=round(pred, 2),
        lower=round(max(pred - t * se, 0.0), 2),
        upper=round(pred + t * se, 2),
        n_months=n,
        slope=round(float(slope), 2),
        method=method,
        history=totals,
    )


# --- anomalies --------------------------------------------------------------

def detect_anomalies(df: pd.DataFrame, threshold: float = 3.5, min_count: int = 5) -> pd.DataFrame:
    """Unusually large expenses, judged within their own category.

    Uses the modified z-score (Iglewicz & Hoaglin): 0.6745 · (x − median) / MAD.
    Median and MAD are robust: a single huge purchase cannot hide itself by
    inflating the mean and standard deviation the way it would with a classic z-score.

    Spending amounts are right-skewed (roughly log-normal), so the score is computed
    on log(amount). On the raw scale ordinary large-but-normal purchases get flagged.
    """
    exp = df[df["type"] == EXPENSE]
    flagged = []
    for _, group in exp.groupby("category"):
        if len(group) < min_count:
            continue
        logs = np.log(group["amount"])
        median = logs.median()
        mad = (logs - median).abs().median()
        if mad == 0:
            continue
        z = 0.6745 * (logs - median) / mad
        hits = group[z > threshold].assign(
            z_score=z[z > threshold].round(2), category_median=round(float(group["amount"].median()), 2)
        )
        flagged.append(hits)
    if not flagged:
        return pd.DataFrame(columns=[*df.columns, "z_score", "category_median"])
    return pd.concat(flagged).sort_values("z_score", ascending=False).reset_index(drop=True)
