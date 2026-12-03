#!/usr/bin/env bash
# Installiert LyricSync mit virtueller Umgebung und Desktop-Starter.
set -e
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
    echo "Fehler: python3 ist nicht installiert (sudo apt install python3-venv python3-tk libportaudio2)" >&2
    exit 1
fi

echo "[1/3] Virtuelle Umgebung prüfen/erstellen ..."
if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv
fi

echo "[2/3] Abhängigkeiten installieren (dauert beim ersten Mal einige Minuten) ..."
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet -e .

echo "[3/3] Desktop-Starter anlegen ..."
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
Categories=AudioVideo;Audio;
EOF

echo
echo "Fertig! LyricSync findest du jetzt im Anwendungsmenü als 'LyricSync'"
echo "(oder starte ihn direkt mit: $APP_DIR/start.sh)."
