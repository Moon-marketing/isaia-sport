from __future__ import annotations

import argparse
from pathlib import Path

from .pipeline import convert


def main() -> None:
    parser = argparse.ArgumentParser(description="Converte ordini fornitore in CSV Shopify.")
    parser.add_argument("files", nargs="+", type=Path, help="PDF, JPG, PNG, Excel o CSV da convertire")
    parser.add_argument("-o", "--output", type=Path, default=Path("output/shopify_products.csv"))
    parser.add_argument("--no-ai", action="store_true", help="Disabilita OpenAI anche se OPENAI_API_KEY e impostata")
    args = parser.parse_args()

    products, output_path, mode = convert(args.files, args.output, use_ai=not args.no_ai)
    print(f"Creato {output_path} con {len(products)} prodotti. Modalita: {mode}.")


if __name__ == "__main__":
    main()
