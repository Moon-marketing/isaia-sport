from __future__ import annotations

import re
from pathlib import Path

import pdfplumber

from .brands import find_brand
from .extractors import extract_document
from .models import Product, Variant
from .sizes import normalize_context_size, normalize_size


PRODUCT_LINE_RE = re.compile(
    r"^(?P<pos>\d{3})\s+"
    r"(?P<sku>\d{4,8})\s+"
    r"(?P<title>.+?)\s+"
    r"(?P<color_code>\d{3})\s+"
    r"(?P<color>[A-Za-z][A-Za-z0-9 /_-]*?)\s+"
    r"(?P<numbers>\d+(?:,\d{2})?(?:\s+\d+(?:,\d{2})?)*)$"
)


def parse_pdf_order(path: Path) -> list[Product]:
    doc = extract_document(path)
    if "Pos Cod.Art. Descrizione" not in doc.text:
        return []
    products = parse_pdf_order_words(path)
    return products or parse_pdf_order_text(path.name, doc.text)


def parse_pdf_order_words(path: Path) -> list[Product]:
    with pdfplumber.open(path) as pdf:
        text = "\n".join(page.extract_text(x_tolerance=1, y_tolerance=3) or "" for page in pdf.pages)
        if "Pos Cod.Art. Descrizione" not in text:
            return []
        vendor = _infer_vendor(path.name, text)
        products: list[Product] = []
        current_sizes: list[tuple[str, float]] = []
        for page in pdf.pages:
            words = page.extract_words(x_tolerance=1, y_tolerance=3, keep_blank_chars=False, use_text_flow=False)
            for row in _group_words_by_row(words):
                size_columns = _parse_size_columns(row)
                if size_columns:
                    current_sizes = size_columns
                    continue
                product = _product_from_word_row(row, current_sizes, vendor)
                if product:
                    products.append(product)
        return products


def parse_pdf_order_text(source_name: str, text: str) -> list[Product]:
    products: list[Product] = []
    current_sizes: list[str] = []
    vendor = _infer_vendor(source_name, text)

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        sizes = _parse_size_line(line)
        if sizes:
            current_sizes = sizes
            continue
        match = PRODUCT_LINE_RE.match(line)
        if not match:
            continue

        title = _clean_title(match.group("title"))
        if not _plausible_title(title):
            continue
        numbers = match.group("numbers").split()
        variants = _variants_from_numbers(current_sizes, numbers, match.group("sku"), match.group("color"))
        if not variants:
            variants = [Variant(size="TU", color=match.group("color"), quantity=_last_int(numbers), sku=match.group("sku"))]

        product = Product(
            title=title,
            vendor=vendor,
            sku=match.group("sku"),
            color=match.group("color"),
            color_code=match.group("color_code"),
            gender=_infer_gender(title),
            product_type=_infer_product_type(title),
            cost=_money(numbers[-2]) if len(numbers) >= 2 else "",
            price=_money(numbers[-1]) if len(numbers) >= 1 else "",
            variants=variants,
        )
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


def _parse_size_columns(row: list[dict]) -> list[tuple[str, float]]:
    tokens = [word["text"] for word in row]
    if not tokens or len(tokens) > 12:
        return []
    if not all(word["x0"] > 210 for word in row) and tokens != ["UNI"]:
        return []
    sizes: list[tuple[str, float]] = []
    for word in row:
        size = _normalize_pdf_size(word["text"])
        if not size:
            return []
        sizes.append((size, _center(word)))
    return sizes


def _product_from_word_row(row: list[dict], size_columns: list[tuple[str, float]], vendor: str) -> Product | None:
    row_text = " ".join(word["text"] for word in row)
    match = PRODUCT_LINE_RE.match(row_text)
    if not match:
        return None
    title = _clean_title(match.group("title"))
    if not _plausible_title(title):
        return None

    numbers = match.group("numbers").split()
    variants = _variants_from_word_positions(row, size_columns, match.group("sku"), match.group("color"))
    if not variants:
        variants = _variants_from_numbers([size for size, _ in size_columns], numbers, match.group("sku"), match.group("color"))
    if not variants:
        variants = [Variant(size="TU", color=match.group("color"), quantity=_last_int(numbers), sku=match.group("sku"))]

    return Product(
        title=title,
        vendor=vendor,
        sku=match.group("sku"),
        color=match.group("color"),
        color_code=match.group("color_code"),
        gender=_infer_gender(title),
        product_type=_infer_product_type(title),
        cost=_money(numbers[-2]) if len(numbers) >= 2 else "",
        price=_money(numbers[-1]) if len(numbers) >= 1 else "",
        variants=variants,
    )


