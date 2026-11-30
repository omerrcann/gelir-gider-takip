"""SQLite data layer (CRUD).

Money is stored as integer *kuruş* (1 TL = 100 kuruş). Floats cannot represent
0.10 exactly, so summing thousands of float amounts drifts; integers do not.
The public API takes and returns TL as float; conversion happens only here.
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime
from pathlib import Path

import pandas as pd

INCOME, EXPENSE = "gelir", "gider"
TYPES = (INCOME, EXPENSE)

DEFAULT_CATEGORIES = [
    ("Maaş", INCOME),
    ("Ek Gelir", INCOME),
    ("Kira", EXPENSE),
    ("Market", EXPENSE),
    ("Yeme-İçme", EXPENSE),
    ("Ulaşım", EXPENSE),
    ("Faturalar", EXPENSE),
    ("Eğlence", EXPENSE),
    ("Sağlık", EXPENSE),
    ("Giyim", EXPENSE),
    ("Eğitim", EXPENSE),
    ("Diğer", EXPENSE),
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS categories (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    name  TEXT NOT NULL,
    type  TEXT NOT NULL CHECK (type IN ('gelir', 'gider')),
    UNIQUE (name, type)
);
CREATE TABLE IF NOT EXISTS transactions (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    date         TEXT NOT NULL,                       -- ISO yyyy-mm-dd
    amount_kurus INTEGER NOT NULL CHECK (amount_kurus > 0),
    type         TEXT NOT NULL CHECK (type IN ('gelir', 'gider')),
    category_id  INTEGER NOT NULL REFERENCES categories(id),
    description  TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_tx_date ON transactions(date);
CREATE TABLE IF NOT EXISTS budgets (
    category_id        INTEGER PRIMARY KEY REFERENCES categories(id) ON DELETE CASCADE,
    monthly_limit_kurus INTEGER NOT NULL CHECK (monthly_limit_kurus > 0)
);
"""


class ValidationError(ValueError):
    pass


def to_kurus(tl: float) -> int:
    return int(round(float(tl) * 100))


def to_tl(kurus: int) -> float:
    return kurus / 100


def _iso(d: date | datetime | str) -> str:
    if isinstance(d, datetime):
        return d.date().isoformat()
    if isinstance(d, date):
        return d.isoformat()
    try:
        return date.fromisoformat(str(d)[:10]).isoformat()
    except ValueError as exc:
        raise ValidationError(f"Geçersiz tarih: {d!r}") from exc


def connect(path: str | Path = "data/finance.db") -> sqlite3.Connection:
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    if conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0] == 0:
        with conn:
            conn.executemany("INSERT INTO categories (name, type) VALUES (?, ?)", DEFAULT_CATEGORIES)
    return conn


# --- categories -------------------------------------------------------------

def list_categories(conn: sqlite3.Connection, type_: str | None = None) -> pd.DataFrame:
    sql = "SELECT id, name, type FROM categories"
    params: tuple = ()
    if type_:
        sql += " WHERE type = ?"
        params = (type_,)
    return pd.read_sql_query(sql + " ORDER BY type, id", conn, params=params)


def add_category(conn: sqlite3.Connection, name: str, type_: str) -> int:
    name = name.strip()
    if not name:
        raise ValidationError("Kategori adı boş olamaz.")
    if type_ not in TYPES:
        raise ValidationError(f"Tür 'gelir' ya da 'gider' olmalı, '{type_}' verildi.")
    try:
        with conn:
            return conn.execute("INSERT INTO categories (name, type) VALUES (?, ?)", (name, type_)).lastrowid
    except sqlite3.IntegrityError as exc:
        raise ValidationError(f"'{name}' kategorisi zaten var.") from exc


def category_id(conn: sqlite3.Connection, name: str, type_: str) -> int | None:
    row = conn.execute("SELECT id FROM categories WHERE name = ? AND type = ?", (name, type_)).fetchone()
    return row["id"] if row else None


# --- transactions -----------------------------------------------------------

def _validate(amount: float, type_: str, category: int, conn: sqlite3.Connection) -> None:
    if amount is None or float(amount) <= 0:
        raise ValidationError("Tutar sıfırdan büyük olmalı.")
    if type_ not in TYPES:
        raise ValidationError(f"Tür 'gelir' ya da 'gider' olmalı, '{type_}' verildi.")
    row = conn.execute("SELECT type FROM categories WHERE id = ?", (category,)).fetchone()
    if row is None:
        raise ValidationError("Kategori bulunamadı.")
    if row["type"] != type_:
        raise ValidationError("Kategori türü ile işlem türü uyuşmuyor.")


