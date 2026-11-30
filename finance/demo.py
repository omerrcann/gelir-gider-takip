"""Realistic, reproducible demo data so the app can be explored without real finances."""

from __future__ import annotations

import calendar
from datetime import date

import numpy as np
import pandas as pd

from . import db

# category -> (times per month, typical amount TL, spread)
VARIABLE = {
    "Market": (7, 650, 0.35),
    "Yeme-İçme": (9, 320, 0.45),
    "Ulaşım": (6, 180, 0.40),
    "Eğlence": (2, 450, 0.50),
    "Giyim": (0.6, 1400, 0.40),
    "Sağlık": (0.5, 600, 0.50),
    "Eğitim": (0.4, 900, 0.30),
    "Diğer": (1.5, 350, 0.60),
}

DESCRIPTIONS = {
    "Market": ["Migros", "A101", "BİM", "Şok Market", "Carrefour"],
    "Yeme-İçme": ["Yemeksepeti", "Starbucks", "Öğle yemeği", "Kafe", "Getir"],
    "Ulaşım": ["İstanbulkart dolum", "Opet yakıt", "BiTaksi", "Uber"],
    "Eğlence": ["Sinema", "Konser bileti", "Steam", "Bowling"],
    "Giyim": ["Zara", "LC Waikiki", "Ayakkabı"],
    "Sağlık": ["Eczane", "Diş hekimi", "Hastane"],
    "Eğitim": ["Udemy kursu", "Kitap", "Sertifika sınavı"],
    "Diğer": ["Hediye", "Kırtasiye", "Ev eşyası", "Bağış"],
}


def generate(today: date | None = None, months: int = 12, seed: int = 42) -> pd.DataFrame:
    """Return demo transactions: a salary with a mid-year raise, fixed bills and
    log-normally distributed daily spending with a slow upward drift (inflation)."""
    today = today or date.today()
    rng = np.random.default_rng(seed)
    start = pd.Period(today, freq="M") - (months - 1)
    rows: list[dict] = []

    def add(d: date, amount: float, type_: str, category: str, description: str) -> None:
        if d <= today:
            rows.append(dict(date=d, amount=round(float(amount), 2), type=type_, category=category, description=description))

    for i in range(months):
        p = start + i
        last_day = calendar.monthrange(p.year, p.month)[1]
        day = lambda d: date(p.year, p.month, min(d, last_day))  # noqa: E731
        inflation = 1 + 0.025 * i  # ~2.5 % per month

        salary = 42_000 if i < months // 2 else 50_000
        add(day(1), salary, db.INCOME, "Maaş", "Maaş ödemesi")
        if rng.random() < 0.35:
            add(day(int(rng.integers(5, 28))), rng.choice([2_500, 4_000, 6_000]), db.INCOME, "Ek Gelir", "Freelance proje")

        add(day(2), 15_000 if i < months // 2 else 17_500, db.EXPENSE, "Kira", "Ev kirası")
        add(day(10), 850 * inflation * rng.uniform(0.8, 1.3), db.EXPENSE, "Faturalar", "Elektrik faturası")
        add(day(12), 600 * inflation * rng.uniform(0.6, 1.6), db.EXPENSE, "Faturalar", "İGDAŞ doğalgaz")
        add(day(15), 450 * inflation, db.EXPENSE, "Faturalar", "Turkcell internet")
        add(day(20), 230, db.EXPENSE, "Eğlence", "Netflix")

        for category, (per_month, typical, spread) in VARIABLE.items():
            for _ in range(rng.poisson(per_month)):
                amount = rng.lognormal(np.log(typical * inflation), spread)
                add(day(int(rng.integers(1, last_day + 1))), amount, db.EXPENSE, category, str(rng.choice(DESCRIPTIONS[category])))

    # Two deliberate outliers so anomaly detection has something to find.
    for months_ago, category, amount, desc in [(2, "Market", 4_800, "Migros toplu alışveriş"), (5, "Yeme-İçme", 3_200, "Doğum günü yemeği")]:
        p = pd.Period(today, freq="M") - months_ago
        add(date(p.year, p.month, 14), amount, db.EXPENSE, category, desc)

    return pd.DataFrame(rows).sort_values("date").reset_index(drop=True)


DEMO_BUDGETS = {"Market": 6_500, "Yeme-İçme": 3_500, "Ulaşım": 1_400, "Eğlence": 1_500, "Faturalar": 2_600}


def load_into(conn, today: date | None = None, seed: int = 42) -> int:
    """Replace everything in the database with demo data. Returns number of rows."""
    df = generate(today=today, seed=seed)
    db.clear_all(conn)
    ids = {(r.name, r.type): r.id for r in db.list_categories(conn).itertuples()}
    rows = [
        dict(date=r.date, amount=r.amount, type=r.type, category_id=ids[(r.category, r.type)], description=r.description)
        for r in df.itertuples()
    ]
    db.add_transactions(conn, rows)
    for name, limit in DEMO_BUDGETS.items():
        db.set_budget(conn, ids[(name, db.EXPENSE)], limit)
    return len(rows)
