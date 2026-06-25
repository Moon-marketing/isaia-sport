# Isaia Sport - Shopify CSV Converter

Piccolo convertitore per trasformare ordini fornitore in PDF, immagini, Excel o CSV in un CSV importabile su Shopify.

Il programma lavora in due modalita:

- **Locale**: legge PDF testuali, Excel e CSV e prova a ricostruire prodotti, colori, taglie e quantita con regole euristiche.
- **AI opzionale**: se imposti `OPENAI_API_KEY`, usa OpenAI Vision/Structured Outputs per interpretare meglio PDF complessi, immagini JPG/PNG e tabelle con layout diverso.

Le immagini prodotto non bloccano mai la conversione: se non ci sono URL certi, il campo `Image Src` resta vuoto.

## Avvio rapido

Da questa cartella:

```bash
/Users/joraldrrotani/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m isaia_shopify_converter.gui
```

Oppure come web app nel browser:

```bash
/Users/joraldrrotani/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m isaia_shopify_converter.web
```

Poi apri:

```text
http://127.0.0.1:8765
```

Oppure da terminale:

```bash
/Users/joraldrrotani/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m isaia_shopify_converter.cli \
  "/percorso/ordine.pdf" \
  --output output/shopify_products.csv
```

## Uso con OpenAI

Per file scansionati o immagini, imposta la chiave API:

```bash
export OPENAI_API_KEY="sk-..."
```

Puoi cambiare modello con:

```bash
export OPENAI_MODEL="gpt-5.5"
```

## Output

Il CSV generato contiene le colonne Shopify piu comuni per l'import prodotti:

- handle, titolo, vendor, tag, categoria/tipo
- varianti per taglia e colore
- SKU, barcode, prezzo, costo, quantita inventario
- campo immagine opzionale

## Note pratiche

- I tag vengono scelti dalla tassonomia in `config/tags.json`.
- Se un brand non e presente nella lista ufficiale, viene comunque aggiunto come tag prodotto.
- Per migliorare un nuovo layout fornitore, salva un CSV generato e correggiamo insieme le regole o il prompt AI.
