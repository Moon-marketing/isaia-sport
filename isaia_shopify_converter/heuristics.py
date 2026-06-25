from __future__ import annotations

import re
from pathlib import Path

from .brands import find_brand
from .models import Product, Variant
from .sizes import extract_sizes, strip_sizes
from .tags import infer_tags


QTY_RE = re.compile(r"\b(?:qty|qta|quantita|quantità|pezzi|pz)\W*(\d+)\b", re.I)
SKU_RE = re.compile(r"\b(?:sku|cod(?:ice)?|art(?:icolo)?|item)\W*([A-Z0-9][A-Z0-9._/-]{3,})\b", re.I)
PRICE_RE = re.compile(r"(?:prezzo|price|retail|rrp)\W*(?:eur|€)?\W*(\d+[,.]\d{1,2}|\d+)", re.I)
COST_RE = re.compile(r"(?:costo|cost|wholesale|netto)\W*(?:eur|€)?\W*(\d+[,.]\d{1,2}|\d+)", re.I)
COLOR_RE = re.compile(
    r"\b(?:colore|colou?r)\b\W*([A-Za-zÀ-ÿ0-9 /_-]{2,40}?)(?=\s+(?:taglie?|size|qty|qta|quant|prezzo|price|costo|cost)\b|$)",
    re.I,
)
FALLBACK_SKU_RE = re.compile(r"\b(?=[A-Z0-9/-]{6,}\b)(?=.*\d)[A-Z0-9][A-Z0-9/-]{5,}\b")


def parse_locally(source_name: str, text: str, taxonomy: dict) -> list[Product]:
    if _looks_like_instruction_doc(text):
        return []
    rows = [line.strip() for line in text.splitlines() if _looks_product_line(line)]
    products: list[Product] = []
    for line in rows:
        product = _product_from_line(source_name, line)
        product.tags = infer_tags(product, taxonomy)
        product.ensure_variant()
        products.append(product)
    return _deduplicate(products)


def _looks_like_instruction_doc(text: str) -> bool:
    head = text[:5000].lower()
    signals = [
        "sei un assistente esperto",
        "step 1",
        "step 2",
        "csv compatibile con l'importazione prodotti di shopify",
        "assegna i tag esattamente",
    ]
    return sum(signal in head for signal in signals) >= 3


def _looks_product_line(line: str) -> bool:
    if len(line) < 8:
        return False
    lowered = line.lower()
    if lowered.startswith(("---", "macro", "home", "step ", "obbiettivo", "obiettivo")):
        return False
    return bool(extract_sizes(line) or SKU_RE.search(line) or QTY_RE.search(line) or re.search(r"\b[A-Z0-9]{5,}[-_/][A-Z0-9]", line))


def _product_from_line(source_name: str, line: str) -> Product:
    sku = _first(SKU_RE, line)
    if not sku:
        sku = _first(FALLBACK_SKU_RE, line)
    color = _first(COLOR_RE, line)
    price = _first(PRICE_RE, line)
    cost = _first(COST_RE, line)
    sizes = extract_sizes(line)
    qty = int(_first(QTY_RE, line) or "0")
    title = _clean_title(line, sku)
    vendor = _infer_vendor(source_name + " " + line)

    product = Product(title=title, vendor=vendor, sku=sku, color=color, price=price, cost=cost)
    if sizes:
        product.variants = [
            Variant(size=size, color=color or "Unico", quantity=qty, sku=sku, price=price, cost=cost)
            for size in sizes
        ]
    return product


def _first(pattern: re.Pattern[str], text: str) -> str:
    match = pattern.search(text)
    if not match:
        return ""
    return (match.group(1) if match.lastindex else match.group(0)).strip()


def _clean_title(line: str, sku: str) -> str:
    title = line
    for pattern in (SKU_RE, PRICE_RE, COST_RE, QTY_RE, COLOR_RE):
        title = pattern.sub("", title)
    title = strip_sizes(title)
    title = re.sub(r"\b(?:taglie?|size|qty|qta|quantita|quantità|pezzi|pz)\b", "", title, flags=re.I)
    if sku:
        title = title.replace(sku, "")
    title = re.sub(r"[\t|;]+", " ", title)
    title = re.sub(r"\s{2,}", " ", title).strip(" -,:")
    return title[:120] or sku or "Prodotto da ordine"


def _infer_vendor(text: str) -> str:
    return find_brand(text)


def _deduplicate(products: list[Product]) -> list[Product]:
    by_key: dict[tuple[str, str, str], Product] = {}
    for product in products:
        key = (product.title.lower(), product.sku.lower(), product.color.lower())
        if key not in by_key:
            by_key[key] = product
            continue
        by_key[key].variants.extend(product.variants)
    return list(by_key.values())
