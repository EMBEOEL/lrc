#!/usr/bin/env bash
# Installiert LyricSync mit virtueller Umgebung und Desktop-Starter.
set -e
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
    echo "Fehler: python3 ist nicht installiert (sudo apt install python3-venv python3-tk python3-pip libportaudio2)" >&2
    exit 1
fi

echo "[1/4] Virtuelle Umgebung prüfen/erstellen ..."
if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv
fi

echo "[2/4] Tk-Unterstützung prüfen ..."
if ! .venv/bin/python -c "import tkinter" >/dev/null 2>&1; then
    echo "WARNUNG: tkinter fehlt. Bitte ausführen: sudo apt install python3-tk" >&2
fi

echo "[3/4] Abhängigkeiten installieren (dauert beim ersten Mal einige Minuten) ..."
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet -e .

echo "[4/4] Desktop-Starter anlegen ..."
chmod +x start.sh
mkdir -p "$HOME/.local/share/applications"
APP_DIR="$(pwd)"
cat > "$HOME/.local/share/applications/lyricsync.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=LyricSync
GenericName=Liedtext-Synchronisation
Comment=Audiodateien mit Liedtexten zu LRC synchronisieren
Exec=$APP_DIR/start.sh
Path=$APP_DIR
Icon=audio-x-generic
Terminal=false
StartupNotify=false
Categories=AudioVideo;Audio;
EOF
chmod +x "$HOME/.local/share/applications/lyricsync.desktop"
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
fi

echo
echo "Fertig! LyricSync findest du jetzt im Anwendungsmenü als 'LyricSync'"
echo "(oder starte ihn direkt mit: $APP_DIR/start.sh)."
echo "Bei Startproblemen: ~/.lyricsync-start.log ansehen oder im Terminal 'bash start.sh' ausführen."