def add_transaction(
    conn: sqlite3.Connection,
    when: date | str,
    amount: float,
    type_: str,
    category: int,
    description: str = "",
) -> int:
    _validate(amount, type_, category, conn)
    with conn:
        return conn.execute(
            "INSERT INTO transactions (date, amount_kurus, type, category_id, description) VALUES (?, ?, ?, ?, ?)",
            (_iso(when), to_kurus(amount), type_, category, description.strip()),
        ).lastrowid


def add_transactions(conn: sqlite3.Connection, rows: list[dict]) -> int:
    """Bulk insert in one transaction: either all rows go in or none do."""
    for r in rows:
        _validate(r["amount"], r["type"], r["category_id"], conn)
    with conn:
        conn.executemany(
            "INSERT INTO transactions (date, amount_kurus, type, category_id, description) VALUES (?, ?, ?, ?, ?)",
            [
                (_iso(r["date"]), to_kurus(r["amount"]), r["type"], r["category_id"], str(r.get("description", "")).strip())
                for r in rows
            ],
        )
    return len(rows)


def update_transaction(
    conn: sqlite3.Connection,
    tx_id: int,
    when: date | str,
    amount: float,
    type_: str,
    category: int,
    description: str = "",
) -> None:
    _validate(amount, type_, category, conn)
    with conn:
        cur = conn.execute(
            """UPDATE transactions SET date = ?, amount_kurus = ?, type = ?, category_id = ?, description = ?
               WHERE id = ?""",
            (_iso(when), to_kurus(amount), type_, category, description.strip(), tx_id),
        )
    if cur.rowcount == 0:
        raise ValidationError(f"#{tx_id} numaralı işlem bulunamadı.")


def delete_transaction(conn: sqlite3.Connection, tx_id: int) -> None:
    with conn:
        conn.execute("DELETE FROM transactions WHERE id = ?", (tx_id,))


def list_transactions(
    conn: sqlite3.Connection,
    start: date | str | None = None,
    end: date | str | None = None,
    type_: str | None = None,
) -> pd.DataFrame:
    """Transactions joined with category names; ``date`` is a datetime column, ``amount`` is TL."""
    where, params = [], []
    if start:
        where.append("t.date >= ?")
        params.append(_iso(start))
    if end:
        where.append("t.date <= ?")
        params.append(_iso(end))
    if type_:
        where.append("t.type = ?")
        params.append(type_)
    sql = """SELECT t.id, t.date, t.amount_kurus / 100.0 AS amount, t.type,
                    c.name AS category, t.category_id, t.description
             FROM transactions t JOIN categories c ON c.id = t.category_id"""
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY t.date DESC, t.id DESC"
    df = pd.read_sql_query(sql, conn, params=params)
    df["date"] = pd.to_datetime(df["date"])
    return df


def count_transactions(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]


# --- budgets ----------------------------------------------------------------

def set_budget(conn: sqlite3.Connection, category: int, monthly_limit: float | None) -> None:
    """Set a monthly limit for an expense category; ``None`` or 0 removes it."""
    with conn:
        if not monthly_limit or monthly_limit <= 0:
            conn.execute("DELETE FROM budgets WHERE category_id = ?", (category,))
            return
        row = conn.execute("SELECT type FROM categories WHERE id = ?", (category,)).fetchone()
        if row is None or row["type"] != EXPENSE:
            raise ValidationError("Bütçe yalnızca gider kategorilerine konabilir.")
        conn.execute(
            """INSERT INTO budgets (category_id, monthly_limit_kurus) VALUES (?, ?)
               ON CONFLICT(category_id) DO UPDATE SET monthly_limit_kurus = excluded.monthly_limit_kurus""",
            (category, to_kurus(monthly_limit)),
        )


def list_budgets(conn: sqlite3.Connection) -> pd.DataFrame:
    return pd.read_sql_query(
        """SELECT c.id AS category_id, c.name AS category, b.monthly_limit_kurus / 100.0 AS monthly_limit
           FROM budgets b JOIN categories c ON c.id = b.category_id ORDER BY c.id""",
        conn,
    )


def clear_all(conn: sqlite3.Connection) -> None:
    with conn:
        conn.execute("DELETE FROM transactions")
        conn.execute("DELETE FROM budgets")
