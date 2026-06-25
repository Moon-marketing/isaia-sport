from __future__ import annotations

import html
import os
import re
import shutil
import tempfile
import time
import uuid
from email.parser import BytesParser
from email.policy import default
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from mimetypes import guess_type
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .brands import find_brand
from .extractors import extract_document
from .pipeline import convert


ROOT = Path(__file__).resolve().parents[1]
ASSET_DIR = ROOT / "assets"
OUTPUT_DIR = ROOT / "output" / "web"
UPLOAD_DIR = ROOT / "tmp" / "uploads"
MAX_UPLOAD_BYTES = 80 * 1024 * 1024
DOWNLOAD_TTL_SECONDS = 2 * 60 * 60
MAX_DOWNLOAD_FILES = 10


HTML_PAGE = """<!doctype html>
<html lang="it">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Isaia Sport - Shopify CSV Converter</title>
  <style>
    :root {
      color-scheme: light;
      --ink: #1d1d1f;
      --black: #090909;
      --orange: #ff6a00;
      --orange-deep: #d94f00;
      --muted: #6e6e73;
      --line: #d2d2d7;
      --line-soft: #ececf0;
      --surface: #f5f5f7;
      --panel: rgba(255, 255, 255, 0.48);
      --panel-strong: rgba(255, 255, 255, 0.68);
      --accent: #ff6a00;
      --accent-dark: #d94f00;
      --ok: #2f7d32;
      --warn: #9a6200;
      --shadow: 0 28px 70px rgba(18, 31, 48, 0.16);
      --inner-light: inset 0 1px 0 rgba(255, 255, 255, 0.78), inset 0 -1px 0 rgba(255, 255, 255, 0.28);
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100vh;
      font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI", Arial, Helvetica, sans-serif;
      color: var(--ink);
      background:
        radial-gradient(circle at 50% -10%, rgba(255, 106, 0, 0.20), transparent 32%),
        linear-gradient(135deg, rgba(255, 255, 255, 0.96), rgba(255, 242, 232, 0.88) 38%, rgba(250, 250, 252, 0.96)),
        linear-gradient(180deg, #ffffff 0%, #f2f2f4 100%);
    }
    body::before {
      content: "";
      position: fixed;
      inset: 0;
      pointer-events: none;
      background-image:
        linear-gradient(rgba(255,255,255,0.42) 1px, transparent 1px),
        linear-gradient(90deg, rgba(255,255,255,0.34) 1px, transparent 1px);
      background-size: 44px 44px;
      mask-image: linear-gradient(to bottom, rgba(0,0,0,0.42), transparent 72%);
    }
    main {
      min-height: 100vh;
      max-width: 920px;
      margin: 0 auto;
      padding: 46px 22px 54px;
      display: grid;
      align-content: center;
      justify-items: center;
    }
    header {
      display: grid;
      justify-items: center;
      gap: 16px;
      margin-bottom: 24px;
      text-align: center;
      width: 100%;
    }
    .brand {
      display: grid;
      gap: 7px;
      justify-items: center;
    }
    .eyebrow {
      color: var(--orange);
      font-size: 13px;
      font-weight: 700;
      letter-spacing: 0.02em;
      text-transform: uppercase;
    }
    h1 {
      font-size: clamp(31px, 4vw, 48px);
      line-height: 1.05;
      margin: 0;
      letter-spacing: 0;
      font-weight: 760;
      max-width: 780px;
      color: var(--black);
    }
    .logo {
      width: 92px;
      height: 92px;
      object-fit: contain;
      border-radius: 8px;
      background: rgba(255, 255, 255, 0.72);
      border: 1px solid rgba(255, 255, 255, 0.74);
      box-shadow: var(--inner-light), 0 18px 36px rgba(9, 9, 9, 0.10);
      padding: 6px;
    }
    .status {
      border: 1px solid rgba(255, 255, 255, 0.72);
      border-radius: 999px;
      background: rgba(255, 255, 255, 0.52);
      box-shadow: var(--inner-light), 0 10px 28px rgba(18, 31, 48, 0.08);
      backdrop-filter: blur(22px) saturate(155%);
      color: var(--black);
      font-size: 14px;
      font-weight: 600;
      padding: 9px 13px;
      white-space: nowrap;
    }
    form {
      display: grid;
      grid-template-columns: minmax(0, 1fr);
      gap: 16px;
      align-items: start;
      width: min(100%, 760px);
      justify-self: center;
    }
    .panel {
      border: 1px solid rgba(255, 255, 255, 0.68);
      border-radius: 8px;
      background: var(--panel);
      box-shadow: var(--shadow);
      backdrop-filter: blur(28px) saturate(170%);
      -webkit-backdrop-filter: blur(28px) saturate(170%);
      position: relative;
      overflow: hidden;
    }
    .panel::after {
      content: "";
      position: absolute;
      inset: 0;
      border-radius: inherit;
      pointer-events: none;
      box-shadow: var(--inner-light);
    }
    .panel::before {
      content: "";
      position: absolute;
      left: 18px;
      right: 18px;
      top: 0;
      height: 1px;
      background: linear-gradient(90deg, transparent, rgba(255, 106, 0, 0.52), rgba(255, 255, 255, 0.92), transparent);
      pointer-events: none;
    }
    .drop {
      min-height: 350px;
      padding: 34px;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 18px;
      text-align: center;
      transition: transform 160ms ease, border-color 160ms ease, background 160ms ease;
    }
    .drop::before {
      content: "";
      position: absolute;
      inset: 14px;
      border: 1px dashed #b9b9c0;
      border-radius: 8px;
      pointer-events: none;
      transition: border-color 160ms ease, background 160ms ease;
    }
    .drop.dragging {
      transform: translateY(-2px);
      background: rgba(255, 255, 255, 0.62);
    }
    .drop.dragging::before {
      border-color: var(--orange);
      background: rgba(255, 106, 0, 0.06);
    }
    .upload-icon {
      width: 56px;
      height: 56px;
      border-radius: 8px;
      display: grid;
      place-items: center;
      background: rgba(255, 255, 255, 0.58);
      border: 1px solid rgba(255, 255, 255, 0.74);
      color: var(--accent);
      font-size: 26px;
      font-weight: 700;
      box-shadow: var(--inner-light), 0 12px 28px rgba(255, 106, 0, 0.16);
      backdrop-filter: blur(18px);
    }
    .drop h2 {
      margin: 0;
      font-size: 24px;
      line-height: 1.2;
      letter-spacing: 0;
    }
    .drop input {
      position: absolute;
      width: 1px;
      height: 1px;
      padding: 0;
      margin: -1px;
      overflow: hidden;
      clip: rect(0, 0, 0, 0);
      white-space: nowrap;
      border: 0;
    }
    .file-picker {
      width: min(100%, 620px);
      padding: 14px;
      border: 1px solid rgba(255, 255, 255, 0.68);
      border-radius: 6px;
      background: rgba(255, 255, 255, 0.68);
      color: var(--ink);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      cursor: pointer;
      box-shadow: var(--inner-light), 0 8px 22px rgba(18, 31, 48, 0.06);
      backdrop-filter: blur(18px);
    }
    .file-picker span {
      color: var(--muted);
      font-size: 14px;
    }
    .file-picker strong {
      color: var(--accent);
      font-size: 14px;
    }
    .hint {
      color: var(--muted);
      font-size: 14px;
      line-height: 1.45;
      margin: 0;
      max-width: 620px;
    }
    .file-count {
      min-height: 20px;
      color: var(--ok);
      font-size: 13px;
      font-weight: 700;
    }
    .side {
      padding: 20px;
      display: grid;
      gap: 18px;
      justify-items: center;
      text-align: center;
      background: var(--panel-strong);
    }
    .side h2 {
      margin: 0;
      font-size: 18px;
      letter-spacing: 0;
    }
    label {
      display: grid;
      gap: 8px;
      font-size: 14px;
      font-weight: 700;
    }
    .check {
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 10px;
      font-weight: 400;
      color: var(--ink);
    }
    .check input { width: 18px; height: 18px; }
    button {
      appearance: none;
      border: 0;
      border-radius: 8px;
      background: var(--black);
      color: #fff;
      font-weight: 700;
      font-size: 16px;
      padding: 14px 16px;
      cursor: pointer;
      width: min(100%, 520px);
      box-shadow: 0 12px 24px rgba(9, 9, 9, 0.18), 0 0 0 1px rgba(255, 106, 0, 0.12);
    }
    button:hover { background: #1a1a1a; box-shadow: 0 12px 24px rgba(9, 9, 9, 0.20), 0 0 0 1px rgba(255, 106, 0, 0.34); }
    button:active { transform: translateY(1px); }
    .note {
      border: 1px solid rgba(255, 106, 0, 0.28);
      border-radius: 8px;
      padding: 12px;
      color: var(--muted);
      font-size: 13px;
      line-height: 1.38;
      background: rgba(255, 246, 238, 0.78);
      width: min(100%, 620px);
    }
    .meta {
      display: grid;
      gap: 10px;
      border-top: 1px solid rgba(255, 255, 255, 0.52);
      padding-top: 16px;
      width: min(100%, 620px);
    }
    .meta-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      color: var(--muted);
      font-size: 13px;
      text-align: left;
    }
    .meta-row strong {
      color: var(--ink);
      font-weight: 700;
    }
    footer {
      margin-top: 24px;
      color: var(--muted);
      font-size: 13px;
      text-align: center;
    }
    @media (max-width: 760px) {
      header { display: grid; }
      .status { display: inline-block; margin-top: 14px; white-space: normal; }
      form { grid-template-columns: 1fr; }
      main { padding: 30px 14px 42px; align-content: start; }
      .drop { min-height: 300px; padding: 24px; }
    }
  </style>
</head>
<body>
  <main>
    <header>
      <div class="brand">
        <img class="logo" src="/assets/isaia-logo.jpg" alt="Isaia Sport">
        <div class="eyebrow">Isaia Sport</div>
        <h1>CSV Shopify Converter</h1>
      </div>
      <div class="status">PDF, immagini, Excel, CSV e TXT</div>
    </header>
    <form action="/convert" method="post" enctype="multipart/form-data">
      <section id="drop-zone" class="panel drop">
        <div class="upload-icon">+</div>
        <h2>Carica ordini fornitore</h2>
        <p class="hint">Seleziona uno o piu file. Il convertitore usa il nome articolo come titolo prodotto e raggruppa automaticamente taglie, colori e quantita.</p>
        <label class="file-picker" for="files">
          <span id="file-label">Nessun file selezionato</span>
          <strong>Scegli file</strong>
        </label>
        <input id="files" name="files" type="file" multiple accept=".pdf,.jpg,.jpeg,.png,.webp,.xlsx,.xls,.csv,.txt,.tsv">
        <div id="file-count" class="file-count"></div>
      </section>
      <aside class="panel side">
        <h2>Impostazioni</h2>
        <label class="check">
          <input name="use_ai" type="checkbox" value="1" __AI_CHECKED__>
          Usa OpenAI se disponibile
        </label>
        <button type="submit">Genera CSV</button>
        <div class="note">Per file scansionati o foto serve OPENAI_API_KEY impostata nel terminale che avvia il server.</div>
        <div class="meta">
          <div class="meta-row"><span>Stato prodotti</span><strong>Bozza</strong></div>
          <div class="meta-row"><span>Immagini mancanti</span><strong>Campo vuoto</strong></div>
          <div class="meta-row"><span>Output</span><strong>Shopify CSV</strong></div>
        </div>
      </aside>
    </form>
    <footer>Output salvati in output/web dentro il progetto.</footer>
  </main>
  <script>
    const input = document.getElementById("files");
    const count = document.getElementById("file-count");
    const label = document.getElementById("file-label");
    const dropZone = document.getElementById("drop-zone");
    const acceptedExtensions = [".pdf", ".jpg", ".jpeg", ".png", ".webp", ".xlsx", ".xls", ".csv", ".txt", ".tsv"];

    function updateFileLabel() {
      const n = input.files.length;
      count.textContent = n ? `${n} file selezionat${n === 1 ? "o" : "i"}` : "";
      label.textContent = n ? Array.from(input.files).map((file) => file.name).join(", ") : "Nessun file selezionato";
    }

    function hasAcceptedExtension(file) {
      const name = file.name.toLowerCase();
      return acceptedExtensions.some((extension) => name.endsWith(extension));
    }

    input.addEventListener("change", updateFileLabel);

    ["dragenter", "dragover"].forEach((eventName) => {
      dropZone.addEventListener(eventName, (event) => {
        event.preventDefault();
        event.stopPropagation();
        dropZone.classList.add("dragging");
      });
    });

    ["dragleave", "drop"].forEach((eventName) => {
      dropZone.addEventListener(eventName, (event) => {
        event.preventDefault();
        event.stopPropagation();
        if (eventName === "dragleave" && dropZone.contains(event.relatedTarget)) return;
        dropZone.classList.remove("dragging");
      });
    });

    dropZone.addEventListener("drop", (event) => {
      const files = Array.from(event.dataTransfer.files).filter(hasAcceptedExtension);
      if (!files.length) {
        count.textContent = "Formato non supportato";
        label.textContent = "Trascina PDF, immagini, Excel, CSV o TXT";
        return;
      }
      const transfer = new DataTransfer();
      files.forEach((file) => transfer.items.add(file));
      input.files = transfer.files;
      updateFileLabel();
    });
  </script>
</body>
</html>
"""


