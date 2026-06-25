from __future__ import annotations

import json
import re
from pathlib import Path

from .brands import find_brand
from .models import Product


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TAGS_PATH = ROOT / "config" / "tags.json"


def load_taxonomy(path: Path = DEFAULT_TAGS_PATH) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def all_allowed_tags(taxonomy: dict) -> set[str]:
    tags: set[str] = set(taxonomy.get("macro", []))
    for values in taxonomy.get("attivita", {}).values():
        tags.update(values)
    for key in ("uomo", "donna", "junior", "marchi"):
        tags.update(taxonomy.get(key, []))
    return tags


def infer_tags(product: Product, taxonomy: dict) -> list[str]:
    text = " ".join(
        [product.title, product.vendor, product.sku, product.color, product.gender, product.activity, product.product_type]
    ).lower()
    tags: list[str] = []

    def add(tag: str) -> None:
        if tag and tag not in tags:
            tags.append(tag)

    vendor_match = _match_known_vendor(product.vendor or text, taxonomy.get("marchi", []))
    if vendor_match:
        product.vendor = product.vendor or vendor_match
        add("MARCHI")
        add(vendor_match)
    elif product.vendor:
        add("MARCHI")
        add(product.vendor.strip())

    gender = _infer_gender(text, product.gender)
    product.gender = gender
    if gender == "Uomo":
        add("UOMO")
    elif gender == "Donna":
        add("DONNA")
    elif gender == "Junior":
        add("JUNIOR")

    activity = _infer_activity(text, product.activity)
    product.activity = activity
    if activity:
        add("ATTIVITÀ")

    item_kind = _infer_item_kind(text)
    if gender == "Uomo":
        add(_gender_category(item_kind, taxonomy.get("uomo", []), "Uomo"))
    elif gender == "Donna":
        add(_gender_category(item_kind, taxonomy.get("donna", []), "Donna"))
    elif gender == "Junior":
        add(_gender_category(item_kind, taxonomy.get("junior", []), "Junior"))

    add(_activity_category(activity, item_kind, gender, taxonomy))

    for tag in product.tags:
        add(tag)
    return [tag for tag in tags if tag]


def _match_known_vendor(text: str, vendors: list[str]) -> str:
    return find_brand(text, vendors)


def _infer_gender(text: str, current: str) -> str:
    cur = (current or "").strip().lower()
    if cur in {"uomo", "man", "men", "mens"}:
        return "Uomo"
    if cur in {"donna", "woman", "women", "womens", "lady"}:
        return "Donna"
    if cur in {"junior", "kids", "kid", "bambino", "ragazzo"}:
        return "Junior"
    if re.search(r"\b(w|wmn|women|woman|donna|lady)\b", text):
        return "Donna"
    if re.search(r"\b(jr|junior|kid|kids|youth|baby|bimbo|bambino|ragazzo)\b", text):
        return "Junior"
    if re.search(r"\b(m|men|man|uomo)\b", text):
        return "Uomo"
    return "Unisex"


def _infer_activity(text: str, current: str) -> str:
    if current:
        return current
    rules = [
        ("Sci", r"\bsci|ski|scarpon|snowboard|pista\b"),
        ("Trekking", r"trek|hiking|trail|zaino|backpack"),
        ("Running", r"run|running|runner"),
        ("Alpinismo", r"alpin|climb|imbrag|harness|mountaineering"),
        ("Outdoor", r"outdoor|pile|fleece|shell|softshell|hardshell|giacca|jacket|pant"),
        ("Piscina", r"swim|piscina|costume"),
        ("Palestra", r"training|gym|palestra|fitness"),
        ("Sportswear", r"tee|t-shirt|shirt|felpa|hoodie|sweat|casual|logo|sportswear"),
    ]
    for activity, pattern in rules:
        if re.search(pattern, text):
            return activity
    return "Sportswear"


def _infer_item_kind(text: str) -> str:
    if re.search(r"scarpa|shoe|sneaker|boot|calzatur|scarpon", text):
        return "scarpe"
    if re.search(r"giacca|jacket|shell|parka|gilet|vest", text):
        return "giacche"
    if re.search(r"pile|fleece", text):
        return "pile"
    if re.search(r"t-shirt|tee|shirt|maglia", text):
        return "t-shirt"
    if re.search(r"graphic\s+t\b", text):
        return "t-shirt"
    if re.search(r"pantalon|pant|shorts|sho\b|tight|legging|jogger", text):
        return "pantaloni"
    if re.search(r"felpa|hoodie|sweater|maglieria", text):
        return "maglieria"
    if re.search(r"tuta|tracksuit", text):
        return "tute"
    if re.search(r"zaino|backpack", text):
        return "zaini"
    if re.search(r"imbrag|harness", text):
        return "imbraghi"
    return "accessori"


def _gender_category(kind: str, categories: list[str], suffix: str) -> str:
    wanted = {
        "scarpe": f"Scarpe {suffix}",
        "giacche": f"Giacche {suffix}",
        "pantaloni": f"Pantaloni {suffix}",
        "t-shirt": f"T-Shirt {suffix}",
        "maglieria": f"Maglieria {suffix}",
        "tute": f"Tute {suffix}",
        "pile": f"Pile {suffix}",
    }.get(kind, f"Accessori {suffix}")
    return wanted if wanted in categories else ""


def _activity_category(activity: str, kind: str, gender: str, taxonomy: dict) -> str:
    values = taxonomy.get("attivita", {}).get(activity, [])
    if not values:
        return ""
    if activity == "Running" and kind == "scarpe":
        wanted = {"Uomo": "Scarpe Running Uomo", "Donna": "Scarpe Running Donna", "Junior": "Scarpe Running Junior"}.get(gender)
        return wanted if wanted in values else ""
    if activity == "Trekking" and kind == "scarpe":
        wanted = {"Uomo": "Scarpe Trekking Uomo", "Donna": "Scarpe Trekking Donna", "Junior": "Scarpe Trekking Junior"}.get(gender)
        return wanted if wanted in values else ""
    if activity == "Sci" and kind == "scarpe":
        return "Scarponi"
    if activity == "Sci" and kind == "accessori":
        return "Accessori Sci"
    if activity in {"Sci", "Trekking", "Running"} and kind != "scarpe":
        wanted = f"Abbigliamento {activity} {gender}" if gender in {"Uomo", "Donna"} else ""
        return wanted if wanted in values else values[-1]
    if activity == "Outdoor":
        return {
            "giacche": "Giacche Outdoor",
            "pile": "Pile Outdoor",
            "pantaloni": "Pantaloni Outdoor",
            "zaini": "Zaini Outdoor",
        }.get(kind, "Accessori Outdoor")
    if activity == "Alpinismo":
        if kind == "scarpe":
            return "Calzature Alpinismo"
        if kind == "imbraghi":
            return "Imbraghi"
        wanted = f"Abbigliamento Tecnico {gender}" if gender in {"Uomo", "Donna"} else ""
        return wanted if wanted in values else "Accessori Alpinismo"
    return values[0]
