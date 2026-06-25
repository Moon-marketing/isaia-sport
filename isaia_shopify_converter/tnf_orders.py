from __future__ import annotations

import re
from pathlib import Path

import pdfplumber

from .extractors import extract_document
from .models import Product, Variant
from .sizes import normalize_context_size


STYLE_RE = re.compile(r"\bNF0A[A-Z0-9]+\b", re.I)


def parse_tnf_order(path: Path) -> list[Product]:
    doc = extract_document(path)
    marker_text = f"{path.name}\n{doc.text}".upper()
    if "THE NORTH FACE" not in marker_text and not ("VF TEAM" in marker_text and STYLE_RE.search(marker_text)):
        return []

    products = parse_tnf_order_words(path)
    return products if len(products) >= 3 else []


def parse_tnf_order_words(path: Path) -> list[Product]:
    products: list[Product] = []
    current: dict | None = None

    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            words = page.extract_words(
                x_tolerance=1,
                y_tolerance=3,
                keep_blank_chars=False,
                use_text_flow=False,
                extra_attrs=["non_stroking_color"],
            )
            for row in _group_words_by_row(words):
                red_words = [word for word in row if _is_red(word.get("non_stroking_color"))]
                red_text = _clean_title(" ".join(word["text"] for word in red_words))
                if red_text:
                    product = _product_from_block(current) if current else None
                    if product:
                        products.append(product)
                    current = {"title": red_text, "rows": []}
                    continue

                if current is not None:
                    current["rows"].append(row)

    product = _product_from_block(current) if current else None
    if product:
        products.append(product)
    return products


def _group_words_by_row(words: list[dict]) -> list[list[dict]]:
    rows: list[list[dict]] = []
    for word in sorted(words, key=lambda item: (round(item["top"], 1), item["x0"])):
        if not rows or abs(rows[-1][0]["top"] - word["top"]) > 3:
            rows.append([word])
        else:
            rows[-1].append(word)
    return [sorted(row, key=lambda item: item["x0"]) for row in rows]


def _product_from_block(block: dict | None) -> Product | None:
    if not block:
        return None

    title = _clean_title(block.get("title", ""))
    rows = block.get("rows", [])
    if not title or not rows:
        return None

    color_code, color, barcode = _parse_color(rows)
    sku, gender = _parse_style(rows)
    if not sku:
        sku = barcode
    if not sku or not color:
        return None

    variants = _parse_variants(rows, sku, color)
    if not variants:
        return None

    return Product(
        title=title,
        vendor="The North Face",
        sku=sku,
        color=color,
        color_code=color_code,
        gender=_normalize_gender(gender),
        product_type=_infer_product_type(title),
        variants=variants,
    )


def _parse_color(rows: list[list[dict]]) -> tuple[str, str, str]:
    for row in rows:
        text = _row_text(row)
        if not text.upper().startswith("COLOR"):
            continue
        barcode_match = re.search(r"\*([^*]+)\*", text)
        barcode = barcode_match.group(1).strip() if barcode_match else ""
        clean = re.sub(r"\*[^*]+\*", "", text)
        match = re.search(r"COLOR\s*:\s*([A-Z0-9]+)\s*-\s*(.+)", clean, re.I)
        if match:
            return match.group(1).strip(), _clean_title(match.group(2)), barcode
    return "", "", ""


def _parse_style(rows: list[list[dict]]) -> tuple[str, str]:
    for row in rows:
        text = _row_text(row)
        if "STYLE ID" not in text.upper():
            continue
        sku_match = STYLE_RE.search(text)
        gender_match = re.search(r"GENDER\s*:\s*(.+)$", text, re.I)
        sku = sku_match.group(0).upper() if sku_match else ""
        gender = gender_match.group(1).strip() if gender_match else ""
        return sku, gender
    return "", ""


def _parse_variants(rows: list[list[dict]], sku: str, color: str) -> list[Variant]:
    variants: dict[str, Variant] = {}
    header_index = _find_header_index(rows)
    if header_index < 0:
        return []

    header = rows[header_index]
    size_columns = _size_columns(header)
    if not size_columns:
        return []

    cost_by_size = _money_by_size(rows[header_index + 1 :], size_columns, "Whls")
    price_by_size = _money_by_size(rows[header_index + 1 :], size_columns, "Rrp")

    for row in rows[header_index + 1 :]:
        text = _row_text(row)
        if text.startswith(("Whls", "Rrp")) or text.startswith("Page "):
            break
        if not re.search(r"\b\d{4}-\d{2}-\d{2}\b", text):
            continue
        for size, center in size_columns:
            qty = _nearest_int(row, center)
            if qty <= 0:
                continue
            if size not in variants:
                variants[size] = Variant(
                    size=size,
                    color=color,
                    quantity=0,
                    sku=_variant_sku(sku, size),
                    cost=cost_by_size.get(size, ""),
                    price=price_by_size.get(size, ""),
                )
            variants[size].quantity += qty

    return list(variants.values())


