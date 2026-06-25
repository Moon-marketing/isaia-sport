from __future__ import annotations

import csv
import re
from collections import OrderedDict
from pathlib import Path
from typing import Iterable

import pandas as pd

from .brands import find_brand
from .models import Product, Variant
from .sizes import normalize_context_size


HEADER_ALIASES = {
    "title": ["article name", "nome articolo", "nome prodotto", "product name", "descrizione", "name"],
    "sku": ["codice articolo", "article code", "item code", "sku", "codice", "articolo"],
    "color": ["color", "colore"],
    "size": ["taglia", "size", "misura"],
    "qty": ["qty", "qta", "quantita", "quantità", "total qty", "ordered qty"],
    "barcode": ["ean", "barcode", "upc"],
    "cost": ["p. listino", "costo", "cost", "prezzo acquisto", "wholesale"],
    "price": ["p. suggerito", "prezzo", "price", "retail", "rrp"],
    "gender": ["genere", "gender"],
    "age": ["età", "eta", "age"],
    "category": ["category", "categoria"],
    "product_type": ["tipo di prodotto", "product type"],
    "image": ["image", "immagine"],
}


def parse_tabular_file(path: Path) -> list[Product]:
    if path.suffix.lower() in {".xlsx", ".xls"}:
        return _parse_excel(path)
    if path.suffix.lower() in {".csv", ".tsv"}:
        return _parse_delimited(path)
    return []


def _parse_excel(path: Path) -> list[Product]:
    products: list[Product] = []
    sheets = pd.read_excel(path, sheet_name=None, header=None, dtype=str).values()
    for raw in sheets:
        products.extend(_parse_dataframe(path.name, raw.fillna("")))
    return products


def _parse_delimited(path: Path) -> list[Product]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        sample = f.read(4096)
        f.seek(0)
        dialect = csv.Sniffer().sniff(sample) if sample else csv.excel
        rows = list(csv.reader(f, dialect))
    return _parse_dataframe(path.name, pd.DataFrame(rows).fillna(""))


def _parse_dataframe(source_name: str, raw: pd.DataFrame) -> list[Product]:
    header_idx = _find_header_row(raw)
    if header_idx is None:
        return []
    headers = [_clean_header(value) for value in raw.iloc[header_idx].tolist()]
    columns = _map_columns(headers)
    if "title" not in columns or "size" not in columns or "qty" not in columns:
        return []

    grouped: OrderedDict[tuple[str, str, str], Product] = OrderedDict()
    for _, row in raw.iloc[header_idx + 1 :].iterrows():
        title = _cell(row, columns.get("title"))
        if not _valid_title(title):
            continue
        qty = _int(_cell(row, columns.get("qty")))
        if qty <= 0:
            continue

        sku = _cell(row, columns.get("sku"))
        title_color = _color_from_title(title)
        color = _cell(row, columns.get("color"))
        if title_color and (not color or "/" in title_color):
            color = title_color
        raw_size = _cell(row, columns.get("size"))
        size = normalize_context_size(raw_size) or raw_size or "TU"
        key = (sku.lower(), title.lower(), color.lower())

        if key not in grouped:
            product = Product(
                title=title,
                vendor=_infer_vendor(source_name),
                sku=sku,
                color=color,
                gender=_gender_from_row(row, columns),
                activity=_cell(row, columns.get("category")),
                product_type=_cell(row, columns.get("product_type")),
                price=_money(_cell(row, columns.get("price"))),
                cost=_money(_cell(row, columns.get("cost"))),
                image_url=_direct_image_url(_cell(row, columns.get("image"))),
            )
            grouped[key] = product

        product = grouped[key]
        variant_key = (size, color)
        existing = next((variant for variant in product.variants if (variant.size, variant.color) == variant_key), None)
        if existing:
            existing.quantity += qty
            if not existing.barcode:
                existing.barcode = _cell(row, columns.get("barcode"))
            continue

        product.variants.append(
            Variant(
                size=size,
                color=color or "Unico",
                quantity=qty,
                sku=_variant_sku(sku, size),
                barcode=_cell(row, columns.get("barcode")),
                price=product.price,
                cost=product.cost,
            )
        )
    return list(grouped.values())


def _find_header_row(raw: pd.DataFrame) -> int | None:
    for idx, row in raw.iterrows():
        cleaned = [_clean_header(value) for value in row.tolist()]
        mapped = _map_columns(cleaned)
        score = sum(key in mapped for key in ("title", "sku", "size", "qty"))
        if score >= 3 and "title" in mapped:
            return int(idx)
    return None


def _map_columns(headers: list[str]) -> dict[str, int]:
    mapped: dict[str, int] = {}
    for canonical, aliases in HEADER_ALIASES.items():
        for alias in aliases:
            for idx, header in enumerate(headers):
                if not header or _blocked_header(canonical, header):
                    continue
                if alias == "name":
                    matched = header == alias
                else:
                    matched = header == alias or alias in header
                if matched:
                    mapped[canonical] = idx
                    break
            if canonical in mapped:
                break
    if "qty" in mapped:
        # Prefer the explicit final Qty column over Total Qty when both exist.
        for idx, header in enumerate(headers):
            if header == "qty":
                mapped["qty"] = idx
    return mapped


def _blocked_header(canonical: str, header: str) -> bool:
    if canonical == "title":
        return any(token in header for token in ("customer", "location", "cart", "ship", "sold"))
    if canonical == "sku":
        return any(token in header for token in ("customer", "location", "sold"))
    return False


def _cell(row: pd.Series, idx: int | None) -> str:
    if idx is None:
        return ""
    value = row.iloc[idx]
    if pd.isna(value):
        return ""
    text = str(value).strip()
    return "" if text.lower() in {"nan", "none", "unnamed"} else text


def _clean_header(value: object) -> str:
    text = str(value or "").strip().lower()
    text = re.sub(r"\s+", " ", text)
    return text


def _valid_title(title: str) -> bool:
    lowered = title.lower()
    if not title or lowered.startswith("unnamed"):
        return False
    return not any(token in lowered for token in ("customer name", "sold to", "ship to location"))


def _int(value: str) -> int:
    match = re.search(r"-?\d+", value or "")
    return int(match.group(0)) if match else 0


def _money(value: str) -> str:
    value = (value or "").replace(",", ".")
    match = re.search(r"\d+(?:\.\d{1,2})?", value)
    return match.group(0) if match else ""


def _infer_vendor(source_name: str) -> str:
    return find_brand(source_name)


def _gender_from_row(row: pd.Series, columns: dict[str, int]) -> str:
    text = " ".join([_cell(row, columns.get("gender")), _cell(row, columns.get("age"))]).lower()
    if any(token in text for token in ("junior", "kid", "kids", "youth", "baby", "bambino")):
        return "Junior"
    if any(token in text for token in ("donna", "women", "woman", "female")):
        return "Donna"
    if any(token in text for token in ("uomo", "men", "man", "male")):
        return "Uomo"
    return "Unisex"


def _color_from_title(title: str) -> str:
    parts = title.strip().split()
    if not parts:
        return ""
    candidate = parts[-1]
    if "/" in candidate or candidate.isupper():
        return candidate
    return ""


def _variant_sku(sku: str, size: str) -> str:
    if not sku:
        return ""
    clean_size = re.sub(r"[^A-Za-z0-9]+", "", size)
    return f"{sku}-{clean_size}" if clean_size else sku


def _direct_image_url(value: str) -> str:
    if re.match(r"^https?://.+\.(?:jpg|jpeg|png|webp)(?:\?.*)?$", value or "", re.I):
        return value
    return ""
