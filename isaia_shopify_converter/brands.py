from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TAGS_PATH = ROOT / "config" / "tags.json"


@lru_cache(maxsize=1)
def load_brands() -> list[str]:
    with TAGS_PATH.open("r", encoding="utf-8") as f:
        data = json.load(f)
    return list(dict.fromkeys(data.get("marchi", [])))


def find_brand(text: str, brands: list[str] | None = None) -> str:
    brands = brands or load_brands()
    normalized_text = _normalize(text)
    token_text = f" {_tokenize(text)} "
    for brand in sorted(brands, key=len, reverse=True):
        normalized_brand = _normalize(brand)
        if not normalized_brand:
            continue
        token_brand = _tokenize(brand)
        if _needs_token_match(brand):
            if f" {token_brand} " in token_text:
                return brand
            continue
        if " " in token_brand and f" {token_brand} " in token_text:
            return brand
        if normalized_brand in normalized_text:
            return brand
    return ""


def _normalize(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def _tokenize(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def _needs_token_match(brand: str) -> bool:
    tokenized = _tokenize(brand)
    return " " in tokenized or len(_normalize(brand)) <= 6
