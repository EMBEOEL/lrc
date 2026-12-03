#!/usr/bin/env bash
# Startet die LyricSync-GUI; legt die Umgebung an, falls sie fehlt.
cd "$(dirname "$0")"
if [ ! -x .venv/bin/lyricsync-gui ]; then
    echo "Erste Einrichtung läuft (einmalig, bitte warten) ..."
    python3 -m venv .venv
    .venv/bin/pip install --quiet --upgrade pip
    .venv/bin/pip install --quiet -e .
fi
exec .venv/bin/lyricsync-gui "$@"