RESULT_PAGE = """<!doctype html>
<html lang="it">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>CSV creato</title>
  <style>
    :root {
      --ink: #1d1d1f;
      --muted: #6e6e73;
      --line: #d2d2d7;
      --accent: #ff6a00;
      --accent-dark: #d94f00;
      --black: #090909;
      --inner-light: inset 0 1px 0 rgba(255, 255, 255, 0.78), inset 0 -1px 0 rgba(255, 255, 255, 0.28);
    }
    body {
      margin: 0;
      min-height: 100vh;
      font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI", Arial, Helvetica, sans-serif;
      color: var(--ink);
      background:
        radial-gradient(circle at 50% -10%, rgba(255, 106, 0, 0.20), transparent 32%),
        linear-gradient(135deg, rgba(255, 255, 255, 0.96), rgba(255, 242, 232, 0.88) 38%, rgba(250, 250, 252, 0.96)),
        linear-gradient(180deg, #ffffff 0%, #f2f2f4 100%);
    }
    main {
      max-width: 680px;
      margin: 0 auto;
      padding: 64px 18px;
      min-height: 100vh;
      display: grid;
      place-items: center;
    }
    .panel {
      border: 1px solid rgba(255, 255, 255, 0.64);
      border-radius: 8px;
      background: rgba(255, 255, 255, 0.56);
      box-shadow: 0 28px 70px rgba(18, 31, 48, 0.16);
      padding: 28px;
      backdrop-filter: blur(28px) saturate(170%);
      -webkit-backdrop-filter: blur(28px) saturate(170%);
      box-shadow: var(--inner-light), 0 28px 70px rgba(18, 31, 48, 0.16);
      text-align: center;
      width: min(100%, 620px);
    }
    .badge {
      width: 54px;
      height: 54px;
      border-radius: 8px;
      display: grid;
      place-items: center;
      background: rgba(255, 244, 236, 0.76);
      border: 1px solid rgba(255, 255, 255, 0.74);
      color: var(--accent);
      font-size: 28px;
      font-weight: 800;
      margin: 0 auto 18px;
      box-shadow: var(--inner-light), 0 12px 28px rgba(255, 106, 0, 0.14);
    }
    h1 { font-size: 32px; line-height: 1.1; margin: 0 0 16px; letter-spacing: 0; }
    p { color: var(--muted); line-height: 1.5; }
    a.button {
      display: inline-block;
      margin-top: 14px;
      background: var(--black);
      color: #fff;
      text-decoration: none;
      border-radius: 8px;
      padding: 13px 16px;
      font-weight: 700;
      box-shadow: 0 12px 24px rgba(9, 9, 9, 0.18), 0 0 0 1px rgba(255, 106, 0, 0.12);
    }
    a.button:hover { background: #1a1a1a; }
    a.link { color: var(--accent); text-decoration: none; font-weight: 600; }
  </style>
</head>
<body>
  <main>
    <section class="panel">
      <div class="badge">✓</div>
      <h1>CSV creato</h1>
      <p>Prodotti trovati: <strong>__COUNT__</strong><br>Modalita: <strong>__MODE__</strong></p>
      <a class="button" href="/download?id=__ID__">Scarica CSV Shopify</a>
      <p><a class="link" href="/">Converti altri file</a></p>
    </section>
  </main>
</body>
</html>
"""


