from __future__ import annotations

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

from .syncer import SyncOptions, SyncRunner, find_pairs

LANGUAGES = [
    ("Deutsch", "de"),
    ("English", "en"),
    ("Español", "es"),
    ("Français", "fr"),
    ("Italiano", "it"),
    ("Português", "pt"),
    ("Nederlands", "nl"),
    ("Polski", "pl"),
    ("Русский", "ru"),
    ("Türkçe", "tr"),
    ("中文", "zh"),
    ("日本語", "ja"),
]
WHISPER_MODELS = ["tiny", "base", "small", "medium", "large-v3"]


class LyricsyncApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("lyricsync – Liedtexte synchronisieren & übersetzen")
        root.geometry("880x600")
        root.minsize(720, 480)

        self.queue: queue.Queue = queue.Queue()
        self.runner: SyncRunner | None = None
        self.worker: threading.Thread | None = None
        self.total = 0

        self.folder_var = tk.StringVar()
        self.recursive_var = tk.BooleanVar(value=False)
        self.lang_var = tk.StringVar(value="de")
        self.source_var = tk.StringVar(value="en")
        self.engine_var = tk.StringVar(value="auto")
        self.model_var = tk.StringVar(value="small")
        self.offset_var = tk.StringVar(value="0.0")
        self.output_var = tk.StringVar()
        self.overwrite_var = tk.BooleanVar(value=True)

        self._build_ui()
        self.root.after(100, self._poll_queue)

    def _build_ui(self) -> None:
        padding = {"padx": 10, "pady": 5}

        top = ttk.LabelFrame(self.root, text="Eingabe")
        top.pack(fill="x", **padding)
        ttk.Label(top, text="Musik-Ordner:").grid(row=0, column=0, sticky="w", padx=5, pady=5)
        ttk.Entry(top, textvariable=self.folder_var).grid(row=0, column=1, sticky="ew", padx=5)
        ttk.Button(top, text="Durchsuchen …", command=self._browse_folder).grid(row=0, column=2, padx=5)
        ttk.Checkbutton(top, text="Unterordner einbeziehen", variable=self.recursive_var).grid(
            row=1, column=0, columnspan=2, sticky="w", padx=5
        )
        self.pairs_label = ttk.Label(top, text="")
        self.pairs_label.grid(row=1, column=2, sticky="e", padx=5)
        top.columnconfigure(1, weight=1)

        options = ttk.LabelFrame(self.root, text="Optionen")
        options.pack(fill="x", **padding)
        for column in range(4):
            options.columnconfigure(column, weight=1)

        ttk.Label(options, text="Zielsprache:").grid(row=0, column=0, sticky="w", padx=5, pady=3)
        self.lang_box = ttk.Combobox(
            options, textvariable=self.lang_var, width=10, values=[code for _, code in LANGUAGES], state="readonly"
        )
        self.lang_box.grid(row=0, column=1, sticky="w", padx=5)

        ttk.Label(options, text="Quellsprache:").grid(row=0, column=2, sticky="w", padx=5, pady=3)
        self.source_box = ttk.Combobox(
            options, textvariable=self.source_var, width=10, values=[code for _, code in LANGUAGES], state="readonly"
        )
        self.source_box.grid(row=0, column=3, sticky="w", padx=5)

        ttk.Label(options, text="Übersetzung:").grid(row=1, column=0, sticky="w", padx=5, pady=3)
        engine_box = ttk.Combobox(
            options, textvariable=self.engine_var, width=10, values=["auto", "api", "offline"], state="readonly"
        )
        engine_box.grid(row=1, column=1, sticky="w", padx=5)

        ttk.Label(options, text="Whisper-Modell:").grid(row=1, column=2, sticky="w", padx=5, pady=3)
        ttk.Combobox(options, textvariable=self.model_var, width=10, values=WHISPER_MODELS, state="readonly").grid(
            row=1, column=3, sticky="w", padx=5
        )

        ttk.Label(options, text="Offset (s):").grid(row=2, column=0, sticky="w", padx=5, pady=3)
        ttk.Entry(options, textvariable=self.offset_var, width=10).grid(row=2, column=1, sticky="w", padx=5)
        ttk.Checkbutton(options, text="vorhandene LRC überschreiben", variable=self.overwrite_var).grid(
            row=2, column=2, columnspan=2, sticky="w", padx=5
        )

        ttk.Label(options, text="Ausgabe-Ordner (optional):").grid(row=3, column=0, sticky="w", padx=5, pady=3)
        ttk.Entry(options, textvariable=self.output_var).grid(row=3, column=1, columnspan=2, sticky="ew", padx=5)
        ttk.Button(options, text="Wählen …", command=self._browse_output).grid(row=3, column=3, sticky="w", padx=5)

        buttons = ttk.Frame(self.root)
        buttons.pack(fill="x", **padding)
        self.start_button = ttk.Button(buttons, text="Start", command=self._start)
        self.start_button.pack(side="left", padx=5)
        self.cancel_button = ttk.Button(buttons, text="Abbrechen", command=self._cancel, state="disabled")
        self.cancel_button.pack(side="left", padx=5)
        self.progress = ttk.Progressbar(buttons, mode="determinate", length=300)
        self.progress.pack(side="left", fill="x", expand=True, padx=10)

        log_frame = ttk.LabelFrame(self.root, text="Protokoll")
        log_frame.pack(fill="both", expand=True, **padding)
        self.log = scrolledtext.ScrolledText(log_frame, height=14, state="disabled", wrap="word")
        self.log.pack(fill="both", expand=True, padx=5, pady=5)

    def _browse_folder(self) -> None:
        folder = filedialog.askdirectory(title="Ordner mit Audiodateien und Lyrics wählen")
        if folder:
            self.folder_var.set(folder)
            self._update_pair_count()

    def _browse_output(self) -> None:
        folder = filedialog.askdirectory(title="Ausgabeordner wählen (optional)")
        if folder:
            self.output_var.set(folder)

    def _update_pair_count(self) -> None:
        folder = self.folder_var.get().strip()
        if not folder or not Path(folder).is_dir():
            self.pairs_label.config(text="")
            return
        count = len(find_pairs(folder, recursive=self.recursive_var.get()))
        self.pairs_label.config(text=f"{count} Paar/Paare gefunden")

    def _start(self) -> None:
        folder = self.folder_var.get().strip()
        if not folder or not Path(folder).is_dir():
            messagebox.showwarning("lyricsync", "Bitte einen gültigen Musik-Ordner wählen.")
            return
        try:
            offset = float(self.offset_var.get().replace(",", "."))
        except ValueError:
            messagebox.showwarning("lyricsync", "Offset muss eine Zahl sein (z. B. 0.5 oder -1.0).")
            return

        pairs = find_pairs(folder, recursive=self.recursive_var.get())
        if not pairs:
            messagebox.showwarning(
                "lyricsync",
                "Keine Paare gefunden.\n\nJede Audiodatei (mp3, wav, flac, …) braucht eine Lyrics-Datei\n"
                "mit gleichem Dateinamen (.lrc oder .txt) im selben Ordner.",
            )
            return

        output_dir = self.output_var.get().strip()
        options = SyncOptions(
            lang=self.lang_var.get(),
            source=self.source_var.get(),
            engine=self.engine_var.get(),
            model=self.model_var.get(),
            offset=offset,
            realign=False,
            overwrite=self.overwrite_var.get(),
            output_dir=Path(output_dir) if output_dir else None,
        )
        self.total = len(pairs)
        self.progress.config(maximum=self.total, value=0)
        self._set_running(True)
        self._log(f"Starte Verarbeitung von {self.total} Datei(en) ...")
        self.runner = SyncRunner(options, on_event=self.queue.put)
        self.worker = threading.Thread(target=self.runner.process, args=(pairs,), daemon=True)
        self.worker.start()

    def _cancel(self) -> None:
        if self.runner is not None:
            self.runner.cancelled = True
            self._log("Breche nach der aktuellen Datei ab ...")

    def _set_running(self, running: bool) -> None:
        self.start_button.config(state="disabled" if running else "normal")
        self.cancel_button.config(state="normal" if running else "disabled")

    def _poll_queue(self) -> None:
        try:
            while True:
                event = self.queue.get_nowait()
                self._handle_event(event)
        except queue.Empty:
            pass
        self.root.after(100, self._poll_queue)

    def _handle_event(self, event: dict) -> None:
        event_type = event["type"]
        if event_type == "log":
            self._log(event["message"])
        elif event_type == "file_start":
            self._log(f"[{event['index'] + 1}/{self.total}] {Path(event['audio']).name}")
        elif event_type == "file_done":
            result = event["result"]
            if result.status == "error":
                self._log(f"   FEHLER: {result.message}")
            elif result.status == "skipped":
                self._log(f"   übersprungen: {result.message}")
            else:
                self._log(f"   fertig: {result.output}")
            self.progress.step(1)
        elif event_type == "done":
            results = event["results"]
            errors = [r for r in results if r.status == "error"]
            self._log(f"Fertig: {len(results) - len(errors)} ok, {len(errors)} Fehler.")
            self._set_running(False)
            if errors:
                messagebox.showwarning("lyricsync", f"{len(errors)} Datei(en) mit Fehlern, siehe Protokoll.")

    def _log(self, message: str) -> None:
        self.log.config(state="normal")
        self.log.insert("end", message + "\n")
        self.log.see("end")
        self.log.config(state="disabled")


def main() -> None:
    root = tk.Tk()
    LyricsyncApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
