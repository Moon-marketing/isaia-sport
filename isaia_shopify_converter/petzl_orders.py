from __future__ import annotations

import re
from pathlib import Path

import pdfplumber

from .extractors import extract_document
from .models import Product, Variant


PETZL_CODE_RE = re.compile(r"^[A-Z]{1,2}\d{3}[A-Z0-9]*$")
TECH_SIZE_RE = re.compile(r"^(?:XS|S|M|L|XL|XXL|S/M|M/L|L/XL|\d{2}CM|\d{2,3}CM)$", re.I)
COLOR_PHRASES = [
    "BLACK / GRAY",
    "SMOKED BLUE / BROWN",
    "BLACK/ORANGE",
    "DESERT GREEN",
    "JUNGLE GREEN",
    "ATLANTIC BLUE",
    "JADE GREEN",
    "LIGHT BLUE",
    "SMOKED BLUE",
    "BLACK",
    "BLUE",
    "BROWN",
    "GRAY",
    "GREEN",
    "ORANGE",
    "RED",
    "VIOLET",
    "WHITE",
    "YELLOW",
]


def parse_petzl_order(path: Path) -> list[Product]:
    doc = extract_document(path)
    marker = f"{path.name}\n{doc.text}".lower()
    if "petzl" not in marker or "codice prodotto" not in marker:
        return []
    products = parse_petzl_order_words(path)
    return products if len(products) >= 3 else []


def parse_petzl_order_words(path: Path) -> list[Product]:
    grouped: dict[str, Product] = {}
    order: list[str] = []

    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            words = page.extract_words(x_tolerance=1, y_tolerance=3, keep_blank_chars=False, use_text_flow=False)
            for row in _group_words_by_row(words):
                parsed = _parse_product_row(row)
                if not parsed:
                    continue
                title, color, size, code, qty, unit_price = parsed
                key = title.lower()
                if key not in grouped:
                    grouped[key] = Product(
                        title=title,
                        vendor="Petzl",
                        sku=code,
                        color=color,
                        product_type=_infer_product_type(title),
                        variants=[],
                    )
                    order.append(key)
                _add_variant(
                    grouped[key],
                    Variant(
                        size=size,
                        color=color,
                        quantity=qty,
                        sku=_variant_sku(code, size, color),
                        price=unit_price,
                        cost=unit_price,
                    ),
                )

    return [grouped[key] for key in order]


def _add_variant(product: Product, variant: Variant) -> None:
    for existing in product.variants:
        if existing.size == variant.size and existing.color == variant.color:
            existing.quantity += variant.quantity
            if variant.sku and variant.sku not in existing.sku.split("+"):
                existing.sku = f"{existing.sku}+{variant.sku}" if existing.sku else variant.sku
            return
    product.variants.append(variant)


def _parse_product_row(row: list[dict]) -> tuple[str, str, str, str, int, str] | None:
    if not row or not PETZL_CODE_RE.fullmatch(row[0]["text"]):
        return None

    code = row[0]["text"]
    title = _clean(" ".join(word["text"] for word in row if 55 <= word["x0"] < 255))
    if not title:
        return None

    qty = _first_int(word["text"] for word in row if 330 <= word["x0"] < 370)
    unit_price = _first_money(word["text"] for word in row if 395 <= word["x0"] < 455)
    if qty <= 0:
        return None

    base_title, color, size = _split_title_color_size(title)
    return base_title, color, size, code, qty, unit_price


def _split_title_color_size(title: str) -> tuple[str, str, str]:
    parts = title.split()
    size = "TU"
    if parts and TECH_SIZE_RE.fullmatch(parts[-1]):
        size = parts.pop().upper()
        title = " ".join(parts)

    upper = title.upper()
    for color in COLOR_PHRASES:
        if upper.endswith(color):
            base = _clean(title[: -len(color)])
            return base or title, color, size

    return title, "Unico", size


def _group_words_by_row(words: list[dict]) -> list[list[dict]]:
    rows: list[list[dict]] = []
    for word in sorted(words, key=lambda item: (round(item["top"], 1), item["x0"])):
        if not rows or abs(rows[-1][0]["top"] - word["top"]) > 3:
            rows.append([word])
        else:
            rows[-1].append(word)
    return [sorted(row, key=lambda item: item["x0"]) for row in rows]


def _infer_product_type(title: str) -> str:
    lowered = title.lower()
    if "lampada" in lowered:
        return "Lampada"
    if "batteria" in lowered:
        return "Batteria"
    if "assicuratore" in lowered:
        return "Assicuratore"
    if "moschettone" in lowered:
        return "Moschettone"
    if "rinvio" in lowered:
        return "Rinvio"
    if "piccozza" in lowered:
        return "Piccozza"
    if "sacco" in lowered:
        return "Sacco"
    if "cordino" in lowered:
        return "Cordino"
    if "imbracatura" in lowered:
        return "Imbracatura"
    if "casco" in lowered:
        return "Casco"
    return ""


def _first_int(values) -> int:
    for value in values:
        if str(value).isdigit():
            return int(value)
    return 0


def _first_money(values) -> str:
    for value in values:
        text = str(value).replace(",", ".")
        if re.fullmatch(r"\d+(?:\.\d{1,2})?", text):
            return text
    return ""


def _clean(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip(" -")


def _variant_sku(code: str, size: str, color: str) -> str:
    suffix = re.sub(r"[^A-Za-z0-9]+", "", f"{size}-{color}")
    return f"{code}-{suffix}" if suffix else code