class WebHandler(BaseHTTPRequestHandler):
    server_version = "IsaiaShopifyConverter/0.1"

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/":
            page = HTML_PAGE.replace("__AI_CHECKED__", "checked" if os.getenv("OPENAI_API_KEY") else "")
            self._send_html(page)
            return
        if parsed.path.startswith("/assets/"):
            self._send_asset(parsed.path)
            return
        if parsed.path == "/download":
            self._download(parse_qs(parsed.query).get("id", [""])[0])
            return
        self.send_error(HTTPStatus.NOT_FOUND)

    def _send_asset(self, request_path: str) -> None:
        safe_name = Path(request_path).name
        path = ASSET_DIR / safe_name
        if not path.exists() or not path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        data = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", guess_type(path.name)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/convert":
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        if int(self.headers.get("Content-Length", "0")) > MAX_UPLOAD_BYTES:
            self.send_error(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "File troppo grandi")
            return
        run_dir = None
        try:
            _cleanup_storage()
            run_dir, upload_paths, use_ai = self._save_uploads()
            if not upload_paths:
                self.send_error(HTTPStatus.BAD_REQUEST, "Nessun file caricato")
                return
            run_id = uuid.uuid4().hex
            output_path = OUTPUT_DIR / f"tmp_{run_id}.csv"
            products, _, mode = convert(upload_paths, output_path, use_ai=use_ai)
            final_path = _unique_output_path(_download_filename(products, upload_paths))
            output_path.rename(final_path)
            _cleanup_storage()
        except Exception as exc:
            self.send_error(HTTPStatus.INTERNAL_SERVER_ERROR, str(exc))
            return
        finally:
            if run_dir:
                shutil.rmtree(run_dir, ignore_errors=True)
        page = (
            RESULT_PAGE.replace("__COUNT__", str(len(products)))
            .replace("__MODE__", html.escape(mode))
            .replace("__ID__", final_path.name)
        )
        self._send_html(page)

    def _save_uploads(self) -> tuple[Path, list[Path], bool]:
        content_type = self.headers.get("Content-Type", "")
        body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        message = BytesParser(policy=default).parsebytes(
            f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("utf-8") + body
        )
        run_dir = UPLOAD_DIR / uuid.uuid4().hex
        run_dir.mkdir(parents=True, exist_ok=True)
        paths: list[Path] = []
        use_ai = False
        for part in message.iter_parts():
            disposition = part.get_content_disposition()
            if disposition != "form-data":
                continue
            name = part.get_param("name", header="content-disposition")
            filename = part.get_filename()
            if name == "use_ai":
                use_ai = True
                continue
            if name != "files" or not filename:
                continue
            safe_name = Path(filename).name
            if not safe_name:
                continue
            target = run_dir / safe_name
            with target.open("wb") as f:
                payload = part.get_payload(decode=True)
                f.write(payload or b"")
            paths.append(target)
        return run_dir, paths, use_ai

    def _download(self, file_id: str) -> None:
        safe_name = Path(file_id).name
        path = OUTPUT_DIR / safe_name
        if not path.exists() or path.suffix.lower() != ".csv":
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        data = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header("Content-Disposition", f'attachment; filename="{safe_name}"')
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_html(self, page: str) -> None:
        data = page.encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt: str, *args: object) -> None:
        print(f"[web] {self.address_string()} - {fmt % args}")