def _variants_from_word_positions(
    row: list[dict], size_columns: list[tuple[str, float]], sku: str, color: str
) -> list[Variant]:
    if not size_columns:
        return []
    min_x = min(center for _, center in size_columns) - 12
    max_x = max(center for _, center in size_columns) + 12
    quantities: dict[str, int] = {}
    for word in row:
        text = word["text"]
        center = _center(word)
        if not re.fullmatch(r"\d+", text):
            continue
        if not (min_x <= center <= max_x):
            continue
        nearest_size, nearest_x = min(size_columns, key=lambda item: abs(item[1] - center))
        if abs(nearest_x - center) > 12:
            continue
        qty = int(text)
        if qty <= 0:
            continue
        quantities[nearest_size] = quantities.get(nearest_size, 0) + qty
    return [
        Variant(size=size, color=color, quantity=qty, sku=_variant_sku(sku, size))
        for size, qty in quantities.items()
        if qty > 0
    ]


def _parse_size_line(line: str) -> list[str]:
    if re.search(r"[A-Za-z]{2,}", line) and line.upper().strip() != "UNI":
        return []
    tokens = line.split()
    sizes = []
    for token in tokens:
        normalized = _normalize_pdf_size(token)
        if normalized:
            sizes.append(normalized)
    return sizes if sizes and len(sizes) == len(tokens) else []


def _center(word: dict) -> float:
    return (float(word["x0"]) + float(word["x1"])) / 2


def _variants_from_numbers(sizes: list[str], numbers: list[str], sku: str, color: str) -> list[Variant]:
    if not sizes:
        return []
    qty_numbers = [_to_int(value) for value in numbers[:-3]]
    variants: list[Variant] = []
    for size, qty in zip(sizes, qty_numbers[: len(sizes)]):
        if qty <= 0:
            continue
        variants.append(Variant(size=size, color=color, quantity=qty, sku=_variant_sku(sku, size)))
    return variants


def _normalize_pdf_size(token: str) -> str:
    upper = token.upper().strip()
    if upper == "UNI":
        return "TU"
    normalized = normalize_context_size(upper)
    if normalized:
        return normalized
    if re.fullmatch(r"\d{1,2}(?:,\d)?", token):
        return token.replace(",", ".")
    if re.fullmatch(r"\d{1,2}/\d{1,2}", token):
        return token
    return ""


def _clean_title(title: str) -> str:
    return re.sub(r"\s+", " ", title).strip(" -")


def _plausible_title(title: str) -> bool:
    lowered = title.lower()
    if len(title) < 3:
        return False
    blocked = ["sconto", "totale", "pagamento", "decorrenza", "banca"]
    return not any(word in lowered for word in blocked)


def _infer_vendor(source_name: str, text: str) -> str:
    return find_brand(f"{source_name}\n{text}")


def _infer_gender(title: str) -> str:
    if re.search(r"\bW\b", title):
        return "Donna"
    if re.search(r"\bM\b", title):
        return "Uomo"
    if re.search(r"\bKids?\b", title, re.I):
        return "Junior"
    return "Unisex"


def _infer_product_type(title: str) -> str:
    lowered = title.lower()
    if "jacket" in lowered:
        return "Jacket"
    if "tights" in lowered:
        return "Tights"
    if "shirt" in lowered:
        return "Shirt"
    if "underpants" in lowered:
        return "Long Underpants"
    if "mask" in lowered:
        return "Ski Mask"
    if "gloves" in lowered:
        return "Gloves"
    if "hat" in lowered or "headband" in lowered:
        return "Headwear"
    if "midlayer" in lowered:
        return "Midlayer"
    return ""


def _to_int(value: str) -> int:
    if "," in value:
        return 0
    return int(value) if value.isdigit() else 0


def _last_int(values: list[str]) -> int:
    for value in reversed(values):
        parsed = _to_int(value)
        if parsed:
            return parsed
    return 0


def _money(value: str) -> str:
    return value.replace(",", ".")


def _variant_sku(sku: str, size: str) -> str:
    clean_size = re.sub(r"[^A-Za-z0-9]+", "", size)
    return f"{sku}-{clean_size}" if clean_size else sku
