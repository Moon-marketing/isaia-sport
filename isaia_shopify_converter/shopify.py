from __future__ import annotations

import csv
import re
import unicodedata
from pathlib import Path

from .models import Product, Variant
from .tags import all_allowed_tags, infer_tags


SHOPIFY_COLUMNS = [
    "Handle", "Title", "Body (HTML)", "Vendor", "Product Category", "Type", "Tags", "Published",
    "Option1 Name", "Option1 Value", "Option2 Name", "Option2 Value", "Variant SKU",
    "Variant Grams", "Variant Inventory Tracker", "Variant Inventory Qty", "Variant Inventory Policy",
    "Variant Fulfillment Service", "Variant Price", "Variant Compare At Price", "Variant Requires Shipping",
    "Variant Taxable", "Variant Barcode", "Image Src", "Status", "Cost per item"
]


def write_shopify_csv(products: list[Product], output_path: Path, taxonomy: dict) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=SHOPIFY_COLUMNS)
        writer.writeheader()
        used_handles: set[str] = set()
        for product in products:
            product.ensure_variant()
            product.tags = _clean_tags(infer_tags(product, taxonomy), taxonomy)
            handle = _unique_handle(product, used_handles)
            for idx, variant in enumerate(product.variants):
                writer.writerow(_row(product, variant, handle, idx == 0))


def _row(product: Product, variant: Variant, handle: str, first: bool) -> dict[str, str | int]:
    size = variant.size or "OS"
    color = variant.color or product.color or "Unico"
    return {
        "Handle": handle,
        "Title": product.title if first else "",
        "Body (HTML)": "" if first else "",
        "Vendor": product.vendor if first else "",
        "Product Category": "" if first else "",
        "Type": product.product_type or product.activity if first else "",
        "Tags": ", ".join(product.tags) if first else "",
        "Published": "TRUE" if first else "",
        "Option1 Name": "Taglia",
        "Option1 Value": size,
        "Option2 Name": "Colore",
        "Option2 Value": color,
        "Variant SKU": variant.sku or product.sku,
        "Variant Grams": "",
        "Variant Inventory Tracker": "shopify",
        "Variant Inventory Qty": variant.quantity,
        "Variant Inventory Policy": "deny",
        "Variant Fulfillment Service": "manual",
        "Variant Price": _money(variant.price or product.price),
        "Variant Compare At Price": "",
        "Variant Requires Shipping": "TRUE",
        "Variant Taxable": "TRUE",
        "Variant Barcode": variant.barcode,
        "Image Src": product.image_url if first else "",
        "Status": "draft",
        "Cost per item": _money(variant.cost or product.cost),
    }


def _clean_tags(tags: list[str], taxonomy: dict) -> list[str]:
    allowed = all_allowed_tags(taxonomy)
    clean: list[str] = []
    for tag in tags:
        tag = tag.strip()
        if not tag:
            continue
        if tag in allowed or tag not in {"", "None", "null"}:
            if tag not in clean:
                clean.append(tag)
    return clean


def _money(value: str) -> str:
    value = (value or "").strip().replace("€", "").replace("EUR", "").strip()
    if not value:
        return ""
    value = value.replace(",", ".")
    match = re.search(r"\d+(?:\.\d{1,2})?", value)
    return match.group(0) if match else ""


def slugify(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", normalized).strip("-").lower()
    return slug or "prodotto"


def _unique_handle(product: Product, used_handles: set[str]) -> str:
    base = slugify(product.title or product.sku)
    handle = base
    if handle in used_handles and product.sku:
        handle = slugify(f"{product.title} {product.sku}")
    original = handle
    counter = 2
    while handle in used_handles:
        handle = f"{original}-{counter}"
        counter += 1
    used_handles.add(handle)
    return handle
