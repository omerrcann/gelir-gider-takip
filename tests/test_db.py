import pytest

from finance import db


@pytest.fixture
def conn():
    return db.connect(":memory:")


def cid(conn, name, type_=db.EXPENSE):
    return db.category_id(conn, name, type_)


def test_default_categories(conn):
    cats = db.list_categories(conn)
    assert {"Maaş", "Market", "Kira"} <= set(cats["name"])
    assert set(db.list_categories(conn, db.INCOME)["name"]) == {"Maaş", "Ek Gelir"}


def test_crud_roundtrip(conn):
    tx = db.add_transaction(conn, "2026-11-03", 842.35, db.EXPENSE, cid(conn, "Market"), " Migros ")
    df = db.list_transactions(conn)
    assert len(df) == 1
    row = df.iloc[0]
    assert row["amount"] == 842.35 and row["category"] == "Market" and row["description"] == "Migros"

    db.update_transaction(conn, tx, "2026-11-04", 900, db.EXPENSE, cid(conn, "Yeme-İçme"), "Kafe")
    row = db.list_transactions(conn).iloc[0]
    assert (row["amount"], row["category"], str(row["date"].date())) == (900.0, "Yeme-İçme", "2026-11-04")

    db.delete_transaction(conn, tx)
    assert db.count_transactions(conn) == 0


def test_money_is_exact(conn):
    # 0.1 + 0.2 != 0.3 with floats; stored as kuruş the sum is exact.
    for amount in [0.1, 0.2] * 500:
        db.add_transaction(conn, "2026-01-01", amount, db.EXPENSE, cid(conn, "Diğer"))
    total = conn.execute("SELECT SUM(amount_kurus) FROM transactions").fetchone()[0]
    assert total == 15_000  # 150.00 TL


@pytest.mark.parametrize(
    "amount, type_, category, message",
    [
        (0, db.EXPENSE, "Market", "sıfırdan büyük"),
        (-5, db.EXPENSE, "Market", "sıfırdan büyük"),
        (100, db.INCOME, "Market", "uyuşmuyor"),  # income in an expense category
    ],
)
def test_validation(conn, amount, type_, category, message):
    with pytest.raises(db.ValidationError, match=message):
        db.add_transaction(conn, "2026-01-01", amount, type_, cid(conn, category))


def test_bad_date(conn):
    with pytest.raises(db.ValidationError, match="tarih"):
        db.add_transaction(conn, "31.13.2026", 10, db.EXPENSE, cid(conn, "Market"))


def test_bulk_insert_is_atomic(conn):
    good = dict(date="2026-01-01", amount=10, type=db.EXPENSE, category_id=cid(conn, "Market"))
    bad = dict(good, amount=-1)
    with pytest.raises(db.ValidationError):
        db.add_transactions(conn, [good, bad])
    assert db.count_transactions(conn) == 0


def test_filters(conn):
    db.add_transaction(conn, "2026-10-01", 50_000, db.INCOME, cid(conn, "Maaş", db.INCOME))
    db.add_transaction(conn, "2026-11-01", 100, db.EXPENSE, cid(conn, "Market"))
    assert len(db.list_transactions(conn, start="2026-11-01")) == 1
    assert len(db.list_transactions(conn, type_=db.INCOME)) == 1


def test_budgets(conn):
    db.set_budget(conn, cid(conn, "Market"), 5000)
    db.set_budget(conn, cid(conn, "Market"), 6000)  # upsert
    b = db.list_budgets(conn)
    assert b.to_dict("records") == [{"category_id": cid(conn, "Market"), "category": "Market", "monthly_limit": 6000.0}]
    db.set_budget(conn, cid(conn, "Market"), 0)
    assert db.list_budgets(conn).empty
    with pytest.raises(db.ValidationError):
        db.set_budget(conn, cid(conn, "Maaş", db.INCOME), 100)


def test_duplicate_category(conn):
    db.add_category(conn, "Evcil Hayvan", db.EXPENSE)
    with pytest.raises(db.ValidationError, match="zaten var"):
        db.add_category(conn, "Evcil Hayvan", db.EXPENSE)
