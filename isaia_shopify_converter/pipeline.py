from __future__ import annotations

from pathlib import Path

from .ai import can_use_ai, parse_with_ai
from .extractors import extract_document
from .heuristics import parse_locally
from .models import Product
from .patagonia_orders import parse_patagonia_order
from .petzl_orders import parse_petzl_order
from .pdf_orders import parse_pdf_order
from .shopify import write_shopify_csv
from .sizes import normalize_product_sizes
from .tabular import parse_tabular_file
from .tags import infer_tags, load_taxonomy
from .tnf_orders import parse_tnf_order


def convert(paths: list[Path], output_path: Path, use_ai: bool = True) -> tuple[list[Product], Path, str]:
    taxonomy = load_taxonomy()
    documents = [extract_document(path) for path in paths]
    mode = "locale"

    if use_ai and can_use_ai():
        products = parse_with_ai(documents, taxonomy)
        mode = "openai"
    else:
        products = []
        for doc in documents:
            if doc.kind in {"excel", "csv"}:
                parsed = parse_tabular_file(doc.path)
                if parsed:
                    products.extend(parsed)
                    continue
            if doc.kind == "pdf":
                parsed = parse_petzl_order(doc.path)
                if parsed:
                    products.extend(parsed)
                    continue
                parsed = parse_tnf_order(doc.path)
                if parsed:
                    products.extend(parsed)
                    continue
                parsed = parse_patagonia_order(doc.path)
                if parsed:
                    products.extend(parsed)
                    continue
                parsed = parse_pdf_order(doc.path)
                if parsed:
                    products.extend(parsed)
                    continue
            products.extend(parse_locally(doc.path.name, doc.text, taxonomy))

    for product in products:
        normalize_product_sizes([product])
        product.tags = infer_tags(product, taxonomy)
        product.ensure_variant()

    write_shopify_csv(products, output_path, taxonomy)
    return products, output_path, mode
