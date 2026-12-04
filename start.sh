#!/usr/bin/env bash
# Startet die LyricSync-GUI; legt die Umgebung an, falls sie fehlt.
# Alle Ausgaben landen in ~/.lyricsync-start.log, damit Fehler beim Start
# über das Anwendungsmenü (ohne Terminal) sichtbar bleiben.
LOG="$HOME/.lyricsync-start.log"
cd "$(dirname "$0")" || exit 1
exec >> "$LOG" 2>&1

echo "===== $(date '+%Y-%m-%d %H:%M:%S') LyricSync wird gestartet ====="

if ! command -v python3 >/dev/null 2>&1; then
    echo "FEHLER: python3 ist nicht installiert (sudo apt install python3-venv python3-tk libportaudio2)"
    exit 1
fi

if [ ! -x .venv/bin/python ]; then
    echo "Erstelle virtuelle Umgebung ..."
    python3 -m venv .venv || { echo "FEHLER: Virtuelle Umgebung konnte nicht erstellt werden"; exit 1; }
fi

if [ ! -x .venv/bin/lyricsync-gui ]; then
    echo "LyricSync ist nicht installiert - Installation läuft (beim ersten Mal einige Minuten, bitte warten) ..."
    .venv/bin/pip install --upgrade pip
    .venv/bin/pip install -e . || { echo "FEHLER: Installation fehlgeschlagen - Ausgabe oben beachten"; exit 1; }
fi

if ! .venv/bin/python -c "import tkinter" >/dev/null 2>&1; then
    echo "WARNUNG: tkinter fehlt in der Python-Installation. Bitte ausführen: sudo apt install python3-tk"
fi

echo "Starte: .venv/bin/lyricsync-gui $@"
exec .venv/bin/lyricsync-gui "$@"
