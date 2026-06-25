from __future__ import annotations

import re
from pathlib import Path

from .extractors import extract_document
from .models import Product, Variant
from .sizes import normalize_context_size


SIZE_PATTERN = r"(?:XXS|XS|S|M|L|XL|XXL|2XL|3XL|4XL|3M|6M|9M|12M|18M|24M|TU|OS)"
FIRST_LINE_RE = re.compile(
    rf"^(?P<sku>\d{{5}})\s+"
    rf"(?P<title>.+?)\s+"
    rf"(?P<color>[A-Z0-9]{{3,5}})\s+"
    rf"(?P<size>{SIZE_PATTERN})\s+"
    rf"(?P<config>\S+)\s+"
    rf"(?P<upc>\d{{12,13}})\s+"
    rf"(?P<units>\d+)\s+"
    rf"(?P<unit_price>\d+,\d{{2}})\s+"
    rf"(?P<discount>\d+,\d{{2}})\s+"
    rf"(?P<net>\d+,\d{{2}})\s+"
    rf"(?P<invoiced>\d+)\s+"
    rf"(?P<released>\d+)\s+"
    rf"(?P<open>\d+)$"
)
VARIANT_LINE_RE = re.compile(
    rf"^(?:(?P<continuation>.+?)\s+)?"
    rf"(?P<size>{SIZE_PATTERN})\s+"
    rf"(?P<upc>\d{{12,13}})\s+"
    rf"(?P<units>\d+)\s+"
    rf"(?P<unit_price>\d+,\d{{2}})\s+"
    rf"(?P<discount>\d+,\d{{2}})\s+"
    rf"(?P<net>\d+,\d{{2}})\s+"
    rf"(?P<invoiced>\d+)\s+"
    rf"(?P<released>\d+)\s+"
    rf"(?P<open>\d+)$"
)


def parse_patagonia_order(path: Path) -> list[Product]:
    doc = extract_document(path)
    if "Patagonia Europe" not in doc.text or "Articolo Descrizione Colore Taglia" not in doc.text:
        return []
    return parse_patagonia_order_text(doc.text)


def parse_patagonia_order_text(text: str) -> list[Product]:
    products: list[Product] = []
    current: Product | None = None
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or _skip_line(line):
            continue

        first = FIRST_LINE_RE.match(line)
        if first:
            current = _product_from_first_line(first)
            products.append(current)
            continue

        variant = VARIANT_LINE_RE.match(line)
        if variant and current:
            continuation = (variant.group("continuation") or "").strip()
            if continuation:
                current.title = _append_fragment(current.title, continuation)
                current.product_type = _infer_product_type(current.title)
            current.variants.append(_variant_from_match(variant, current.sku, current.color))
            continue

        if current and _looks_like_title_continuation(line):
            current.title = _append_fragment(current.title, line)
            current.product_type = _infer_product_type(current.title)

    return products


def _product_from_first_line(match: re.Match[str]) -> Product:
    title = _clean_title(match.group("title"))
    color = match.group("color")
    sku = match.group("sku")
    product = Product(
        title=title,
        vendor="Patagonia",
        sku=sku,
        color=color,
        gender=_infer_gender(title),
        product_type=_infer_product_type(title),
        cost=_money(match.group("unit_price")),
        variants=[_variant_from_match(match, sku, color)],
    )
    return product


def _variant_from_match(match: re.Match[str], sku: str, color: str) -> Variant:
    size = normalize_context_size(match.group("size")) or match.group("size")
    quantity = int(match.group("open") or match.group("units") or "0")
    if quantity <= 0:
        quantity = int(match.group("units") or "0")
    return Variant(
        size=size,
        color=color,
        quantity=quantity,
        sku=_variant_sku(sku, color, size),
        barcode=match.group("upc"),
        cost=_money(match.group("unit_price")),
    )


def _skip_line(line: str) -> bool:
    lowered = line.lower()
    if lowered.startswith("---"):
        return True
    if lowered.startswith(("conferma", "numero ordine", "data ", "patagonia europe", "jollemanhof")):
        return True
    if lowered.startswith(("paesi bassi", "partita iva", "camera di commercio", "riferimento")):
        return True
    if lowered.startswith(("conto fatture", "numero cliente", "nome cliente", "1019 gw", "c.")):
        return True
    if lowered.startswith(("totale", "0,00", "**fine**", "prezzo unitario", "articolo descrizione", "riepilogo")):
        return True
    if lowered.startswith(("fatturato", "consegnato", "in sospeso", "quantità totale", "altri addebiti")):
        return True
    if lowered.startswith(("codice iva", "importo netto", "testo ", "questa conferma", "https://")):
        return True
    if "isaia sport" in lowered or "pagina " in lowered:
        return True
    return False


def _looks_like_title_continuation(line: str) -> bool:
    if re.search(r"\d{6,}", line):
        return False
    if re.search(r"\d+,\d{2}", line):
        return False
    if FIRST_LINE_RE.match(line) or VARIANT_LINE_RE.match(line):
        return False
    return bool(re.search(r"[A-Za-z]", line))


def _append_fragment(title: str, fragment: str) -> str:
    fragment = fragment.strip()
    if not fragment:
        return title
    if title.endswith("-"):
        return _clean_title(title + fragment)
    return _clean_title(f"{title} {fragment}")


def _clean_title(title: str) -> str:
    return re.sub(r"\s+", " ", title).strip()


def _infer_gender(title: str) -> str:
    if title.startswith("W's"):
        return "Donna"
    if title.startswith("M's"):
        return "Uomo"
    if title.lower().startswith("baby"):
        return "Junior"
    return "Unisex"


def _infer_product_type(title: str) -> str:
    lowered = title.lower()
    if "jkt" in lowered or "jacket" in lowered or "parka" in lowered:
        return "Jacket"
    if "hoody" in lowered or "p/o" in lowered:
        return "Hoody"
    if "tee" in lowered:
        return "T-Shirt"
    if "vest" in lowered:
        return "Vest"
    if "shirt" in lowered:
        return "Shirt"
    return ""


def _money(value: str) -> str:
    return value.replace(",", ".")


def _variant_sku(sku: str, color: str, size: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9]+", "", f"{color}-{size}")
    return f"{sku}-{clean}" if clean else sku
