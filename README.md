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
- **Drei Übersetzungs-Engines**: Automatisch DeepL, Mistral oder OpenAI
  (je nach gesetztem API-Key) verwenden, sonst offline mit
  [argos-translate](https://www.argos-translate.com/) (`pip install lyricsync[offline]`).
- **Übersetzungsqualität**: Die API-Engines übersetzen idiomatisch und frei
  statt Wort für Wort.
- **Übersetzung als eigene Datei**: Neben der LRC wird automatisch eine
  Textdatei nur mit den übersetzten Zeilen gespeichert (z. B. `song.de.txt`).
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

### Bereits getimtes LRC nur übersetzen

```bash
lyricsync translate song.lrc --lang de
# -> song.de.lrc
```

### LRC samt Übersetzung auf einen Schlag löschen

```bash
lyricsync clear song.lrc
# löscht song.lrc und die zugehörigen Übersetzungs-Dateien (z. B. song.de.txt)

lyricsync clear song.lrc --empty     # Dateien leeren, statt sie zu löschen
lyricsync clear song.lrc --dry-run   # nur anzeigen, was gelöscht würde
```

### Optionen (Auszug)

| Option | Bedeutung |
| --- | --- |
| `-o, --output` | Ausgabedatei (Standard: neben der Audiodatei) |
| `--lang` | Zielsprache (Standard: `de`) |
| `--source` | Quellsprache (Standard: `en`) |
| `--engine` | `auto` (DeepL/Mistral/OpenAI falls Key gesetzt, sonst offline), `api`, `deepl`, `offline` |
| `--translation-output` | Pfad der Übersetzungs-Datei (Standard: automatisch, z. B. `song.de.txt` neben der LRC) |
| `--model` | Whisper-Modell: `tiny`, `base`, `small`, `medium`, `large-v3` (Standard: `small`) |
| `--device` | `cpu` oder `cuda` |
| `--offset` | Alle Zeitstempel in Sekunden verschieben (z. B. `0.5` oder `-0.3`) |
| `--realign` | Neu ausrichten, auch wenn die Lyrics schon Zeitstempel haben |
| `--title` / `--artist` | `[ti:]`- bzw. `[ar:]`-Metadatum in der LRC |

## Übersetzungs-Engines

- **DeepL** (empfohlen, beste Qualität auf Deutsch): Setze `DEEPL_API_KEY` in
  der Umgebung. Free-Keys (`...:fx`) nutzen automatisch den Free-Endpoint,
  Pro-Keys den Pro-Endpoint. Bei `--engine auto` hat DeepL Vorrang.
- **API**: Setze `MISTRAL_API_KEY` oder `OPENAI_API_KEY` in der Umgebung. Alle
  Zeilen werden in einem Request mit Nummerierung übersetzt, damit die
  Zeilenzuordnung erhalten bleibt.
- **Offline**: argos-translate, keine Keys, läuft lokal. Installation siehe oben.
  Übersetzt wörtlicher als die API-Engines.

Beispiel mit DeepL:

```bash
export DEEPL_API_KEY=...
lyricsync sync song.mp3 lyrics.txt --engine deepl
```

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

Zusätzlich entsteht `song.de.txt` mit nur den übersetzten Zeilen:

```text
Ich gehe eine einsame Straße
Der einzige, den ich je gekannt habe
```

## Tests

```bash
pip install -e '.[dev]'
pytest
```
