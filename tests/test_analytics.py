from datetime import date

import numpy as np
import pandas as pd
import pytest

from finance import analytics as a
from finance import demo


def make(rows):
    df = pd.DataFrame(rows, columns=["date", "amount", "type", "category"])
    df["date"] = pd.to_datetime(df["date"])
    return df


def test_monthly_summary_fills_gaps():
    df = make(
        [
            ("2026-01-05", 1000, "gelir", "Maaş"),
            ("2026-01-10", 400, "gider", "Market"),
            ("2026-03-02", 300, "gider", "Market"),  # February has no activity
        ]
    )
    s = a.monthly_summary(df)
    assert [str(p) for p in s.index] == ["2026-01", "2026-02", "2026-03"]
    assert s.loc[pd.Period("2026-01"), "net"] == 600
    assert s.loc[pd.Period("2026-01"), "tasarruf_orani"] == 0.6
    assert s.loc[pd.Period("2026-02"), "gider"] == 0
    assert np.isnan(s.loc[pd.Period("2026-03"), "tasarruf_orani"])  # no income -> undefined, not inf


def test_category_breakdown():
    df = make([("2026-01-01", 300, "gider", "Market"), ("2026-01-02", 100, "gider", "Ulaşım"), ("2026-01-03", 9, "gelir", "Maaş")])
    b = a.category_breakdown(df)
    assert list(b["category"]) == ["Market", "Ulaşım"]
    assert list(b["share"]) == [0.75, 0.25]


BUDGETS = pd.DataFrame({"category": ["Market", "Kira", "Ulaşım"], "monthly_limit": [1000.0, 15000.0, 1000.0]})


def test_budget_status_and_projection():
    nov = pd.Period("2026-11", freq="M")
    rows = [("2026-11-01", 15000, "gider", "Kira")]  # one-off: must NOT be extrapolated
    rows += [(f"2026-11-0{d}", 100, "gider", "Market") for d in range(1, 6)]  # 500 in 10 days, 5 tx
    rows += [("2026-11-02", 1200, "gider", "Ulaşım")]
    s = a.budget_status(make(rows), BUDGETS, nov, today=date(2026, 11, 10)).set_index("category")

    assert s.loc["Ulaşım", "status"] == a.OVER
    # Market: 50 % used, but 500/10 days x 30 = 1500 > 1000 -> warn
    assert s.loc["Market", "projected"] == 1500 and s.loc["Market", "status"] == a.WARN
    # Kira: spent == limit, single payment -> projection equals spent
    assert s.loc["Kira", "projected"] == 15000
    assert list(s.index) == ["Ulaşım", "Kira", "Market"]  # over first, then by ratio


def test_budget_status_past_month_has_no_projection():
    rows = [(f"2026-10-0{d}", 100, "gider", "Market") for d in range(1, 6)]
    s = a.budget_status(make(rows), BUDGETS, pd.Period("2026-10", "M"), today=date(2026, 11, 10)).set_index("category")
    assert s.loc["Market", "projected"] == 500 and s.loc["Market", "status"] == a.OK


def test_forecast_recovers_linear_trend():
    # expense = 10_000 + 500 * month_index, exactly linear -> zero-width interval
    months = pd.period_range("2026-01", "2026-10", freq="M")
    rows = [(p.to_timestamp() + pd.Timedelta(days=4), 10_000 + 500 * i, "gider", "Market") for i, p in enumerate(months)]
    fc = a.forecast_month(make(rows), today=date(2026, 11, 15))
    assert fc.month == pd.Period("2026-11", "M")
    assert fc.method.startswith("doğrusal")
    assert fc.prediction == pytest.approx(15_000)
    assert fc.slope == pytest.approx(500)
    assert fc.upper - fc.lower == pytest.approx(0, abs=1e-6)


def test_forecast_interval_covers_noisy_truth():
    rng = np.random.default_rng(0)
    months = pd.period_range("2025-11", "2026-10", freq="M")
    rows = [(p.to_timestamp(), 20_000 + 300 * i + rng.normal(0, 800), "gider", "Market") for i, p in enumerate(months)]
    fc = a.forecast_month(make(rows), today=date(2026, 11, 1))
    assert fc.lower < 20_000 + 300 * 12 < fc.upper
    assert fc.upper - fc.lower > 2 * 800  # an honest interval is wider than the noise


def test_forecast_ignores_running_month_and_needs_data():
    df = make([("2026-11-01", 99_999, "gider", "Market")])
    assert a.forecast_month(df, today=date(2026, 11, 20)) is None
    two = make([("2026-09-01", 100, "gider", "M"), ("2026-10-01", 200, "gider", "M")])
    fc = a.forecast_month(two, today=date(2026, 11, 1))
    assert fc.method.startswith("ortalama") and fc.prediction == 150


def test_anomalies_robust():
    rows = [(f"2026-01-{d:02d}", amt, "gider", "Market") for d, amt in enumerate([500, 520, 480, 610, 450, 530, 560, 4800], 1)]
    rows += [("2026-01-01", 100, "gider", "Kira")] * 3  # too few to judge
    out = a.detect_anomalies(make(rows))
    assert list(out["amount"]) == [4800]
    assert out.loc[0, "z_score"] > 3.5


def test_demo_data_is_reproducible_and_finds_planted_outliers():
    today = date(2026, 11, 30)
    d1, d2 = demo.generate(today=today), demo.generate(today=today)
    pd.testing.assert_frame_equal(d1, d2)
    d1["date"] = pd.to_datetime(d1["date"])
    found = set(a.detect_anomalies(d1)["amount"])
    assert {4800.0, 3200.0} <= found
