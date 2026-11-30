"""Smoke tests: every page renders without raising, on an empty and on a demo database."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from finance import db, demo

ROOT = Path(__file__).parents[1]
PAGES = sorted((ROOT / "views").glob("*.py"))


@pytest.fixture(params=["empty", "demo"])
def database(request, tmp_path, monkeypatch):
    path = tmp_path / "test.db"
    conn = db.connect(path)
    if request.param == "demo":
        demo.load_into(conn)
    conn.close()
    monkeypatch.setenv("FINANCE_DB", str(path))
    monkeypatch.chdir(ROOT)
    return request.param


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.stem)
def test_page_renders(page, database):
    from finance.ui import get_conn

    get_conn.clear()  # cache_resource would otherwise reuse the previous test's database
    at = AppTest.from_file(str(page), default_timeout=30).run()
    assert not at.exception, at.exception


def test_add_transaction_form(tmp_path, monkeypatch):
    from finance.ui import get_conn

    monkeypatch.setenv("FINANCE_DB", str(tmp_path / "t.db"))
    monkeypatch.chdir(ROOT)
    get_conn.clear()
    at = AppTest.from_file(str(ROOT / "views" / "add.py")).run()
    at.number_input[0].set_value(842.35)
    at.text_input[0].input("Migros")
    at.button[0].click().run()
    assert not at.exception
    assert any("kaydedildi" in s.value for s in at.success)
    rows = db.list_transactions(db.connect(tmp_path / "t.db"))
    assert rows.iloc[0][["amount", "category", "description"]].tolist() == [842.35, "Kira", "Migros"]
