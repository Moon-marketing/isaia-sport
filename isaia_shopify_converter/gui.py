from __future__ import annotations

import os
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .pipeline import convert


class ConverterApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Isaia Sport - Shopify CSV Converter")
        self.geometry("760x460")
        self.files: list[Path] = []
        self.output = Path.cwd() / "output" / "shopify_products.csv"
        self._build()

    def _build(self) -> None:
        outer = ttk.Frame(self, padding=18)
        outer.pack(fill="both", expand=True)

        toolbar = ttk.Frame(outer)
        toolbar.pack(fill="x")
        ttk.Button(toolbar, text="Aggiungi file", command=self.add_files).pack(side="left")
        ttk.Button(toolbar, text="Scegli output", command=self.choose_output).pack(side="left", padx=8)
        self.use_ai = tk.BooleanVar(value=bool(os.getenv("OPENAI_API_KEY")))
        ttk.Checkbutton(toolbar, text="Usa OpenAI se disponibile", variable=self.use_ai).pack(side="left", padx=8)

        self.listbox = tk.Listbox(outer, height=12)
        self.listbox.pack(fill="both", expand=True, pady=14)

        bottom = ttk.Frame(outer)
        bottom.pack(fill="x")
        self.status = tk.StringVar(value=f"Output: {self.output}")
        ttk.Label(bottom, textvariable=self.status).pack(side="left", fill="x", expand=True)
        ttk.Button(bottom, text="Genera CSV", command=self.run).pack(side="right")

    def add_files(self) -> None:
        selected = filedialog.askopenfilenames(
            title="Seleziona ordini fornitore",
            filetypes=[
                ("Documenti supportati", "*.pdf *.jpg *.jpeg *.png *.xlsx *.xls *.csv"),
                ("Tutti i file", "*.*"),
            ],
        )
        for item in selected:
            path = Path(item)
            if path not in self.files:
                self.files.append(path)
                self.listbox.insert("end", str(path))

    def choose_output(self) -> None:
        selected = filedialog.asksaveasfilename(
            title="Salva CSV Shopify",
            defaultextension=".csv",
            initialfile=self.output.name,
            filetypes=[("CSV", "*.csv")],
        )
        if selected:
            self.output = Path(selected)
            self.status.set(f"Output: {self.output}")

    def run(self) -> None:
        if not self.files:
            messagebox.showwarning("Nessun file", "Aggiungi almeno un ordine da convertire.")
            return
        self.status.set("Conversione in corso...")
        threading.Thread(target=self._run_background, daemon=True).start()

    def _run_background(self) -> None:
        try:
            products, output_path, mode = convert(self.files, self.output, use_ai=self.use_ai.get())
        except Exception as exc:
            self.after(0, lambda: messagebox.showerror("Errore conversione", str(exc)))
            self.after(0, lambda: self.status.set("Conversione non riuscita."))
            return
        self.after(0, lambda: self.status.set(f"Creato {output_path} - {len(products)} prodotti - modalita {mode}"))
        self.after(0, lambda: messagebox.showinfo("CSV creato", f"File creato:\n{output_path}"))


def main() -> None:
    app = ConverterApp()
    app.mainloop()


if __name__ == "__main__":
    main()
