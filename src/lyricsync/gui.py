# LyricSync – Copyright © by eMBeOeL 2026 – unterstützt von Vibe. Alle Rechte vorbehalten.
from __future__ import annotations

import datetime
import json
import os
import queue
import subprocess
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import __version__
from . import exporters, fetch, updater, webtranslate
from .audio import AudioError, VoiceAnalysis, align_by_voice, analyze_voice
from .lrc import format_time_string, render
from .lyrics import has_timestamps, parse_lyrics_text, parse_time_string
from .model import INSTRUMENTAL_SYMBOL, LyricLine, is_instrumental_text
from .player import AudioPlayer, PlaybackError
from .translate import TranslationError, translate_lines
from .webtranslate import WebTranslationError

SETTINGS_DIR = Path.home() / ".lyricsync"
SETTINGS_FILE = SETTINGS_DIR / "settings.json"
APP_URL = f"https://github.com/{updater.REPO}"
CURRENT_YEAR = datetime.date.today().year

COLOR_BG = "#1e1f24"
COLOR_WAVE = "#4fc3f7"
COLOR_VOICE = "#3b3f2a"
COLOR_MARKER = "#ffb74d"
COLOR_PLAYHEAD = "#ff5252"
COLOR_CURRENT = "#26418f"


def load_settings() -> dict:
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {
            "target_lang": "de",
            "whisper_model": "small",
            "translation_engine": "auto",
            "auto_translate": True,
            "instrumental_lines": False,
        }


def save_settings(settings: dict) -> None:
    try:
        SETTINGS_DIR.mkdir(parents=True, exist_ok=True)
        SETTINGS_FILE.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def apply_api_key_settings(settings: dict) -> None:
    key = (settings.get("deepl_api_key") or "").strip()
    if key:
        os.environ["DEEPL_API_KEY"] = key


class LineEditDialog(tk.Toplevel):
    def __init__(self, master, line: LyricLine):
        super().__init__(master)
        self.title("Zeile bearbeiten")
        self.resizable(False, False)
        self.transient(master.winfo_toplevel())
        self.result: tuple[float | None, str, str] | None = None

        ttk.Label(self, text="Start (mm:ss.xx):").grid(row=0, column=0, sticky="e", padx=6, pady=4)
        self.start_var = tk.StringVar(
            value=format_time_string(line.start) if line.start is not None else ""
        )
        ttk.Entry(self, textvariable=self.start_var, width=12).grid(row=0, column=1, sticky="w", padx=6, pady=4)

        ttk.Label(self, text="Text:").grid(row=1, column=0, sticky="ne", padx=6, pady=4)
        self.text_widget = tk.Text(self, width=52, height=2)
        self.text_widget.insert("1.0", line.text)
        self.text_widget.grid(row=1, column=1, padx=6, pady=4)

        ttk.Label(self, text="Übersetzung:").grid(row=2, column=0, sticky="ne", padx=6, pady=4)
        self.trans_widget = tk.Text(self, width=52, height=2)
        self.trans_widget.insert("1.0", line.translation or "")
        self.trans_widget.grid(row=2, column=1, padx=6, pady=4)

        buttons = ttk.Frame(self)
        buttons.grid(row=3, column=0, columnspan=2, pady=8)
        ttk.Button(buttons, text="OK", command=self._ok).pack(side="left", padx=4)
        ttk.Button(buttons, text="Abbrechen", command=self.destroy).pack(side="left", padx=4)
        self.bind("<Return>", lambda event: self._ok())
        self.bind("<Escape>", lambda event: self.destroy())
        self.wait_visibility()
        self.grab_set()
        self.wait_window()

    def _ok(self) -> None:
        start = parse_time_string(self.start_var.get())
        text = self.text_widget.get("1.0", "end").strip()
        if not text:
            messagebox.showwarning("Hinweis", "Der Zeilentext darf nicht leer sein.", parent=self)
            return
        self.result = (start, text, self.trans_widget.get("1.0", "end").strip())
        self.destroy()


class InstrumentalDialog(tk.Toplevel):
    def __init__(self, master, start: float, end: float):
        super().__init__(master)
        self.title("Instrumentalpassage einfügen")
        self.resizable(False, False)
        self.transient(master.winfo_toplevel())
        self.result: tuple[float, float] | None = None

        ttk.Label(
            self,
            text="Die ♪-Zeile markiert eine Passage ohne Gesang.",
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=6, pady=(8, 4))
        ttk.Label(self, text="Start (mm:ss.xx):").grid(row=1, column=0, sticky="e", padx=6, pady=4)
        self.start_var = tk.StringVar(value=format_time_string(start))
        ttk.Entry(self, textvariable=self.start_var, width=12).grid(
            row=1, column=1, sticky="w", padx=6, pady=4
        )
        ttk.Label(self, text="Ende (mm:ss.xx):").grid(row=2, column=0, sticky="e", padx=6, pady=4)
        self.end_var = tk.StringVar(value=format_time_string(end))
        ttk.Entry(self, textvariable=self.end_var, width=12).grid(
            row=2, column=1, sticky="w", padx=6, pady=4
        )

        buttons = ttk.Frame(self)
        buttons.grid(row=3, column=0, columnspan=2, pady=8)
        ttk.Button(buttons, text="OK", command=self._ok).pack(side="left", padx=4)
        ttk.Button(buttons, text="Abbrechen", command=self.destroy).pack(side="left", padx=4)
        self.bind("<Return>", lambda event: self._ok())
        self.bind("<Escape>", lambda event: self.destroy())
        self.wait_visibility()
        self.grab_set()
        self.wait_window()

    def _ok(self) -> None:
        start = parse_time_string(self.start_var.get())
        end = parse_time_string(self.end_var.get())
        if start is None or end is None:
            messagebox.showwarning(
                "Hinweis",
                "Bitte Start und Ende im Format mm:ss.xx eingeben.",
                parent=self,
            )
            return
        start = round(start, 2)
        end = round(end, 2)
        if end <= start:
            messagebox.showwarning(
                "Hinweis",
                "Das Ende muss nach dem Start liegen.",
                parent=self,
            )
            return
        self.result = (start, end)
        self.destroy()


class ShiftDialog(tk.Toplevel):
    def __init__(self, master):
        super().__init__(master)
        self.title("Alle Zeiten verschieben")
        self.resizable(False, False)
        self.transient(master.winfo_toplevel())
        self.grab_set()
        self.result: float | None = None
        ttk.Label(self, text="Verschiebung in Sekunden (z. B. 0.5 oder -0.3):").pack(padx=12, pady=8)
        self.var = tk.StringVar(value="0.0")
        ttk.Entry(self, textvariable=self.var, width=10).pack(padx=12, pady=4)
        buttons = ttk.Frame(self)
        buttons.pack(pady=8)
        ttk.Button(buttons, text="OK", command=self._ok).pack(side="left", padx=4)
        ttk.Button(buttons, text="Abbrechen", command=self.destroy).pack(side="left", padx=4)
        self.bind("<Return>", lambda event: self._ok())
        self.wait_window()

    def _ok(self) -> None:
        try:
            self.result = float(self.var.get().replace(",", "."))
        except ValueError:
            messagebox.showwarning("Hinweis", "Bitte eine Zahl eingeben.", parent=self)
            return
        self.destroy()