def _find_header_index(rows: list[list[dict]]) -> int:
    for index, row in enumerate(rows):
        tokens = [word["text"] for word in row]
        if "Size" in tokens and "Sum" in tokens and any(_normalize_size_token(token) for token in tokens):
            return index
    return -1


def _size_columns(header: list[dict]) -> list[tuple[str, float]]:
    tokens = [word["text"] for word in header]
    try:
        size_index = tokens.index("Size")
        sum_index = tokens.index("Sum")
    except ValueError:
        return []

    sizes: list[tuple[str, float]] = []
    for word in header[size_index + 1 : sum_index]:
        size = _normalize_size_token(word["text"])
        if size:
            sizes.append((size, _center(word)))
    return sizes


def _money_by_size(rows: list[list[dict]], size_columns: list[tuple[str, float]], label: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for row in rows:
        text = _row_text(row)
        if text.startswith(label):
            for size, center in size_columns:
                value = _nearest_money(row, center)
                if value:
                    values[size] = value
            return values
    return values


def _nearest_int(row: list[dict], center: float) -> int:
    candidates = []
    for word in row:
        text = word["text"]
        if not text.isdigit():
            continue
        if _looks_like_date_part(row, word):
            continue
        distance = abs(_center(word) - center)
        if distance <= 14:
            candidates.append((distance, int(text)))
    return min(candidates)[1] if candidates else 0


def _nearest_money(row: list[dict], center: float) -> str:
    candidates = []
    for word in row:
        text = word["text"].replace(",", ".")
        if not re.fullmatch(r"\d+(?:\.\d+)?", text):
            continue
        distance = abs(_center(word) - center)
        if distance <= 16:
            candidates.append((distance, text))
    return min(candidates)[1] if candidates else ""


def _looks_like_date_part(row: list[dict], word: dict) -> bool:
    text = word["text"]
    if len(text) == 4:
        return True
    left = [item["text"] for item in row if item["x1"] <= word["x0"]]
    return bool(left and left[-1].endswith("-"))


def _normalize_size_token(value: str) -> str:
    value = value.strip().replace("ONE", "OS")
    return normalize_context_size(value)


def _normalize_gender(value: str) -> str:
    lowered = value.lower()
    if "women" in lowered:
        return "Donna"
    if "men" in lowered and "women" not in lowered:
        return "Uomo"
    if "kid" in lowered or "baby" in lowered:
        return "Junior"
    return "Unisex"


def _infer_product_type(title: str) -> str:
    lowered = title.lower()
    matches = [
        ("hoodie", "Felpa"),
        ("jacket", "Giacca"),
        ("tee", "T-shirt"),
        ("short sleeve", "T-shirt"),
        ("pant", "Pantaloni"),
        ("jogger", "Pantaloni"),
        ("short", "Shorts"),
        ("hat", "Cappello"),
        ("sock", "Calze"),
        ("belt", "Cintura"),
        ("tank", "Canotta"),
        ("set", "Set"),
    ]
    for needle, product_type in matches:
        if needle in lowered:
            return product_type
    return ""


def _clean_title(value: str) -> str:
    value = re.sub(r"\(cid:\d+\)", " ", value)
    return re.sub(r"\s+", " ", value).strip(" -")


def _row_text(row: list[dict]) -> str:
    return _clean_title(" ".join(word["text"] for word in row))


def _is_red(color: object) -> bool:
    return isinstance(color, tuple) and len(color) >= 3 and color[0] > 0.8 and color[1] < 0.2 and color[2] < 0.2


def _center(word: dict) -> float:
    return (float(word["x0"]) + float(word["x1"])) / 2


def _variant_sku(sku: str, size: str) -> str:
    clean_size = re.sub(r"[^A-Za-z0-9]+", "", size)
    return f"{sku}-{clean_size}" if clean_size else sku
