from __future__ import annotations

import re

from .models import Product


INTERNATIONAL = {"XXS", "XS", "S", "M", "L", "XL", "XXL", "2XL", "XXXL", "3XL", "4XL"}
MEN_NUMERIC = {"40", "42", "44", "46", "48", "50", "52", "54", "56", "58", "60"}
WOMEN_NUMERIC = {"34", "36", "38", "40", "42", "44", "46", "48", "50", "52"}
KIDS_AGE = {"3A", "4A", "5A", "6A", "7A", "8A", "9A", "10A", "11A", "12A", "14A", "16A"}
KIDS_HEIGHT = {
    "92", "98", "104", "110", "116", "122", "128", "134", "140", "146", "152", "158", "164", "170", "176"
}
BABY = {"3M", "6M", "9M", "12M", "18M", "24M"}
ONE_SIZE = {"TU", "OS", "ONE SIZE", "TAGLIA UNICA"}
COMPACT_KIDS_RANGES = {
    "34": "3/4A",
    "45": "4/5A",
    "56": "5/6A",
    "67": "6/7A",
    "78": "7/8A",
    "89": "8/9A",
    "910": "9/10A",
    "1011": "10/11A",
    "1112": "11/12A",
    "1213": "12/13A",
    "1314": "13/14A",
    "1516": "15/16A",
}

SIZE_TOKEN_RE = re.compile(
    r"""
    \b(
        taglia\ unica|one\ size|
        xxxl|xxxl|xxl|2xl|3xl|4xl|xxs|xs|xl|tu|os|s|m|l|
        \d{1,2}\s*[/-]\s*\d{1,2}\s*a?|
        \d{1,2}\s*a|
        \d{1,2}\s*m|
        \d{2,4}
    )\b
    """,
    re.I | re.X,
)


def normalize_size(value: str) -> str:
    raw = re.sub(r"\s+", " ", str(value or "").strip())
    if not raw:
        return ""

    upper = raw.upper().replace("ANNI", "A").replace(" ", "")
    upper = upper.replace("TAGLIAUNICA", "TAGLIA UNICA").replace("ONESIZE", "ONE SIZE")

    if upper in {"TU", "TAGLIAUNICA", "TAGLIA UNICA"}:
        return "TU"
    if raw.upper().strip() in ONE_SIZE or upper == "ONESIZE":
        return "OS"
    if upper == "XXXL":
        return "3XL"
    if upper in INTERNATIONAL:
        return upper
    if upper in BABY:
        return upper
    if upper in KIDS_AGE:
        return upper
    if upper in KIDS_HEIGHT:
        return upper
    if upper in MEN_NUMERIC or upper in WOMEN_NUMERIC:
        return upper
    if upper in COMPACT_KIDS_RANGES:
        return COMPACT_KIDS_RANGES[upper]

    range_match = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})A?", upper)
    if range_match:
        start, end = range_match.groups()
        if _valid_kids_range(start, end):
            return f"{int(start)}/{int(end)}A"

    return ""


def normalize_context_size(value: str) -> str:
    normalized = normalize_size(value)
    if normalized:
        return normalized

    raw = re.sub(r"\s+", " ", str(value or "").strip())
    if not raw:
        return ""
    upper = raw.upper().replace(",", ".")

    if re.fullmatch(r"\d{1,2}(?:\.\d)?", upper):
        return upper
    if re.fullmatch(r"\d{1,3}/\d{1,3}A?", upper):
        return upper if upper.endswith("A") else upper
    if re.fullmatch(r"\d{1,3}-\d{1,3}A?", upper):
        return upper.replace("-", "/")
    if re.fullmatch(r"[A-Z]{1,4}\d{0,2}", upper) and any(ch.isdigit() for ch in upper):
        return upper
    return raw


def extract_sizes(text: str) -> list[str]:
    scoped = _size_scope(text)
    found: list[str] = []
    for match in SIZE_TOKEN_RE.finditer(scoped):
        size = normalize_size(match.group(1))
        if size and size not in found:
            found.append(size)
    return found


def strip_sizes(text: str) -> str:
    return SIZE_TOKEN_RE.sub("", text)


def normalize_product_sizes(products: list[Product]) -> None:
    for product in products:
        normalized = []
        for variant in product.variants:
            variant.size = normalize_context_size(variant.size) or str(variant.size or "").strip() or "TU"
            normalized.append(variant)
        product.variants = normalized


def _size_scope(text: str) -> str:
    match = re.search(r"\b(?:taglie?|size|misure?)\b(.+)", text, re.I)
    if not match:
        return text
    scoped = match.group(1)
    stop = re.search(r"\b(?:qty|qta|quantita|quantità|prezzo|price|costo|cost|ean|barcode)\b", scoped, re.I)
    return scoped[: stop.start()] if stop else scoped


def _valid_kids_range(start: str, end: str) -> bool:
    a = int(start)
    b = int(end)
    return 3 <= a < b <= 16 and b - a <= 2