def _download_filename(products, upload_paths: list[Path]) -> str:
    brands = sorted({product.vendor.strip() for product in products if product.vendor and product.vendor.strip()})
    if not brands:
        brands = sorted({brand for brand in (_brand_from_file(path) for path in upload_paths) if brand})
    brand = brands[0] if len(brands) == 1 else "Multi brand" if len(brands) > 1 else "Brand sconosciuto"
    return f"Isaia sport - {_safe_filename_part(brand)} - {time.strftime('%Y-%m-%d')}.csv"


def _brand_from_file(path: Path) -> str:
    brand = find_brand(path.name)
    if brand:
        return brand
    try:
        doc = extract_document(path)
    except Exception:
        return ""
    return find_brand(f"{path.name}\n{doc.text[:5000]}")


def _safe_filename_part(value: str) -> str:
    cleaned = re.sub(r"[\\/:*?\"<>|]+", " ", value).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned or "Brand sconosciuto"


def _unique_output_path(filename: str) -> Path:
    path = OUTPUT_DIR / filename
    if not path.exists():
        return path
    stem = path.stem
    suffix = path.suffix
    counter = 2
    while True:
        candidate = OUTPUT_DIR / f"{stem} ({counter}){suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def _cleanup_storage() -> None:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(UPLOAD_DIR, ignore_errors=True)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

    csv_files = sorted(
        (path for path in OUTPUT_DIR.glob("*.csv") if path.is_file()),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    now = time.time()
    for index, path in enumerate(csv_files):
        age = now - path.stat().st_mtime
        if index >= MAX_DOWNLOAD_FILES or age > DOWNLOAD_TTL_SECONDS:
            path.unlink(missing_ok=True)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    _cleanup_storage()
    host = os.getenv("ISAIA_WEB_HOST", "0.0.0.0" if os.getenv("PORT") else "127.0.0.1")
    port = int(os.getenv("PORT") or os.getenv("ISAIA_WEB_PORT", "8765"))
    server = ThreadingHTTPServer((host, port), WebHandler)
    print(f"Isaia Sport web app: http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        shutil.rmtree(UPLOAD_DIR, ignore_errors=True)


if __name__ == "__main__":
    main()
