"""Import bank statements (CSV) with Turkish number/date formats and keyword-based categorisation."""

from __future__ import annotations

import io
import re

import pandas as pd

from .db import EXPENSE, INCOME

# Lower-case keyword -> category. First match wins, so put specific words first.
KEYWORD_RULES: dict[str, str] = {
    "maaş": "Maaş",
    "maas": "Maaş",
    "salary": "Maaş",
    "kira": "Kira",
    "migros": "Market",
    "a101": "Market",
    "bim": "Market",
    "şok": "Market",
    "carrefour": "Market",
    "market": "Market",
    "getir": "Yeme-İçme",
    "yemeksepeti": "Yeme-İçme",
    "trendyol yemek": "Yeme-İçme",
    "starbucks": "Yeme-İçme",
    "kafe": "Yeme-İçme",
    "restoran": "Yeme-İçme",
    "istanbulkart": "Ulaşım",
    "akbil": "Ulaşım",
    "opet": "Ulaşım",
    "shell": "Ulaşım",
    "uber": "Ulaşım",
    "bitaksi": "Ulaşım",
    "elektrik": "Faturalar",
    "enerjisa": "Faturalar",
    "igdaş": "Faturalar",
    "doğalgaz": "Faturalar",
    "su faturası": "Faturalar",
    "iski": "Faturalar",
    "turkcell": "Faturalar",
    "vodafone": "Faturalar",
    "türk telekom": "Faturalar",
    "internet": "Faturalar",
    "netflix": "Eğlence",
    "spotify": "Eğlence",
    "sinema": "Eğlence",
    "steam": "Eğlence",
    "eczane": "Sağlık",
    "hastane": "Sağlık",
    "zara": "Giyim",
    "lc waikiki": "Giyim",
    "udemy": "Eğitim",
    "kitap": "Eğitim",
}

DATE_CANDIDATES = ("tarih", "işlem tarihi", "islem tarihi", "date")
AMOUNT_CANDIDATES = ("tutar", "miktar", "amount", "tutar (tl)")
DESC_CANDIDATES = ("açıklama", "aciklama", "description", "işlem", "islem")


def parse_amount(text) -> float | None:
    """'-1.234,50 TL' -> -1234.5, '₺299' -> 299.0, '1,234.50' -> 1234.5."""
    if text is None or (isinstance(text, float) and pd.isna(text)):
        return None
    if isinstance(text, (int, float)):
        return float(text)
    s = str(text).strip()
    negative = s.startswith("-") or s.endswith("-") or (s.startswith("(") and s.endswith(")"))
    s = re.sub(r"[^\d.,]", "", s)
    if not s:
        return None
    if "." in s and "," in s:
        thousands, decimal = (".", ",") if s.rfind(",") > s.rfind(".") else (",", ".")
        s = s.replace(thousands, "").replace(decimal, ".")
    elif "," in s:
        s = s.replace(",", ".")
    elif s.count(".") > 1 or re.fullmatch(r"\d{1,3}\.\d{3}", s):
        s = s.replace(".", "")  # '1.234' is one thousand two hundred thirty-four in Turkish
    try:
        value = float(s)
    except ValueError:
        return None
    return -value if negative else value


_FOLD = str.maketrans("ıİşŞğĞüÜöÖçÇ", "iissgguuoocc")


def fold(text: str) -> str:
    """Case- and accent-insensitive form: 'KİRA ÖDEMESİ' and 'kira odemesi' both become 'kira odemesi'.

    Python's str.lower() turns 'İ' into 'i' + a combining dot, so 'KİRA'.lower() != 'kira';
    banks also often drop Turkish letters entirely. Folding to ASCII handles both.
    """
    return str(text).translate(_FOLD).lower()


def guess_category(description: str, type_: str, rules: dict[str, str] | None = None) -> str:
    text = fold(description)
    for keyword, category in (rules or KEYWORD_RULES).items():
        if re.search(rf"\b{re.escape(fold(keyword))}\b", text):
            if (category in ("Maaş", "Ek Gelir")) == (type_ == INCOME):
                return category
    return "Ek Gelir" if type_ == INCOME else "Diğer"


def _find_column(columns, candidates) -> str | None:
    lowered = {c.strip().lower(): c for c in columns}
    for cand in candidates:
        if cand in lowered:
            return lowered[cand]
    return None


def read_csv(data: bytes | str) -> pd.DataFrame:
    """Read a CSV whose separator (',' or ';') and encoding (UTF-8 / Windows-1254) are unknown."""
    raw = data if isinstance(data, bytes) else data.encode("utf-8")
    for encoding in ("utf-8-sig", "cp1254"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    return pd.read_csv(io.StringIO(text), sep=None, engine="python", dtype=str)


def detect_columns(df: pd.DataFrame) -> dict[str, str | None]:
    return {
        "date": _find_column(df.columns, DATE_CANDIDATES),
        "amount": _find_column(df.columns, AMOUNT_CANDIDATES),
        "description": _find_column(df.columns, DESC_CANDIDATES),
    }


def normalize(df: pd.DataFrame, date_col: str, amount_col: str, desc_col: str | None) -> tuple[pd.DataFrame, int]:
    """Statement rows -> (date, amount>0, type, description, category). Returns (rows, skipped).

    Negative amounts are expenses, positive amounts are income (bank statement convention).
    """
    out = pd.DataFrame(
        {
            "date": pd.to_datetime(df[date_col].str.strip(), dayfirst=True, errors="coerce", format="mixed"),
            "signed": df[amount_col].map(parse_amount),
            "description": df[desc_col].fillna("").astype(str).str.strip() if desc_col else "",
        }
    )
    valid = out["date"].notna() & out["signed"].notna() & (out["signed"] != 0)
    skipped = int((~valid).sum())
    out = out[valid].copy()
    out["type"] = (out["signed"] > 0).map({True: INCOME, False: EXPENSE})
    out["amount"] = out["signed"].abs().round(2)
    out["category"] = [guess_category(d, t) for d, t in zip(out["description"], out["type"])]
    return out[["date", "amount", "type", "category", "description"]].reset_index(drop=True), skipped
