from pathlib import Path

import pytest

from finance import importer

SAMPLE = Path(__file__).parents[1] / "examples" / "ornek_ekstre.csv"


@pytest.mark.parametrize(
    "text, expected",
    [
        ("-1.234,50", -1234.5),
        ("1.234,50 TL", 1234.5),
        ("₺299", 299.0),
        ("1,234.50", 1234.5),
        ("149,90", 149.9),
        ("1.234", 1234.0),  # Turkish thousands separator, not 1.234
        ("12.5", 12.5),
        ("(250,00)", -250.0),
        ("", None),
        (None, None),
        ("abc", None),
    ],
)
def test_parse_amount(text, expected):
    assert importer.parse_amount(text) == expected


@pytest.mark.parametrize(
    "desc, type_, expected",
    [
        ("MIGROS KADIKOY", "gider", "Market"),
        ("KİRA ÖDEMESİ", "gider", "Kira"),  # Turkish dotted capital I
        ("MAAŞ ÖDEMESİ", "gelir", "Maaş"),
        ("MAAS", "gelir", "Maaş"),
        ("BIMBO LTD", "gider", "Diğer"),  # 'bim' must match whole words only
        ("Sokak lezzetleri", "gider", "Diğer"),  # 'şok' -> 'sok' must not match 'sokak'
        ("HAVALE", "gelir", "Ek Gelir"),
        ("maaş iadesi", "gider", "Diğer"),  # income keyword on an expense is ignored
    ],
)
def test_guess_category(desc, type_, expected):
    assert importer.guess_category(desc, type_) == expected


def test_sample_statement_end_to_end():
    raw = importer.read_csv(SAMPLE.read_bytes())
    cols = importer.detect_columns(raw)
    assert cols == {"date": "Tarih", "amount": "Tutar", "description": "Açıklama"}
    rows, skipped = importer.normalize(raw, cols["date"], cols["amount"], cols["description"])
    assert skipped == 0 and len(rows) == 17
    assert (rows["amount"] > 0).all()
    assert rows.loc[0, ["type", "category", "amount"]].tolist() == ["gelir", "Maaş", 50000.0]
    assert rows.loc[0, "date"].strftime("%Y-%m-%d") == "2026-11-01"  # day-first
    assert rows.loc[1, "category"] == "Kira"
    assert rows.iloc[-1]["category"] == "Diğer"


def test_cp1254_and_bad_rows():
    text = "tarih,tutar,açıklama\n05.01.2026,-100,ŞOK MARKET\nxx,-5,bad date\n06.01.2026,,empty\n"
    raw = importer.read_csv(text.encode("cp1254"))
    rows, skipped = importer.normalize(raw, "tarih", "tutar", "açıklama")
    assert skipped == 2
    assert rows.loc[0, "category"] == "Market"
