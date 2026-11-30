# lyricsync

Eine Kommandozeilen-App, die vorhandene Audiodateien automatisch mit vorhandenen
Liedtexten synchronisiert (Zeilen-Ausrichtung per Whisper-Wortzeitstempel) und den
Text zeilenweise übersetzt. Die übersetzte Zeile steht in der LRC-Ausgabe direkt
unter der Originalzeile (gleicher Zeitstempel).

## Features

- **Automatische Synchronisation**: Liedtext (.txt oder .lrc) wird über eine
  Wort-für-Wort-Transkription (faster-whisper) per Fuzzy-Matching auf die
  Audiodatei ausgerichtet.
- **Zeilenweise Übersetzung**: Englische Zeilen werden übersetzt (Standard: Deutsch,
  Zielsprache frei wählbar via `--lang`).
- **Zwei Übersetzungs-Engines**: Automatisch eine Chat-API (Mistral oder OpenAI,
  je nach gesetztem API-Key) verwenden, sonst offline mit
  [argos-translate](https://www.argos-translate.com/) (`pip install lyricsync[offline]`).
- **LRC-Ausgabe** inklusive `[ti:]`/`[ar:]`-Metadaten.
- Bereits getimte `.lrc`-Eingaben werden ohne erneute Ausrichtung übernommen.

## Installation

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
# optional für Offline-Übersetzung ohne API-Key:
pip install -e '.[offline]'
```

Für die grafische Oberfläche wird Tk benötigt (bei den meisten Distributionen
dabei, sonst z. B. unter Debian/Ubuntu: `sudo apt install python3-tk`).

Für die Offline-Übersetzung wird zusätzlich ein Sprachpaket benötigt, z. B.:

```bash
argospm install translate-en_de
```

## Verwendung

### Audio + Lyrics synchronisieren und übersetzen

```bash
lyricsync sync song.mp3 lyrics.txt
# -> song.lrc

lyricsync sync song.mp3 lyrics.txt -o song.lrc --lang de --model small
lyricsync sync song.flac lyrics.lrc --lang fr --engine offline
```

Ablauf bei `sync`:

1. Audiodatei wird mit faster-whisper transkribiert (Wortzeitstempel).
2. Jede Textzeile wird per Fuzzy-Matching (monotone, globale Token-Ausrichtung)
   auf die transkribierten Worte gemappt; Zeilen ohne Treffer werden zwischen
   den Nachbarzeilen interpoliert.
3. Zeilen werden übersetzt (`--engine auto|api|offline`).
4. LRC wird geschrieben – jede Übersetzung steht mit gleichem Zeitstempel
   direkt unter der Originalzeile.

### Grafische Oberfläche (Linux)

```bash
lyricsync-gui
```

Die GUI bietet:

- **Batch-Verarbeitung**: Ordner mit Audiodateien wählen – jede Datei wird mit
einer Lyrics-Datei desselben Namens (`song.mp3` + `song.txt`/`song.lrc`)
verarbeitet, optional inkl. Unterordner.
- Fortschrittsbalken, Protokoll-Fenster und Abbrechen nach der aktuellen Datei.
- Optionen: Zielsprache, Quellsprache, Übersetzungs-Engine, Whisper-Modell,
Zeit-Offset, Ausgabeordner, Vorhandene-LRC-überschreiben.
- Das Whisper-Modell wird einmal geladen und für die gesamte Wiedergabeliste
wiederverwendet.

### Batch-Verarbeitung per CLI

```bash
lyricsync batch /pfad/zum/musikordner
lyricsync batch /pfad/zum/musikordner -r --lang de --engine offline
lyricsync batch /pfad/zum/musikordner --output-dir /pfad/zum/lrc --no-overwrite
```

`batch` sucht im Ordner (mit `-r` auch in Unterordnern) alle Audiodateien und
verarbeitet jedes Paar aus Audiodatei und Lyrics-Datei desselben Namens.
Ergebnis-Zusammenfassung am Ende: `X ok, Y Fehler.`

### Bereits getimtes LRC nur übersetzen

```bash
lyricsync translate song.lrc --lang de
# -> song.de.lrc
```

### Optionen (Auszug)

| Option | Bedeutung |
| --- | --- |
| `-o, --output` | Ausgabedatei (Standard: neben der Audiodatei) |
| `--lang` | Zielsprache (Standard: `de`) |
| `--source` | Quellsprache (Standard: `en`) |
| `--engine` | `auto` (API falls Key gesetzt, sonst offline), `api`, `offline` |
| `--model` | Whisper-Modell: `tiny`, `base`, `small`, `medium`, `large-v3` (Standard: `small`) |
| `--device` | `cpu` oder `cuda` |
| `--offset` | Alle Zeitstempel in Sekunden verschieben (z. B. `0.5` oder `-0.3`) |
| `--realign` | Neu ausrichten, auch wenn die Lyrics schon Zeitstempel haben |
| `--title` / `--artist` | `[ti:]`- bzw. `[ar:]`-Metadatum in der LRC |

## Übersetzungs-Engines

- **API** (empfohlen, beste Qualität): Setze `MISTRAL_API_KEY` oder
  `OPENAI_API_KEY` in der Umgebung. Alle Zeilen werden in einem Request mit
  Nummerierung übersetzt, damit die Zeilenzuordnung erhalten bleibt.
- **Offline**: argos-translate, keine Keys, läuft lokal. Installation siehe oben.

## Ausgabeformat

```lrc
[ti:Song]
[re:lyricsync]
[offset:0]

[00:12.35] I walk a lonely road
[00:12.35] Ich gehe eine einsame Straße
[00:15.20] The only one that I have ever known
[00:15.20] Der einzige, den ich je gekannt habe
```

## Tests

```bash
pip install -e '.[dev]'
pytest
```