class SearchDialog(tk.Toplevel):
    def __init__(self, master, on_apply, duration: float = 0.0):
        super().__init__(master)
        self.title("Songtext online suchen (lrclib.net)")
        self.geometry("640x420")
        self.transient(master.winfo_toplevel())
        self.on_apply = on_apply
        self.duration = duration
        self.results: list[fetch.LyricsResult] = []

        top = ttk.Frame(self)
        top.pack(fill="x", padx=10, pady=8)
        ttk.Label(top, text="Interpret:").grid(row=0, column=0, sticky="e")
        self.artist_var = tk.StringVar()
        ttk.Entry(top, textvariable=self.artist_var, width=24).grid(row=0, column=1, padx=4)
        ttk.Label(top, text="Titel:").grid(row=0, column=2, sticky="e")
        self.title_var = tk.StringVar()
        ttk.Entry(top, textvariable=self.title_var, width=24).grid(row=0, column=3, padx=4)
        ttk.Button(top, text="Suchen", command=self._search).grid(row=0, column=4, padx=8)

        mid = ttk.Frame(self)
        mid.pack(fill="both", expand=True, padx=10)
        ttk.Label(mid, text="oder freie Suche:").pack(anchor="w")
        query_row = ttk.Frame(mid)
        query_row.pack(fill="x", pady=(2, 6))
        self.query_var = tk.StringVar()
        query_entry = ttk.Entry(query_row, textvariable=self.query_var)
        query_entry.pack(side="left", fill="x", expand=True)
        query_entry.bind("<Return>", lambda event: self._search())
        ttk.Button(query_row, text="Suchen", command=self._search).pack(side="left", padx=6)

        columns = ("title", "artist", "synced", "length")
        self.tree = ttk.Treeview(mid, columns=columns, show="headings", height=10)
        self.tree.heading("title", text="Titel")
        self.tree.heading("artist", text="Interpret")
        self.tree.heading("synced", text="Synchronisiert")
        self.tree.heading("length", text="Länge")
        self.tree.column("synced", anchor="center", width=110)
        self.tree.column("length", anchor="center", width=80)
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda event: self._apply())

        bottom = ttk.Frame(self)
        bottom.pack(fill="x", padx=10, pady=8)
        self.status_var = tk.StringVar(value="Internetverbindung wird benötigt. Offline: manuell eingeben.")
        ttk.Label(bottom, textvariable=self.status_var).pack(side="left")
        ttk.Button(bottom, text="Manuell eingeben…", command=self._manual).pack(side="right", padx=4)
        ttk.Button(bottom, text="Übernehmen", command=self._apply).pack(side="right", padx=4)

    def _search(self) -> None:
        title, artist, query = self.title_var.get().strip(), self.artist_var.get().strip(), self.query_var.get().strip()
        if not query and not (title and artist):
            self.status_var.set("Bitte Interpret und Titel – oder eine freie Suche – angeben.")
            return
        self.status_var.set("Suche …")
        self.tree.delete(*self.tree.get_children())
        self.results = []
        self.update_idletasks()

        def worker():
            try:
                if query:
                    results = fetch.search_lyrics(query)
                else:
                    results = fetch.search_precise(title, artist, duration=self.duration)
                if not results and title and artist:
                    results = fetch.search_lyrics(f"{artist} {title}")
                self.after(0, lambda: self._show(results, None))
            except fetch.LyricsFetchError as exc:
                self.after(0, lambda: self._show([], str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def _show(self, results: list[fetch.LyricsResult], error: str | None) -> None:
        self.results = results
        self.tree.delete(*self.tree.get_children())
        if error:
            self.status_var.set(f"{error} – Text kann manuell eingegeben werden.")
            return
        for index, result in enumerate(results):
            minutes, seconds = divmod(int(result.duration), 60)
            self.tree.insert("", "end", iid=str(index), values=(
                result.title,
                result.artist,
                "ja" if result.synced else "nein",
                f"{minutes}:{seconds:02d}",
            ))
        self.status_var.set(
            f"{len(results)} Treffer. Eintrag wählen und 'Übernehmen' klicken."
            if results
            else "Keine Treffer – bitte manuell eingeben."
        )

    def _apply(self) -> None:
        selection = self.tree.selection()
        if not selection:
            return
        result = self.results[int(selection[0])]
        self.on_apply(result)
        self.destroy()

    def _manual(self) -> None:
        self.on_apply(None)
        self.destroy()


class ManualLyricsDialog(tk.Toplevel):
    def __init__(self, master, on_apply):
        super().__init__(master)
        self.title("Songtext manuell eingeben")
        self.geometry("560x460")
        self.transient(master.winfo_toplevel())
        self.on_apply = on_apply
        ttk.Label(
            self,
            text="Eine Zeile pro Textzeile. (Verse)/(Chorus)-Markierungen werden ignoriert.",
        ).pack(anchor="w", padx=10, pady=(10, 4))
        self.widget = tk.Text(self, wrap="word")
        self.widget.pack(fill="both", expand=True, padx=10)
        buttons = ttk.Frame(self)
        buttons.pack(fill="x", pady=8)
        ttk.Button(buttons, text="Übernehmen", command=self._apply).pack(side="right", padx=10)
        ttk.Button(buttons, text="Abbrechen", command=self.destroy).pack(side="right")
        self.bind("<Escape>", lambda event: self.destroy())

    def _apply(self) -> None:
        raw = self.widget.get("1.0", "end")
        lines = parse_lyrics_text(raw)
        if not lines:
            messagebox.showwarning("Hinweis", "Keine Textzeilen gefunden.", parent=self)
            return
        self.on_apply(lines)
        self.destroy()


class LoadLyricsDialog(tk.Toplevel):
    def __init__(self, master, callbacks: dict):
        super().__init__(master)
        self.title("Songtext laden – Online oder Offline")
        self.resizable(False, False)
        self.transient(master.winfo_toplevel())
        ttk.Label(
            self,
            text="Woher soll der Songtext kommen?",
            font=("TkDefaultFont", 11, "bold"),
        ).pack(anchor="w", padx=14, pady=(14, 8))
        ttk.Label(
            self,
            text="Online: Suche den Text automatisch im Internet (lrclib.net).\n"
                 "Offline: Text aus einer Datei importieren oder selbst eingeben.",
            justify="left",
        ).pack(anchor="w", padx=14, pady=(0, 10))
        ttk.Button(
            self, text="🌐  Online: Im Internet suchen …",
            command=callbacks["online"], width=46,
        ).pack(padx=14, pady=4, fill="x")
        ttk.Button(
            self, text="📁  Offline: Songtext-Datei importieren (.txt/.lrc) …",
            command=callbacks["import"], width=46,
        ).pack(padx=14, pady=4, fill="x")
        ttk.Button(
            self, text="✍  Offline: Songtext manuell eingeben …",
            command=callbacks["manual"], width=46,
        ).pack(padx=14, pady=4, fill="x")
        ttk.Button(self, text="Abbrechen", command=self.destroy, width=46).pack(padx=14, pady=(10, 14), fill="x")
        self.bind("<Escape>", lambda event: self.destroy())


class SettingsDialog(tk.Toplevel):
    def __init__(self, master, settings: dict, on_save):
        super().__init__(master)
        self.title("Einstellungen")
        self.resizable(False, False)
        self.transient(master.winfo_toplevel())
        self.on_save = on_save

        ttk.Label(self, text="Übersetzungs-Engine:", font=("TkDefaultFont", 10, "bold")).pack(anchor="w", padx=14, pady=(14, 4))
        self.engine_var = tk.StringVar(value=settings.get("translation_engine", "auto"))
        for value, label in (
            ("auto", "Automatisch (DeepL/API-Key falls gesetzt, sonst Online-Web-Dienst)"),
            ("deepl", "DeepL – beste Qualität (benötigt DEEPL_API_KEY)"),
            ("online", "Online – kostenloser Web-Dienst (benötigt Internet)"),
            ("offline", "Offline – argos-translate (lokal, kein Internet)"),
        ):
            ttk.Radiobutton(self, text=label, value=value, variable=self.engine_var).pack(
                anchor="w", padx=20, pady=2
            )

        self.auto_var = tk.BooleanVar(value=settings.get("auto_translate", True))
        ttk.Checkbutton(
            self,
            text="Englische Songs nach Auto-Sync automatisch übersetzen",
            variable=self.auto_var,
        ).pack(anchor="w", padx=20, pady=(8, 0))

        self.instrumental_var = tk.BooleanVar(value=settings.get("instrumental_lines", False))
        ttk.Checkbutton(
            self,
            text="Instrumentalpassagen ab 2 Sekunden nach Auto-Sync mit ♪ kennzeichnen",
            variable=self.instrumental_var,
        ).pack(anchor="w", padx=20, pady=(8, 0))

        form = ttk.Frame(self)
        form.pack(fill="x", padx=14, pady=10)
        ttk.Label(form, text="Zielsprache (z. B. de, en, fr):").grid(row=0, column=0, sticky="w", pady=3)
        self.lang_var = tk.StringVar(value=settings.get("target_lang", "de"))
        ttk.Entry(form, textvariable=self.lang_var, width=8).grid(row=0, column=1, sticky="w", padx=8)
        ttk.Label(form, text="Whisper-Modell (tiny … large-v3):").grid(row=1, column=0, sticky="w", pady=3)
        self.model_var = tk.StringVar(value=settings.get("whisper_model", "small"))
        ttk.Entry(form, textvariable=self.model_var, width=8).grid(row=1, column=1, sticky="w", padx=8)
        ttk.Label(form, text="DeepL API-Key (optional):").grid(row=2, column=0, sticky="w", pady=3)
        self.deepl_key_var = tk.StringVar(value=settings.get("deepl_api_key", ""))
        ttk.Entry(form, textvariable=self.deepl_key_var, width=24, show="*").grid(
            row=2, column=1, sticky="w", padx=8
        )
        ttk.Label(
            self,
            text="Mit DeepL-API-Key werden die Zeilen mit DeepL übersetzt "
            "(einstellbar unter https://www.deepl.com/pro-api).",
            wraplength=420,
            justify="left",
        ).pack(anchor="w", padx=20, pady=(6, 0))

        ttk.Label(
            self,
            text="Offline-Übersetzung benötigt: pip install lyricsync[offline]\n"
                 "und ein Sprachpaket, z. B.: argospm install translate-en_de",
            foreground="#666666",
            justify="left",
        ).pack(anchor="w", padx=14, pady=(0, 8))

        buttons = ttk.Frame(self)
        buttons.pack(fill="x", padx=14, pady=(0, 14))
        ttk.Button(buttons, text="Speichern", command=self._save).pack(side="right", padx=4)
        ttk.Button(buttons, text="Abbrechen", command=self.destroy).pack(side="right")
        self.bind("<Escape>", lambda event: self.destroy())
        self.wait_visibility()
        self.grab_set()

    def _save(self) -> None:
        self.on_save({
            "translation_engine": self.engine_var.get(),
            "auto_translate": self.auto_var.get(),
            "instrumental_lines": self.instrumental_var.get(),
            "target_lang": self.lang_var.get().strip().lower() or "de",
            "whisper_model": self.model_var.get().strip() or "small",
            "deepl_api_key": self.deepl_key_var.get().strip(),
        })
        self.destroy()


class LyricsSyncApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title(f"LyricSync {__version__} – Audio & Liedtext → LRC · © by eMBeOeL {CURRENT_YEAR} – unterstützt von Vibe")
        root.geometry("1100x720")
        root.minsize(860, 560)

        self.settings = load_settings()
        apply_api_key_settings(self.settings)
        self.lines: list[LyricLine] = []
        self.audio_path: Path | None = None
        self.lrc_path: Path | None = None
        self.analysis: VoiceAnalysis | None = None
        self.player = AudioPlayer()
        self.queue: queue.Queue = queue.Queue()
        self.dirty = False
        self._autosave_job: str | None = None
        self._busy = False
        self._highlighted: int | None = None
        self.tap_mode = False
        self._was_playing = False

        self._build_menu()
        self._build_toolbar()
        self._build_main()
        self._build_statusbar()
        self._bind_keys()
        self.root.after(100, self._poll)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._set_status("Audio öffnen, dann Songtext laden (online suchen, importieren oder manuell) – danach F9 für Auto-Sync.")

    def _build_menu(self) -> None:
        menubar = tk.Menu(self.root)
        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="Audio öffnen…", command=self.open_audio, accelerator="Strg+O")
        file_menu.add_separator()
        file_menu.add_command(label="Songtext laden… (Online/Offline)", command=self.load_lyrics_dialog)
        file_menu.add_command(label="Songtext online suchen…", command=self.search_lyrics)
        file_menu.add_command(label="Songtext importieren (.txt/.lrc)…", command=self.import_lyrics, accelerator="Strg+I")
        file_menu.add_command(label="Songtext manuell hinzufügen…", command=self.add_manual_lyrics)
        file_menu.add_separator()
        file_menu.add_command(label="Speichern (LRC)", command=lambda: self.save_lrc(manual=True), accelerator="Strg+S")
        export_menu = tk.Menu(file_menu, tearoff=0)
        export_menu.add_command(label="LRC exportieren…", command=lambda: self.export_as("lrc"))
        export_menu.add_command(label="SRT exportieren…", command=lambda: self.export_as("srt"))
        export_menu.add_command(label="Text exportieren…", command=lambda: self.export_as("txt"))
        file_menu.add_cascade(label="Exportieren", menu=export_menu)
        file_menu.add_separator()
        file_menu.add_command(label="Beenden", command=self._on_close)
        menubar.add_cascade(label="Datei", menu=file_menu)

        edit_menu = tk.Menu(menubar, tearoff=0)
        edit_menu.add_command(label="Zeile bearbeiten…", command=self.edit_selected, accelerator="Strg+E")
        edit_menu.add_command(label="Zeit übernehmen (an Abspielposition)", command=self.tap_time, accelerator="F5")
        edit_menu.add_separator()
        edit_menu.add_command(label="Zeile darunter einfügen", command=lambda: self.insert_line(after=True))
        edit_menu.add_command(
            label="♪ Instrumentalpassage manuell einfügen…",
            command=self.insert_instrumental,
        )
        edit_menu.add_command(
            label="♪ Instrumentalpassagen automatisch erkennen",
            command=self.detect_instrumental,
        )
        edit_menu.add_command(label="Zeile löschen", command=self.delete_line, accelerator="Entf")
        edit_menu.add_command(label="Gesamten Text löschen…", command=self.clear_all_lines)
        edit_menu.add_command(label="Alle Übersetzungen entfernen", command=self.clear_translations)
        edit_menu.add_separator()
        edit_menu.add_command(label="Alle Zeiten verschieben…", command=self.shift_all)
        edit_menu.add_command(label="Alle Zeiten löschen", command=self.clear_times)
        menubar.add_cascade(label="Bearbeiten", menu=edit_menu)

        tools_menu = tk.Menu(menubar, tearoff=0)
        tools_menu.add_command(label="Manuell synchronisieren (Leertaste)", command=self.toggle_tap_mode, accelerator="F6")
        tools_menu.add_separator()
        tools_menu.add_command(label="Automatisch synchronisieren", command=self.auto_sync, accelerator="F9")
        tools_menu.add_command(label="Übersetzen (englisch → deutsch)", command=self.translate_lines_action, accelerator="F8")
        tools_menu.add_command(label="Alle Zeilen neu übersetzen…", command=self.retranslate_all)
        tools_menu.add_separator()
        tools_menu.add_command(label="Einstellungen…", command=self.open_settings)
        tools_menu.add_command(label="Übersetzung testen (Diagnose)…", command=self.test_translation)
        tools_menu.add_separator()
        tools_menu.add_command(label="Nach Updates suchen / App aktualisieren…", command=self.check_updates)
        menubar.add_cascade(label="Extras", menu=tools_menu)

        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label="Nach Updates suchen…", command=self.check_updates)
        help_menu.add_command(label="Projektseite im Browser", command=lambda: webbrowser.open(APP_URL))
        help_menu.add_command(label="Über LyricSync…", command=self.show_about)
        menubar.add_cascade(label="Hilfe", menu=help_menu)
        self.root.config(menu=menubar)

    def _build_toolbar(self) -> None:
        bar = ttk.Frame(self.root, padding=(8, 6))
        bar.pack(fill="x")
        ttk.Button(bar, text="Audio öffnen", command=self.open_audio).pack(side="left", padx=2)
        ttk.Button(bar, text="Songtext suchen", command=self.search_lyrics).pack(side="left", padx=2)
        ttk.Button(bar, text="Text importieren", command=self.import_lyrics).pack(side="left", padx=2)
        ttk.Separator(bar, orient="vertical").pack(side="left", fill="y", padx=6)
        self.sync_button = ttk.Button(bar, text="▶ Auto-Sync", command=self.auto_sync)
        self.sync_button.pack(side="left", padx=2)
        self.translate_button = ttk.Button(bar, text="Übersetzen", command=self.translate_lines_action)
        self.translate_button.pack(side="left", padx=2)
        ttk.Button(bar, text="Speichern", command=lambda: self.save_lrc(manual=True)).pack(side="left", padx=2)
        self.tap_button = ttk.Button(bar, text="✋ Manuell syncen", command=self.toggle_tap_mode)
        self.tap_button.pack(side="left", padx=2)
        ttk.Button(bar, text="⟳ Update suchen", command=self.check_updates).pack(side="left", padx=2)

    def _build_main(self) -> None:
        paned = ttk.Panedwindow(self.root, orient="vertical")
        paned.pack(fill="both", expand=True)

        wave_frame = ttk.Frame(paned)
        paned.add(wave_frame, weight=3)

        self.canvas = tk.Canvas(wave_frame, height=180, bg=COLOR_BG, highlightthickness=0, takefocus=0)
        self.canvas.pack(fill="both", expand=True, padx=8, pady=(8, 2))
        self.canvas.bind("<Button-1>", self._on_canvas_click)
        self.canvas.bind("<B1-Motion>", self._on_canvas_click)
        self.canvas.bind("<Configure>", lambda event: self.draw_waveform())

        transport = ttk.Frame(wave_frame)
        transport.pack(fill="x", padx=8, pady=(2, 6))
        self.play_button = ttk.Button(transport, text="▶ Wiedergabe", width=14, command=self.toggle_play)
        self.play_button.pack(side="left", padx=2)
        ttk.Button(transport, text="⏹ Stopp", width=8, command=self.stop_playback).pack(side="left", padx=2)
        self.time_label = ttk.Label(transport, text="00:00.00 / 00:00.00", width=22)
        self.time_label.pack(side="left", padx=10)
        ttk.Label(transport, text="Tempo:").pack(side="left", padx=(10, 2))
        self.speed_var = tk.StringVar(value="100 %")
        self.speed_combo = ttk.Combobox(
            transport,
            textvariable=self.speed_var,
            values=("100 %", "75 %", "50 %", "25 %"),
            width=6,
            state="readonly",
            takefocus=0,
        )
        self.speed_combo.pack(side="left")
        self.speed_combo.bind("<<ComboboxSelected>>", self._on_speed_changed)
        self.current_line_label = ttk.Label(transport, text="", foreground="#4fc3f7")
        self.current_line_label.pack(side="left", padx=10)

        table_frame = ttk.Frame(paned)
        paned.add(table_frame, weight=4)

        columns = ("index", "start", "end", "text", "translation")
        self.tree = ttk.Treeview(table_frame, columns=columns, show="headings")
        self.tree.heading("index", text="#")
        self.tree.heading("start", text="Start")
        self.tree.heading("end", text="Ende")
        self.tree.heading("text", text="Text")
        self.tree.heading("translation", text="Übersetzung")
        self.tree.column("index", width=44, anchor="center", stretch=False)
        self.tree.column("start", width=90, anchor="center", stretch=False)
        self.tree.column("end", width=90, anchor="center", stretch=False)
        self.tree.column("text", width=380)
        self.tree.column("translation", width=380)
        self.tree.tag_configure("current", background=COLOR_CURRENT)
        self.tree.tag_configure("untimed", foreground="#ef9a9a")
        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=(6, 0))
        scrollbar.pack(side="left", fill="y", pady=(6, 0))
        self.tree.bind("<Double-1>", lambda event: self.edit_selected())

        button_bar = ttk.Frame(self.root, padding=(8, 4))
        button_bar.pack(fill="x")
        ttk.Button(button_bar, text="Zeit übernehmen (F5)", command=self.tap_time).pack(side="left", padx=2)
        ttk.Button(button_bar, text="−0,1 s", width=7, command=lambda: self.nudge_selected(-0.1)).pack(side="left", padx=2)
        ttk.Button(button_bar, text="+0,1 s", width=7, command=lambda: self.nudge_selected(0.1)).pack(side="left", padx=2)
        ttk.Button(button_bar, text="Bearbeiten", command=self.edit_selected).pack(side="left", padx=2)
        ttk.Button(button_bar, text="Zeile einfügen", command=lambda: self.insert_line(after=True)).pack(side="left", padx=2)
        ttk.Button(button_bar, text="♪ Instrumental", command=self.insert_instrumental).pack(side="left", padx=2)
        ttk.Button(button_bar, text="Zeile löschen", command=self.delete_line).pack(side="left", padx=2)
        ttk.Button(button_bar, text="Alle verschieben…", command=self.shift_all).pack(side="left", padx=2)

    def _build_statusbar(self) -> None:
        bar = ttk.Frame(self.root, padding=(8, 4))
        bar.pack(fill="x", side="bottom")
        self.status_var = tk.StringVar()
        ttk.Label(bar, textvariable=self.status_var, anchor="w").pack(side="left", fill="x", expand=True)
        self.progress = ttk.Progressbar(bar, length=180, mode="determinate")
        self.progress.pack(side="right")

    def _bind_keys(self) -> None:
        self.root.bind("<Control-o>", lambda event: self.open_audio())
        self.root.bind("<Control-i>", lambda event: self.import_lyrics())
        self.root.bind("<Control-s>", lambda event: (self.save_lrc(manual=True), "break")[1])
        self.root.bind("<Control-e>", lambda event: self.edit_selected())
        self.root.bind("<F5>", lambda event: self.tap_time())
        self.root.bind("<F6>", lambda event: self.toggle_tap_mode())
        self.root.bind("<F8>", lambda event: self.translate_lines_action())
        self.root.bind("<F9>", lambda event: self.auto_sync())
        self.root.bind("<space>", self._on_space)
        self.root.bind("<BackSpace>", self._on_backspace)
        self.root.bind("<Escape>", self._on_escape)
        self.root.bind("<Delete>", lambda event: self.delete_line())
        self.tree.bind("<space>", self._on_space)
        self.tree.bind("<BackSpace>", self._on_backspace)
        self.tree.bind("<Escape>", self._on_escape)

    def _on_space(self, event) -> str | None:
        if self.tap_mode:
            self.tap_advance()
            return "break"
        widget = self.root.focus_get()
        if isinstance(widget, (tk.Entry, tk.Text)):
            return None
        self.toggle_play()
        return "break"

    def _on_backspace(self, event) -> str | None:
        if not self.tap_mode:
            return None
        index = self._selected_index()
        if index is not None and index > 0:
            self._select_index(index - 1)
        return "break"

    def _on_escape(self, event) -> str | None:
        if self.tap_mode:
            self._end_tap_mode()
            return "break"
        return None

    # ------------------------------------------------------------------ helpers

    def _set_status(self, text: str) -> None:
        self.status_var.set(text)

    def _set_progress(self, fraction: float | None) -> None:
        if fraction is None:
            self.progress.configure(value=0)
        else:
            self.progress.configure(value=max(0.0, min(fraction, 1.0)) * 100)

    def _run_worker(self, target, *args) -> None:
        if self._busy:
            self._set_status("Bitte warten – eine Aufgabe läuft bereits.")
            return
        self._busy = True

        def wrapper():
            try:
                target(*args)
            except Exception as exc:
                self.queue.put(("error", f"{type(exc).__name__}: {exc}"))
            finally:
                self._busy = False
                self.queue.put(("idle",))

        threading.Thread(target=wrapper, daemon=True).start()

    def _poll(self) -> None:
        try:
            while True:
                message = self.queue.get_nowait()
                kind = message[0]
                if kind == "status":
                    self._set_status(message[1])
                elif kind == "progress":
                    self._set_progress(message[1])
                    if len(message) > 2:
                        self._set_status(message[2])
                elif kind == "error":
                    self._set_status(f"Fehler: {message[1]}")
                    self._set_progress(None)
                elif kind == "audio_ready":
                    self._after_audio_loaded(message[1], message[2])
                elif kind == "lines_ready":
                    self._after_lines_ready(message[1], message[2])
                elif kind == "translate_failed":
                    self._set_progress(None)
                    self._set_status("Übersetzung fehlgeschlagen – Details in der Meldung.")
                    messagebox.showwarning("Übersetzung", message[1])
                elif kind == "test_result":
                    self._show_test_result(message[1], message[2], message[3])
                elif kind == "update_info":
                    self._show_update_info(message[1])
                elif kind == "update_applied":
                    self._set_status("Update installiert – bitte die App neu starten.")
                    self._set_progress(None)
                    if messagebox.askyesno("Update", "Update installiert. Jetzt neu starten?"):
                        self._restart_app()
                elif kind == "idle":
                    self._set_progress(None)
        except queue.Empty:
            pass
        playing = self.player.playing
        if self._was_playing and not playing:
            self.play_button.configure(text="▶ Wiedergabe")
        self._was_playing = playing
        self._update_playhead()
        self.root.after(100, self._poll)

    # ------------------------------------------------------------------- audio

    def open_audio(self) -> None:
        path = filedialog.askopenfilename(
            title="Audiodatei öffnen",
            initialdir=self._music_dir(),
            filetypes=[
                ("Audiodateien", "*.mp3 *.wav *.flac *.m4a *.ogg *.opus *.aac *.wma"),
                ("Alle Dateien", "*.*"),
            ],
        )
        if not path:
            return
        self._run_worker(self._load_audio, Path(path))

    def _load_audio(self, path: Path) -> None:
        self.queue.put(("status", f"Lade {path.name} und analysiere Sprachaktivität …"))
        analysis = analyze_voice(path)
        playback_error = None
        try:
            self.player.load(path)
        except (AudioError, PlaybackError) as exc:
            playback_error = str(exc)
        self.queue.put(("audio_ready", path, analysis))
        if playback_error:
            self.queue.put(("status", f"Hinweis: {playback_error}"))

    def _after_audio_loaded(self, path: Path, analysis: VoiceAnalysis) -> None:
        self.audio_path = path
        self.analysis = analysis
        self.player.stop()
        self.lrc_path = path.with_suffix(".lrc")
        self.draw_waveform()
        minutes, seconds = divmod(analysis.duration, 60)
        self._set_status(
            f"{path.name} geladen ({int(minutes):02d}:{int(seconds):02d}, "
            f"{len(analysis.voice_segments)} Gesangsabschnitte erkannt)."
        )
        existing = self.lrc_path
        if existing.exists():
            try:
                self._set_lines(parse_lyrics_text(existing.read_text(encoding="utf-8")), f"LRC geladen: {existing.name}")
            except Exception:
                pass
        self._offer_retranslation()

    def _offer_retranslation(self) -> None:
        if not self.lines or not any(line.translation for line in self.lines):
            return
        from .translate import available_api_engine

        resolved = available_api_engine()
        engine_name = {"deepl": "DeepL", "mistral": "Mistral", "openai": "OpenAI"}.get(
            resolved, "dem Online-Web-Dienst"
        )
        if not messagebox.askyesno(
            "Übersetzung auffrischen",
            "Dieser Song enthält bereits Übersetzungen (z. B. vom Web-Dienst).\n\n"
            f"Alle Zeilen jetzt neu übersetzen mit {engine_name}?",
        ):
            self._set_status(
                "Bestehende Übersetzungen beibehalten – auffrischen über "
                "Extras → 'Alle Zeilen neu übersetzen…'."
            )
            return
        for line in self.lines:
            line.translation = None
        self.refresh_table()
        pending = [line for line in self.lines if line.text and not is_instrumental_text(line.text)]
        self.translate_button.state(["disabled"])
        self._run_worker(self._translate_worker, pending)

    # ------------------------------------------------------------------ lyrics

    def import_lyrics(self) -> None:
        path = filedialog.askopenfilename(
            title="Songtext importieren",
            initialdir=self._music_dir(),
            filetypes=[("Text/LRC", "*.txt *.lrc"), ("Alle Dateien", "*.*")],
        )
        if not path:
            return
        try:
            lines = parse_lyrics_text(Path(path).read_text(encoding="utf-8", errors="replace"))
        except Exception as exc:
            messagebox.showerror("Fehler", f"Datei konnte nicht gelesen werden:\n{exc}")
            return
        if not lines:
            messagebox.showwarning("Hinweis", "Keine Textzeilen gefunden.")
            return
        self._set_lines(lines, f"Importiert: {Path(path).name}")

    def add_manual_lyrics(self) -> None:
        ManualLyricsDialog(self.root, on_apply=lambda lines: self._set_lines(lines, "Manueller Text übernommen"))

    def load_lyrics_dialog(self) -> None:
        LoadLyricsDialog(
            self.root,
            callbacks={
                "online": self.search_lyrics,
                "import": self.import_lyrics,
                "manual": self.add_manual_lyrics,
            },
        )

    def search_lyrics(self) -> None:
        duration = self.analysis.duration if self.analysis else self.player.duration
        SearchDialog(self.root, on_apply=self._apply_search_result, duration=duration)

    def _apply_search_result(self, result: fetch.LyricsResult | None) -> None:
        if result is None:
            self.add_manual_lyrics()
            return
        self._run_worker(self._load_search_result, result)

    def _load_search_result(self, result: fetch.LyricsResult) -> None:
        lines = result.to_lines()
        status = (
            f"Songtext geladen: {result.artist} – {result.title} "
            f"({'synchronisiert' if result.synced else 'ohne Zeiten'})"
        )
        self.queue.put(("lines_ready", lines, status))

    def _after_lines_ready(self, lines: list[LyricLine], status: str) -> None:
        self._set_lines(lines, status)
        if not has_timestamps(lines) and self.analysis is not None:
            self._set_status(status + "  →  Keine Zeitstempel vorhanden: F9 'Auto-Sync' starten.")
        self.root.after(300, self._maybe_autotranslate)

    def _maybe_autotranslate(self) -> None:
        if self._busy or not self.lines:
            return
        if not self.settings.get("auto_translate", True):
            return
        pending = [
            line for line in self.lines
            if line.text and not line.translation and not is_instrumental_text(line.text)
        ]
        if not pending:
            return
        if not webtranslate.looks_english(" ".join(line.text for line in pending)):
            return
        self.translate_button.state(["disabled"])
        self._run_worker(self._translate_worker, pending)

    def _set_lines(self, lines: list[LyricLine], status: str) -> None:
        self.lines = lines
        self.refresh_table()
        self.draw_waveform()
        self._set_status(status)
        self.schedule_autosave()

    # --------------------------------------------------------------- auto sync

    def auto_sync(self) -> None:
        if not self.lines:
            messagebox.showwarning(
                "Hinweis",
                "Zuerst einen Songtext laden (online suchen, importieren oder manuell eingeben).",
            )
            return
        if self.audio_path is None:
            messagebox.showwarning("Hinweis", "Zuerst eine Audiodatei öffnen.")
            return
        self.sync_button.state(["disabled"])
        self._run_worker(self._sync_worker, self.audio_path, list(self.lines))

    def _sync_worker(self, audio_path: Path, lines: list[LyricLine]) -> None:
        self.queue.put(("status", "Synchronisiere …"))
        words: list = []
        method = "Sprachaktivitäts-Erkennung"
        try:
            from .cli import transcribe

            self.queue.put(("status", "Transkribiere Audio mit Whisper (kann dauern) …"))
            words, duration = transcribe(audio_path, self.settings.get("whisper_model", "small"), "auto", None)
            method = "Whisper-Wortzeiten"
        except ImportError:
            words = []
            self.queue.put(("status", "faster-whisper nicht installiert – nutze Sprachaktivitäts-Erkennung (pip install faster-whisper für mehr Präzision)."))
        except Exception as exc:
            words = []
            self.queue.put(("status", f"Whisper fehlgeschlagen ({exc}) – nutze Sprachaktivitäts-Erkennung."))

        analysis = self.analysis
        if analysis is None:
            analysis = analyze_voice(audio_path)
        lyric_lines = [line for line in lines if not is_instrumental_text(line.text)]
        if words:
            from .align import align_lines

            align_lines(lyric_lines, words, analysis.duration)
        else:
            align_by_voice(lyric_lines, analysis.voice_segments, analysis.duration)
        if self.settings.get("instrumental_lines", False):
            from .align import insert_instrumental_lines

            insert_instrumental_lines(lines, analysis.voice_segments, analysis.duration)
        self.queue.put(("lines_ready", lines, f"Automatisch synchronisiert ({method}). LRC gespeichert."))

    # ------------------------------------------------------------- translation

    def translate_lines_action(self) -> None:
        if not self.lines:
            messagebox.showwarning("Hinweis", "Keine Textzeilen vorhanden.")
            return
        pending = [
            line for line in self.lines
            if line.text and not line.translation and not is_instrumental_text(line.text)
        ]
        if not pending:
            self._set_status("Alle Zeilen sind bereits übersetzt.")
            return
        if not webtranslate.looks_english(" ".join(line.text for line in pending)):
            if not messagebox.askyesno(
                "Übersetzen",
                "Der Text scheint nicht englisch zu sein. Trotzdem übersetzen?",
            ):
                return
        self.translate_button.state(["disabled"])
        self._run_worker(self._translate_worker, pending)

    def _translate_worker(self, pending: list[LyricLine]) -> None:
        target = self.settings.get("target_lang", "de")
        engine = self.settings.get("translation_engine", "auto")
        texts = [line.text for line in pending]
        self.queue.put(("status", f"Übersetze {len(texts)} Zeilen ({target}, Engine: {engine}) …"))
        used = engine
        try:
            if engine == "offline":
                results = translate_lines(texts, target=target, source="en", engine="offline")
                used = "Offline (argos-translate)"
            elif engine == "deepl":
                results = translate_lines(texts, target=target, source="en", engine="deepl")
                used = "DeepL"
            else:
                from .translate import available_api_engine

                resolved = available_api_engine()
                if resolved is not None:
                    results = translate_lines(texts, target=target, source="en", engine="auto")
                    used = {"deepl": "DeepL", "mistral": "Mistral", "openai": "OpenAI"}.get(resolved, "API")
                else:
                    webtranslate.translate_web(
                        texts,
                        target=target,
                        source="en",
                        progress=lambda done, total: self.queue.put(
                            ("progress", done / total, f"Übersetze Zeile {done}/{total} …")
                        ),
                    )
                    results = [webtranslate.translate_one(text, target, "en") for text in texts]
                    used = "Online (Web-Dienst)"
                    if engine == "auto" and not any(results):
                        try:
                            results = translate_lines(texts, target=target, source="en", engine="offline")
                            used = "Offline (argos-translate)"
                        except TranslationError:
                            pass
        except TranslationError as exc:
            self.queue.put(("translate_failed", self._translation_error_hint(engine, exc)))
            return
        except WebTranslationError:
            self.queue.put(("translate_failed", "Übersetzung abgebrochen."))
            return
        except Exception as exc:
            self.queue.put(("translate_failed", self._translation_error_hint(engine, exc)))
            return
        for line, translation in zip(pending, results):
            if translation:
                line.translation = translation
        translated = sum(1 for line in pending if line.translation)
        if translated == 0:
            self.queue.put(("translate_failed", self._translation_error_hint(engine, "alle Zeilen fehlgeschlagen")))
            return
        self.queue.put(("lines_ready", self.lines, f"{translated}/{len(pending)} Zeilen übersetzt ({used}). LRC gespeichert."))

    @staticmethod
    def _translation_error_hint(engine: str, reason: object) -> str:
        if engine == "deepl":
            return (
                f"DeepL-Übersetzung fehlgeschlagen ({reason}).\n\n"
                "Lösung: DEEPL_API_KEY in der Umgebung setzen, z. B. in ~/.bashrc:\n"
                "  export DEEPL_API_KEY=IhrKey\n"
                "oder in den Einstellungen (Extras → Einstellungen) eine andere Engine wählen."
            )
        if engine == "offline":
            return (
                f"Offline-Übersetzung fehlgeschlagen ({reason}).\n\n"
                "Lösung: argos-translate installieren –\n"
                "  pip install lyricsync[offline]\n"
                "  argospm install translate-en_de\n"
                "oder in den Einstellungen auf 'Online' umstellen."
            )
        return (
            f"Online-Übersetzung fehlgeschlagen ({reason}).\n\n"
            "Lösung: Internetverbindung prüfen – oder in den\n"
            "Einstellungen (Extras → Einstellungen) auf 'Offline' umstellen."
        )

    # ----------------------------------------------------------------- editing

    def _selected_index(self) -> int | None:
        selection = self.tree.selection()
        if not selection:
            return None
        return int(selection[0])

    def _select_index(self, index: int) -> None:
        if 0 <= index < len(self.lines):
            self.tree.selection_set(str(index))
            self.tree.focus(str(index))
            self.tree.see(str(index))

    def tap_time(self) -> None:
        if not self.player.loaded:
            messagebox.showwarning("Hinweis", "Keine Audiodatei geladen.")
            return
        if not self.lines:
            return
        index = self._selected_index()
        if index is None:
            index = 0
        position = self.player.position()
        self.lines[index].start = position
        self.refresh_row(index)
        self.draw_waveform()
        self.mark_dirty(f"Zeile {index + 1} auf {format_time_string(position)} gesetzt.")
        self._select_index(index + 1)

    def nudge_selected(self, delta: float) -> None:
        index = self._selected_index()
        if index is None or self.lines[index].start is None:
            return
        self.lines[index].start = max(0.0, self.lines[index].start + delta)
        self.refresh_row(index)
        self.draw_waveform()
        self.mark_dirty(f"Zeile {index + 1}: {format_time_string(self.lines[index].start)}")

    def edit_selected(self) -> None:
        index = self._selected_index()
        if index is None or not self.lines:
            return
        dialog = LineEditDialog(self.root, self.lines[index])
        if dialog.result is None:
            return
        start, text, translation = dialog.result
        line = self.lines[index]
        line.start = start
        line.text = text
        line.translation = translation or None
        self.refresh_row(index)
        self.draw_waveform()
        self.mark_dirty("Zeile bearbeitet.")

    def insert_line(self, after: bool = True) -> None:
        index = self._selected_index()
        if index is None:
            index = len(self.lines) - 1 if self.lines else -1
        position = index + 1 if after else index
        new_line = LyricLine(text="Neue Zeile")
        if 0 <= index < len(self.lines) and self.lines[index].start is not None:
            new_line.start = self.lines[index].start + 2.0
        self.lines.insert(position, new_line)
        self.refresh_table()
        self.draw_waveform()
        self._select_index(position)
        self.mark_dirty("Zeile eingefügt.")

    def insert_instrumental(self) -> None:
        position = self.player.position() if self.player.loaded else 0.0
        duration = self.analysis.duration if self.analysis is not None else self.player.duration
        default_end = position + 4.0
        if duration > 0:
            default_end = max(position, min(default_end, duration))
        dialog = InstrumentalDialog(self.root, position, default_end)
        if dialog.result is None:
            return
        start, end = dialog.result
        if duration > 0 and end > duration:
            messagebox.showwarning(
                "Hinweis",
                f"Das Ende liegt außerhalb der Audiodatei (Länge: {format_time_string(duration)}).",
                parent=self.root,
            )
            return
        if any(
            is_instrumental_text(line.text) and line.start == start
            for line in self.lines
        ):
            messagebox.showwarning(
                "Hinweis",
                "An dieser Startposition existiert bereits eine ♪-Zeile.",
                parent=self.root,
            )
            return

        new_line = LyricLine(text=INSTRUMENTAL_SYMBOL, start=start, end=end)
        self.lines.append(new_line)
        self.lines.sort(
            key=lambda line: (
                line.start is None,
                line.start if line.start is not None else 0.0,
            )
        )
        self.refresh_table()
        self.draw_waveform()
        self._select_index(self.lines.index(new_line))
        self.mark_dirty("Instrumentalpassage mit ♪ eingefügt.")

    def detect_instrumental(self) -> None:
        if not self.lines:
            messagebox.showwarning("Hinweis", "Zuerst einen Songtext laden.", parent=self.root)
            return
        if self.analysis is None:
            messagebox.showwarning(
                "Hinweis",
                "Zuerst eine Audiodatei öffnen, damit Gesangspausen erkannt werden können.",
                parent=self.root,
            )
            return
        if not self.analysis.voice_segments:
            messagebox.showwarning(
                "Hinweis",
                "Keine Gesangsabschnitte erkannt; Instrumentalpassagen können nicht bestimmt werden.",
                parent=self.root,
            )
            return
        if any(is_instrumental_text(line.text) for line in self.lines):
            if not messagebox.askyesno(
                "Instrumentalpassagen erkennen",
                "Vorhandene ♪-Zeilen werden durch die Erkennung ersetzt. Fortfahren?",
                parent=self.root,
            ):
                return

        from .align import insert_instrumental_lines

        before = [
            (line.text, line.start, line.end, line.translation)
            for line in self.lines
        ]
        insert_instrumental_lines(
            self.lines,
            self.analysis.voice_segments,
            self.analysis.duration,
        )
        after = [
            (line.text, line.start, line.end, line.translation)
            for line in self.lines
        ]
        if before == after:
            self._set_status("Keine Änderungen – keine Instrumentalpassagen ab 2 Sekunden gefunden.")
            return

        self.refresh_table()
        self.draw_waveform()
        count = sum(1 for line in self.lines if is_instrumental_text(line.text))
        status = (
            f"{count} ♪-Zeilen für Instrumentalpassagen gesetzt."
            if count
            else "Keine Instrumentalpassagen ab 2 Sekunden gefunden."
        )
        self.mark_dirty(status)

    def delete_line(self) -> None:
        index = self._selected_index()
        if index is None or not self.lines:
            return
        del self.lines[index]
        self.refresh_table()
        self.draw_waveform()
        self.mark_dirty("Zeile gelöscht.")

    def clear_all_lines(self) -> None:
        if not self.lines:
            return
        if not messagebox.askyesno(
            "Gesamten Text löschen",
            "Alle Zeilen inklusive Übersetzung und Zeitstempel entfernen?\n"
            "Die Änderung wird automatisch gespeichert.",
        ):
            return
        self.lines.clear()
        self.refresh_table()
        self.draw_waveform()
        self.mark_dirty("Gesamten Text gelöscht.")

    def clear_translations(self) -> None:
        if not self.lines or not any(line.translation for line in self.lines):
            messagebox.showwarning("Hinweis", "Keine Übersetzungen vorhanden.")
            return
        if not messagebox.askyesno(
            "Übersetzungen entfernen",
            "Alle Übersetzungen entfernen? Der englische Text und die Zeitstempel bleiben erhalten.",
        ):
            return
        for line in self.lines:
            line.translation = None
        self.refresh_table()
        self.mark_dirty("Alle Übersetzungen entfernt – Übersetzen füllt sie neu.")

    def retranslate_all(self) -> None:
        if not self.lines:
            messagebox.showwarning("Hinweis", "Keine Textzeilen vorhanden.")
            return
        pending = [line for line in self.lines if line.text and not is_instrumental_text(line.text)]
        if not pending:
            messagebox.showwarning("Hinweis", "Keine Textzeilen zum Übersetzen vorhanden.")
            return
        if any(line.translation for line in pending):
            if not messagebox.askyesno(
                "Alle Zeilen neu übersetzen",
                f"Alle {len(pending)} bestehenden Übersetzungen verwerfen und neu übersetzen?",
            ):
                return
            for line in pending:
                line.translation = None
            self.refresh_table()
        self.translate_button.state(["disabled"])
        self._run_worker(self._translate_worker, pending)

    def shift_all(self) -> None:
        if not any(line.start is not None for line in self.lines):
            messagebox.showwarning("Hinweis", "Keine Zeitstempel vorhanden.")
            return
        dialog = ShiftDialog(self.root)
        if dialog.result is None:
            return
        for line in self.lines:
            if line.start is not None:
                line.start = max(0.0, line.start + dialog.result)
            if line.end is not None:
                line.end = max(0.0, line.end + dialog.result)
        self.refresh_table()
        self.draw_waveform()
        self.mark_dirty(f"Alle Zeiten um {dialog.result:+.2f} s verschoben.")

    def clear_times(self) -> None:
        if not messagebox.askyesno("Zeiten löschen", "Alle Zeitstempel entfernen?"):
            return
        for line in self.lines:
            line.start = None
            line.end = None
        self.refresh_table()
        self.draw_waveform()
        self.mark_dirty("Alle Zeitstempel gelöscht – Auto-Sync möglich.")

    def mark_dirty(self, status: str) -> None:
        self.dirty = True
        self._set_status(status + "  (wird automatisch gespeichert)")
        self.schedule_autosave()

    # ------------------------------------------------------------------- table

    def refresh_table(self) -> None:
        self.tree.delete(*self.tree.get_children())
        for index, line in enumerate(self.lines):
            self.tree.insert(
                "",
                "end",
                iid=str(index),
                values=(
                    index + 1,
                    format_time_string(line.start) if line.start is not None else "—",
                    format_time_string(line.end) if line.end is not None else "—",
                    line.text,
                    line.translation or "",
                ),
                tags=("untimed",) if line.start is None else (),
            )

    def refresh_row(self, index: int) -> None:
        line = self.lines[index]
        self.tree.item(
            str(index),
            values=(
                index + 1,
                format_time_string(line.start) if line.start is not None else "—",
                format_time_string(line.end) if line.end is not None else "—",
                line.text,
                line.translation or "",
            ),
            tags=("untimed",) if line.start is None else (),
        )

    # ---------------------------------------------------------------- waveform

    def draw_waveform(self) -> None:
        self.canvas.delete("all")
        if self.analysis is None:
            width = max(self.canvas.winfo_width(), 100)
            self.canvas.create_text(
                width // 2, 90,
                text="Wellenform erscheint nach dem Öffnen einer Audiodatei",
                fill="#777777",
            )
            return
        analysis = self.analysis
        width = max(self.canvas.winfo_width(), 100)
        height = max(self.canvas.winfo_height(), 100)
        duration = max(analysis.duration, 0.001)
        middle = height // 2
        scale = width / duration

        for start, end in analysis.voice_segments:
            self.canvas.create_rectangle(
                start * scale, 0, end * scale, height,
                fill=COLOR_VOICE, outline="",
                tags="voice",
            )

        envelope = analysis.envelope
        if envelope.size:
            peak = float(envelope.max()) or 1.0
            step = max(len(envelope) // (width * 2), 1)
            for i in range(0, len(envelope), step):
                value = float(envelope[i]) / peak
                x = analysis.envelope_times[i] * scale
                bar = value * (height / 2 - 6)
                if bar < 0.5:
                    continue
                self.canvas.create_line(x, middle - bar, x, middle + bar, fill=COLOR_WAVE)

        for index, line in enumerate(self.lines):
            if line.start is None:
                continue
            x = line.start * scale
            self.canvas.create_line(x, 0, x, 14, fill=COLOR_MARKER, width=2)
            self.canvas.create_text(x + 8, 8, text=str(index + 1), fill=COLOR_MARKER, anchor="w", font=("TkDefaultFont", 7))

        self.canvas.create_line(0, middle, width, middle, fill="#33363d")
        self.canvas.create_line(width - 1, 0, width - 1, height, fill="#33363d")

    def _update_playhead(self) -> None:
        position = self.player.position()
        if self.analysis is None:
            if self.player.loaded:
                self.time_label.configure(
                    text=f"{format_time_string(position)} / {format_time_string(self.player.duration)}"
                )
            return
        self.canvas.delete("playhead")
        duration = max(self.analysis.duration, 0.001)
        width = max(self.canvas.winfo_width(), 100)
        height = max(self.canvas.winfo_height(), 100)
        x = position / duration * width
        self.canvas.create_line(x, 0, x, height, fill=COLOR_PLAYHEAD, width=2, tags="playhead")

        total = format_time_string(self.player.duration if self.player.loaded else self.analysis.duration)
        self.time_label.configure(text=f"{format_time_string(position)} / {total}")
        current_index = self._current_line_index(position)
        if current_index is not None:
            line = self.lines[current_index]
            text = line.text if not line.translation else f"{line.text}  ·  {line.translation}"
            self.current_line_label.configure(text=text)
        else:
            self.current_line_label.configure(text="")
        if not self.tap_mode:
            self._highlight_current_line(current_index)

    def _current_line_index(self, position: float) -> int | None:
        current = None
        for index, line in enumerate(self.lines):
            if line.start is None or line.start > position + 0.15:
                break
            current = index
        return current

    def _highlight_current_line(self, current_index: int | None) -> None:
        if self._highlighted == current_index:
            return
        if self._highlighted is not None:
            try:
                line = self.lines[self._highlighted]
                self.tree.item(str(self._highlighted), tags=("untimed",) if line.start is None else ())
            except (IndexError, tk.TclError):
                pass
        self._highlighted = current_index
        if current_index is not None:
            try:
                self.tree.item(str(current_index), tags=("current",))
                self.tree.see(str(current_index))
            except (IndexError, tk.TclError):
                pass

    def _on_canvas_click(self, event) -> None:
        if self.analysis is None:
            return
        width = max(self.canvas.winfo_width(), 100)
        duration = self.analysis.duration
        target = max(0.0, min(event.x / width * duration, duration))
        try:
            self.player.seek(target)
        except PlaybackError as exc:
            self._set_status(str(exc))

    # --------------------------------------------------------------- playback

    def _music_dir(self) -> str:
        home = Path.home()
        for name in ("Musik", "Music", "Musique"):
            candidate = home / name
            if candidate.is_dir():
                return str(candidate)
        return str(home)

    def toggle_tap_mode(self) -> None:
        if self.tap_mode:
            self._end_tap_mode()
            return
        if not self.player.loaded:
            messagebox.showwarning("Hinweis", "Zuerst eine Audiodatei öffnen.")
            return
        if not self.lines:
            messagebox.showwarning("Hinweis", "Zuerst einen Songtext laden (Datei → Songtext laden…).")
            return
        self.tap_mode = True
        self.tap_button.configure(text="⏹ Sync-Modus beenden")
        position = self.player.position()
        if 0.5 < position < max(self.player.duration - 0.5, 0.0):
            current = self._current_line_index(position)
            start_index = min((current + 1) if current is not None else 0, len(self.lines) - 1)
            self._select_index(start_index)
        else:
            self._select_index(0)
            position = 0.0
        self.root.focus_set()
        try:
            self.player.play(position)
            self.play_button.configure(text="⏸ Pause")
        except PlaybackError as exc:
            self._set_status(str(exc))
        self._set_status(
            "Sync-Modus: Leertaste = Zeit setzen & nächste Zeile · "
            "Rücktaste = Zeile zurück · Pause-Knopf = Pause · Esc = beenden"
        )

    def _end_tap_mode(self) -> None:
        self.tap_mode = False
        self.tap_button.configure(text="✋ Manuell syncen")
        self.player.pause()
        self.play_button.configure(text="▶ Wiedergabe")
        self._set_status("Sync-Modus beendet – Zeiten werden gespeichert.")
        self.schedule_autosave()

    def tap_advance(self) -> None:
        if not self.lines:
            return
        index = self._selected_index()
        if index is None or index >= len(self.lines):
            index = 0
        position = self.player.position()
        self.lines[index].start = position
        self.refresh_row(index)
        self.draw_waveform()
        self.mark_dirty(f"Zeile {index + 1} auf {format_time_string(position)} gesetzt.")
        self.root.focus_set()
        if index + 1 < len(self.lines):
            self._select_index(index + 1)
        else:
            self._set_status("Letzte Zeile gesetzt – Esc beendet den Sync-Modus.")

    SPEEDS = {"100 %": 1.0, "75 %": 0.75, "50 %": 0.5, "25 %": 0.25}

    def _on_speed_changed(self, event=None) -> None:
        speed = self.SPEEDS.get(self.speed_var.get(), 1.0)
        self.root.focus_set()
        self.player.set_speed(speed)
        self._set_status(
            f"Wiedergabetempo: {self.speed_var.get()}"
            + (" – Abspielposition bleibt synchron zur Songzeit." if speed != 1.0 else "")
        )

    def toggle_play(self) -> None:
        try:
            if self.player.playing:
                self.player.pause()
                self.play_button.configure(text="▶ Wiedergabe")
            else:
                self.player.play()
                self.play_button.configure(text="⏸ Pause")
        except PlaybackError as exc:
            self._set_status(str(exc))

    def stop_playback(self) -> None:
        self.player.stop()
        self.play_button.configure(text="▶ Wiedergabe")

    # ------------------------------------------------------------------ saving

    def schedule_autosave(self) -> None:
        if self.lrc_path is None or not self.lines:
            return
        if self._autosave_job is not None:
            self.root.after_cancel(self._autosave_job)
        self._autosave_job = self.root.after(1500, lambda: self.save_lrc(auto=True))

    def save_lrc(self, auto: bool = False, manual: bool = False) -> None:
        if not self.lines:
            if manual:
                messagebox.showwarning("Hinweis", "Keine Textzeilen zum Speichern.")
            return
        if self.lrc_path is None:
            audio = self.audio_path
            if audio is None:
                if manual:
                    self.export_as("lrc")
                return
            self.lrc_path = audio.with_suffix(".lrc")
        title = self.audio_path.stem if self.audio_path else self.lrc_path.stem
        try:
            self.lrc_path.write_text(render(self.lines, title=title), encoding="utf-8")
        except Exception as exc:
            self._set_status(f"Speichern fehlgeschlagen: {exc}")
            if manual:
                messagebox.showerror("Fehler", f"Speichern fehlgeschlagen:\n{exc}")
            return
        self.dirty = False
        self._autosave_job = None
        prefix = "Automatisch gespeichert: " if auto else "Gespeichert: "
        self._set_status(f"{prefix}{self.lrc_path}")

    def export_as(self, kind: str) -> None:
        if not self.lines:
            messagebox.showwarning("Hinweis", "Keine Textzeilen zum Exportieren.")
            return
        default = (self.lrc_path or Path("lyrics")).with_suffix(f".{kind}")
        path = filedialog.asksaveasfilename(
            title=f"Als {kind.upper()} exportieren",
            defaultextension=f".{kind}",
            initialfile=default.name,
            filetypes=[(kind.upper(), f"*.{kind}"), ("Alle Dateien", "*.*")],
        )
        if not path:
            return
        if kind == "lrc":
            content = render(self.lines, title=(self.audio_path.stem if self.audio_path else None))
        elif kind == "srt":
            content = exporters.render_srt(self.lines)
        else:
            content = exporters.render_plain(self.lines)
        try:
            Path(path).write_text(content, encoding="utf-8")
        except Exception as exc:
            messagebox.showerror("Fehler", f"Export fehlgeschlagen:\n{exc}")
            return
        self._set_status(f"Exportiert: {path}")

    # --------------------------------------------------------------- settings

    def open_settings(self) -> None:
        def save(new_settings: dict) -> None:
            self.settings.update(new_settings)
            save_settings(self.settings)
            apply_api_key_settings(self.settings)
            self._set_status("Einstellungen gespeichert.")

        SettingsDialog(self.root, self.settings, on_save=save)

    # ------------------------------------------------------- translation diagnostics

    def test_translation(self) -> None:
        self._set_status("Teste Übersetzungs-Engines …")
        self._run_worker(self._test_translation_worker)

    def _test_translation_worker(self) -> None:
        from .translate import available_api_engine

        sample = "I walk a lonely road"
        target = self.settings.get("target_lang", "de")
        engine = self.settings.get("translation_engine", "auto")
        lines: list[str] = []
        api = available_api_engine()
        lines.append(
            f"API-Key erkannt: {api}"
            if api
            else "Kein API-Key gesetzt (DEEPL_API_KEY / MISTRAL_API_KEY / OPENAI_API_KEY) – "
            "DeepL-Key unter Extras → Einstellungen eintragen und Speichern klicken"
        )
        if api:
            try:
                api_result = translate_lines([sample], target=target, source="en", engine=api)
                lines.append(f"{api.upper()}-Testanfrage: OK ('{api_result[0]}')")
            except Exception as exc:
                lines.append(
                    f"{api.upper()}-Testanfrage: FEHLER ({exc}) – Key prüfen "
                    "(DeepL-Free-Keys enden auf ':fx')"
                )
        web = webtranslate.translate_one(sample, target, "en")
        lines.append(
            f"Online-Web-Dienst: OK ('{web}')" if web else "Online-Web-Dienst: NICHT erreichbar"
        )
        try:
            offline = translate_lines([sample], target=target, source="en", engine="offline")
            lines.append(f"Offline (argos-translate): OK ('{offline[0]}')")
        except Exception as exc:
            lines.append(f"Offline (argos-translate): nicht verfügbar ({exc})")
        self.queue.put(("test_result", engine, target, "\n".join(f"• {line}" for line in lines)))

    def _show_test_result(self, engine: str, target: str, details: str) -> None:
        self._set_status("Übersetzungs-Diagnose abgeschlossen.")
        self._set_progress(None)
        messagebox.showinfo(
            "Übersetzungs-Diagnose",
            f"Engine-Einstellung: {engine}\nZielsprache: {target}\n\n{details}\n\n"
            "Tipp: 'Online' funktioniert nur mit Internet; 'Offline' benötigt\n"
            "argos-translate (siehe Hinweis in den Einstellungen).",
        )

    # ----------------------------------------------------------------- updates

    def check_updates(self) -> None:
        self._set_status("Suche nach Updates …")
        self._run_worker(self._update_worker)

    def _update_worker(self) -> None:
        try:
            info = updater.check_for_update()
            self.queue.put(("update_info", info))
        except updater.UpdateError as exc:
            self.queue.put(("error", f"Update-Prüfung fehlgeschlagen: {exc}"))

    def _show_update_info(self, info: updater.UpdateInfo) -> None:
        self._set_status(info.detail)
        if not info.available:
            messagebox.showinfo("Updates", info.detail)
            return
        if not messagebox.askyesno("Update verfügbar", f"{info.detail}\n\nJetzt herunterladen und installieren?"):
            return
        self._set_progress(0.5)
        self._set_status("Lade Update herunter …")

        def worker():
            try:
                updater.apply_update(log=lambda text: self.queue.put(("status", text)))
                self.queue.put(("update_applied",))
            except updater.UpdateError as exc:
                self.queue.put(("error", f"Update fehlgeschlagen: {exc}"))

        self._run_worker(worker)

    def _restart_app(self) -> None:
        try:
            subprocess.Popen(
                updater.relaunch_command(app_root=updater.app_root()),
                cwd=str(updater.app_root()),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                start_new_session=True,
            )
        except Exception:
            pass
        self.root.destroy()

    def show_about(self) -> None:
        messagebox.showinfo(
            "Über LyricSync",
            f"LyricSync {__version__}\n\n"
            "Synchronisiert Audiodateien mit Liedtexten und erzeugt LRC-Dateien.\n"
            "Automatische Erkennung von Gesangsabschnitten und Wortzeiten (Whisper),\n"
            "zeilenweise Übersetzung englischer Texte, manuelle Feinbearbeitung,\n"
            "Import/Export (LRC, SRT, TXT) und Update-Prüfung im Menü 'Hilfe'.\n\n"
            f"Copyright © by eMBeOeL {CURRENT_YEAR} – unterstützt von Vibe. Alle Rechte vorbehalten.\n\n"
            + APP_URL,
        )

    # ------------------------------------------------------------------- close

    def _on_close(self) -> None:
        self.player.stop()
        if self.dirty:
            if messagebox.askyesnocancel("Beenden", "Es gibt ungespeicherte Änderungen. Jetzt speichern?"):
                self.save_lrc(manual=True)
        self.root.destroy()


def main() -> int:
    root = tk.Tk()
    try:
        style = ttk.Style(root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
    except Exception:
        pass
    LyricsSyncApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
