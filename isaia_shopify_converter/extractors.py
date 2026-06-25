from __future__ import annotations

import csv
import mimetypes
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import pdfplumber


@dataclass
class ExtractedDocument:
    path: Path
    text: str
    images: list[Path]
    kind: str


def extract_document(path: Path) -> ExtractedDocument:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return ExtractedDocument(path=path, text=_extract_pdf(path), images=[], kind="pdf")
    if suffix in {".xlsx", ".xls"}:
        return ExtractedDocument(path=path, text=_extract_excel(path), images=[], kind="excel")
    if suffix == ".csv":
        return ExtractedDocument(path=path, text=_extract_csv(path), images=[], kind="csv")
    if suffix in {".txt", ".tsv"}:
        return ExtractedDocument(path=path, text=path.read_text(encoding="utf-8-sig"), images=[], kind="text")
    if suffix in {".jpg", ".jpeg", ".png", ".webp"}:
        return ExtractedDocument(path=path, text="", images=[path], kind="image")
    raise ValueError(f"Formato non supportato: {path}")


def _extract_pdf(path: Path) -> str:
    chunks: list[str] = []
    with pdfplumber.open(path) as pdf:
        for idx, page in enumerate(pdf.pages, 1):
            chunks.append(f"\n--- PDF PAGE {idx} ---\n")
            text = page.extract_text(x_tolerance=1, y_tolerance=3) or ""
            if text.strip():
                chunks.append(text)
            for table_idx, table in enumerate(page.extract_tables() or [], 1):
                chunks.append(f"\n--- TABLE {table_idx} ---\n")
                for row in table:
                    cleaned = [(cell or "").replace("\n", " ").strip() for cell in row]
                    chunks.append("\t".join(cleaned))
    return "\n".join(chunks).strip()


def _extract_excel(path: Path) -> str:
    sheets = pd.read_excel(path, sheet_name=None, dtype=str)
    chunks: list[str] = []
    for sheet, df in sheets.items():
        df = df.dropna(how="all").fillna("")
        chunks.append(f"\n--- SHEET {sheet} ---\n")
        chunks.append(df.to_csv(index=False, sep="\t"))
    return "\n".join(chunks).strip()


def _extract_csv(path: Path) -> str:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        sample = f.read(4096)
        f.seek(0)
        dialect = csv.Sniffer().sniff(sample) if sample else csv.excel
        rows = list(csv.reader(f, dialect))
    return "\n".join("\t".join(row) for row in rows)


def mime_type(path: Path) -> str:
    return mimetypes.guess_type(path.name)[0] or "application/octet-stream"
