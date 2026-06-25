from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from .extractors import ExtractedDocument, mime_type
from .models import Product, Variant


PRODUCT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "products": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "title": {"type": "string"},
                    "vendor": {"type": "string"},
                    "sku": {"type": "string"},
                    "color": {"type": "string"},
                    "color_code": {"type": "string"},
                    "gender": {"type": "string", "enum": ["Uomo", "Donna", "Junior", "Unisex", ""]},
                    "activity": {"type": "string"},
                    "product_type": {"type": "string"},
                    "price": {"type": "string"},
                    "cost": {"type": "string"},
                    "image_url": {"type": "string"},
                    "tags": {"type": "array", "items": {"type": "string"}},
                    "variants": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {
                                "size": {"type": "string"},
                                "color": {"type": "string"},
                                "quantity": {"type": "integer"},
                                "sku": {"type": "string"},
                                "barcode": {"type": "string"},
                                "price": {"type": "string"},
                                "cost": {"type": "string"}
                            },
                            "required": ["size", "color", "quantity", "sku", "barcode", "price", "cost"]
                        }
                    },
                    "notes": {"type": "string"}
                },
                "required": [
                    "title", "vendor", "sku", "color", "color_code", "gender", "activity",
                    "product_type", "price", "cost", "image_url", "tags", "variants", "notes"
                ]
            }
        }
    },
    "required": ["products"]
}


def can_use_ai() -> bool:
    return bool(os.getenv("OPENAI_API_KEY"))


def parse_with_ai(documents: list[ExtractedDocument], taxonomy: dict) -> list[Product]:
    payload = _build_payload(documents, taxonomy)
    raw = _post_response(payload)
    data = json.loads(_extract_output_text(raw))
    return [_product_from_dict(item) for item in data.get("products", [])]


def _build_payload(documents: list[ExtractedDocument], taxonomy: dict) -> dict[str, Any]:
    prompt = (
        "Sei un estrattore dati per ordini fornitore di un negozio di abbigliamento sportivo. "
        "Leggi tutti i documenti. Estrai ogni prodotto reale, con una variante per ogni taglia/colore/quantita. "
        "Il titolo prodotto deve venire da campi come Article Name, Name, Nome prodotto o Descrizione. "
        "Se non esiste un riferimento diretto al titolo, usa la descrizione prodotto piu plausibile nella tabella; "
        "se serve, combina descrizione, SKU/codice articolo e marca per ottenere un titolo prodotto realistico, senza inventare dettagli non supportati. "
        "Non fermarti se mancano immagini, barcode, prezzi o costi: lascia stringa vuota. "
        "Ragiona come ecommerce moda/sport: deduci genere, colore in italiano, attivita e tipo prodotto. "
        "Riconosci come taglie valide: internazionali XXS, XS, S, M, L, XL, XXL, 2XL, XXXL, 3XL, 4XL; "
        "numeriche uomo 40, 42, 44, 46, 48, 50, 52, 54, 56, 58, 60; "
        "numeriche donna 34, 36, 38, 40, 42, 44, 46, 48, 50, 52; "
        "bambino/ragazzo 3A, 4A, 5A, 6A, 7A, 8A, 9A, 10A, 11A, 12A, 14A, 16A; "
        "altezza bambino 92, 98, 104, 110, 116, 122, 128, 134, 140, 146, 152, 158, 164, 170, 176; "
        "baby 3M, 6M, 9M, 12M, 18M, 24M; taglie uniche TU, OS, One Size, Taglia Unica. "
        "Per range ragazzo normalizza 1112 come 11/12A, 910 come 9/10A, 1314 come 13/14A. "
        "Se trovi taglie non presenti in questa lista ma il contesto della tabella dimostra che sono taglie "
        "(per esempio colonne Taglie/Misure, righe variante, range brand, mezze misure, misure guanti o taglie composte), "
        "inseriscile comunque come varianti mantenendo un formato pulito e coerente con le altre taglie viste. "
        "Prima di creare varianti, incrocia sempre taglie e disponibilita sulla struttura della tabella: "
        "le taglie possono essere in orizzontale come intestazioni di colonne, in verticale come righe variante, "
        "o sulla stessa riga del prodotto. Associa la quantita alla taglia corretta solo dopo aver confrontato posizione, riga, colonna, UPC e codice articolo. "
        "Assegna solo tag coerenti dalla tassonomia ufficiale; se il brand non e in lista, aggiungilo comunque come tag. "
        "Non inventare barcode, SKU o URL immagini. Se l'immagine non e un URL diretto certo, lascia image_url vuoto. "
        "Rispondi esclusivamente in JSON conforme allo schema."
    )
    content: list[dict[str, Any]] = [{"type": "input_text", "text": prompt + "\n\nTASSONOMIA:\n" + json.dumps(taxonomy, ensure_ascii=False)}]
    for doc in documents:
        if doc.text:
            content.append({"type": "input_text", "text": f"\n\nDOCUMENTO: {doc.path.name}\n{doc.text[:90000]}"})
        for image in doc.images:
            content.append({"type": "input_image", "image_url": _data_url(image), "detail": "high"})
    return {
        "model": os.getenv("OPENAI_MODEL", "gpt-5.5"),
        "input": [{"role": "user", "content": content}],
        "text": {
            "format": {
                "type": "json_schema",
                "name": "supplier_order_products",
                "strict": True,
                "schema": PRODUCT_SCHEMA
            }
        }
    }


def _data_url(path: Path) -> str:
    data = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime_type(path)};base64,{data}"


def _post_response(payload: dict[str, Any]) -> dict[str, Any]:
    request = urllib.request.Request(
        "https://api.openai.com/v1/responses",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Errore OpenAI {exc.code}: {detail}") from exc


def _extract_output_text(response: dict[str, Any]) -> str:
    if response.get("output_text"):
        return response["output_text"]
    parts: list[str] = []
    for item in response.get("output", []):
        if item.get("type") != "message":
            continue
        for content in item.get("content", []):
            if content.get("type") in {"output_text", "text"}:
                parts.append(content.get("text", ""))
    text = "".join(parts).strip()
    if not text:
        raise RuntimeError("La risposta OpenAI non contiene testo JSON.")
    return text


def _product_from_dict(item: dict[str, Any]) -> Product:
    variants = [
        Variant(
            size=str(v.get("size", "")),
            color=str(v.get("color", "")),
            quantity=int(v.get("quantity") or 0),
            sku=str(v.get("sku", "")),
            barcode=str(v.get("barcode", "")),
            price=str(v.get("price", "")),
            cost=str(v.get("cost", "")),
        )
        for v in item.get("variants", [])
    ]
    return Product(
        title=str(item.get("title", "")).strip() or "Prodotto da ordine",
        vendor=str(item.get("vendor", "")),
        sku=str(item.get("sku", "")),
        color=str(item.get("color", "")),
        color_code=str(item.get("color_code", "")),
        gender=str(item.get("gender", "")) or "Unisex",
        activity=str(item.get("activity", "")),
        product_type=str(item.get("product_type", "")),
        price=str(item.get("price", "")),
        cost=str(item.get("cost", "")),
        image_url=str(item.get("image_url", "")),
        tags=[str(tag) for tag in item.get("tags", []) if tag],
        variants=variants,
        notes=str(item.get("notes", "")),
    )
