# LyricSync

Copyright © by eMBeOeL 2026 – unterstützt von Vibe. Alle Rechte vorbehalten.

Eine Python-App, die Audiodateien automatisch mit Liedtexten synchronisiert und
eine LRC-Datei erzeugt – mit grafischer Oberfläche, Wiedergabe, Wellenform,
manueller Feinbearbeitung und zeilenweiser Übersetzung. Die übersetzte Zeile
steht in der LRC-Ausgabe direkt unter der Originalzeile (gleicher Zeitstempel,
nicht separat synchronisiert).

## Features

- **Grafische Oberfläche** (`lyricsync-gui`): Wellenform mit markierten
  Gesangsabschnitten, Abspielkopf, Klick zum Spulen, Zeilentabelle mit
  Start/Ende/Text/Übersetzung.
- **Automatische Synchronisation**: Liedtext (.txt oder .lrc) wird per
  Wort-für-Wort-Transkription (faster-whisper) per Fuzzy-Matching auf die
  Audiodatei ausgerichtet. Ohne Whisper erkennt die App Gesangsabschnitte per
  Sprachaktivitäts-Analyse und verteilt die Zeilen automatisch darauf.
- **Instrumentalpassagen automatisch erkennen**: Nach dem Auto-Sync mit
  Whisper werden Wortlücken ab 2 Sekunden – einschließlich Intro und Outro –
  mit ♪ gekennzeichnet. Die Funktion ist standardmäßig aktiviert und lässt
  sich in *Extras → Einstellungen* abschalten. Vorhandene Liedtextzeilen und
  manuell gesetzte ♪-Zeilen werden nicht überschrieben oder doppelt belegt.
  Ohne Whisper-Wortzeiten zeigt die App einen entsprechenden Hinweis.
- **Instrumentalpassagen im manuellen Sync**: **Strg + Leertaste** oder **N**
  fügt hinter der bereits synchronisierten Zeile an der aktuellen
  Abspielposition eine ♪-Zeile ein und wählt die nächste Liedtextzeile. Die
  nächste normale **Leertaste** setzt deren Zeit und beendet die ♪-Passage
  automatisch. Die Notenzeilen werden nicht übersetzt.
- **Songtext online suchen**: Suche über [lrclib.net](https://lrclib.net) –
  nach Interpret/Titel oder frei. Bereits synchronisierte Liedtexte werden mit
  Zeitstempeln übernommen. Wenn keine Internetverbindung besteht, kann der
  Text manuell eingegeben oder importiert werden.
- **Zeilenweise Übersetzung**: Englische Zeilen werden automatisch erkannt und
  übersetzt (Standard: Deutsch) – nach dem Auto-Sync auf Wunsch automatisch.
  Übersetzungs-Engines (wahlweise in *Extras → Einstellungen*): automatisch
  **DeepL**, Mistral/OpenAI (je nach gesetztem API-Key), sonst ein
  kostenloser Web-Dienst (zwei Google-Endpunkte mit MyMemory-Fallback) oder
  vollständig offline mit [argos-translate](https://www.argos-translate.com/)
  (`pip install lyricsync[offline]`). Die API-Engines übersetzen idiomatisch
  und frei statt Wort für Wort.
- **Diagnose**: *Extras → Übersetzung testen* zeigt, welche Engines auf dem
  aktuellen System funktionieren.
- **Manuelle Bearbeitung**: Zeiten antippen (F5 an der Abspielposition),
  ±0,1 s verschieben, alle Zeiten gemeinsam verschieben, Zeilen einfügen,
  löschen und bearbeiten – oder den gesamten Text inklusive Übersetzung auf
  einen Schlag löschen (*Bearbeiten → Gesamten Text löschen…*).
- **Automatisches Speichern**: Änderungen werden automatisch als `.lrc` neben
  der Audiodatei gespeichert; zusätzlich Strg+S und Export-Menü.
- **Import/Export**: Audiodateien, `.txt`/`.lrc` importieren; als
  **LRC**, **SRT** oder Text exportieren – alles im Menü *Datei*.
- **Update-Button**: Knopf *⟳ Update suchen* in der Werkzeugleiste oder Menü
  *Hilfe → Nach Updates suchen…* prüft GitHub auf eine neuere Version und
  installiert das Update auf Knopfdruck.
- **Offline-fähig**: Analyse, Synchronisation, Wiedergabe, Bearbeitung und
  Speichern laufen komplett lokal; Netz wird nur für Suche/Übersetzung/Updates
  genutzt (mit freundlicher Fehlermeldung, wenn offline).

## Installation

### Ein-Klick-Installation (empfohlen, Linux)

```bash
sudo apt install -y python3-venv python3-tk python3-pip libportaudio2
git clone https://github.com/EMBEOEL/lrc && cd lrc
bash install.sh
```

Danach startet die App über den Menüeintrag **LyricSync** im
Anwendungsmenü – oder jederzeit über `./start.sh` im Projektordner.

### Fehlersuche: App startet nicht über den Menü-Button

1. Im Terminal im Projektordner `bash start.sh` ausführen – dort sieht man
   den Fehler direkt. Alle Startausgaben landen zusätzlich in
   `~/.lyricsync-start.log` (auch beim Start über den Menü-Button).
2. Falls die Meldung `tkinter fehlt` kommt: `sudo apt install python3-tk`.
3. Falls der Menüeintrag fehlt oder ins Leere läuft: `bash install.sh`
   erneut ausführen – er schreibt `~/.local/share/applications/lyricsync.desktop`
   neu und aktualisiert die Menü-Datenbank.

### Manuelle Installation

**Linux (Debian/Ubuntu):** zuerst Systempakete installieren:

```bash
sudo apt install -y python3-venv python3-tk python3-pip libportaudio2
```

Dann:

```bash
git clone https://github.com/EMBEOEL/lrc && cd lrc
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e .
# optional für Offline-Übersetzung ohne API-Key:
pip install -e '.[offline]'
```

Hinweis: `source .venv/bin/activate` muss in jeder neuen Terminalsitzung
erneut ausgeführt werden, bevor `lyricsync-gui` gestartet wird. Alternativ
direkt `.venv/bin/lyricsync-gui` aufrufen.

Für maximale Synchronisations-Präzision empfiehlt sich `faster-whisper`
(ist Standard-Abhängigkeit). Ohne funktionierende Audioausgabe bitte die
PortAudio-Installation prüfen (`pip install sounddevice`).

## GUI starten

```bash
lyricsync-gui
# oder
python -m lyricsync.gui
# oder über die CLI
lyricsync gui
```

### Bedienung (GUI)

1. **Audio öffnen** – Wellenform und Gesangsabschnitte werden angezeigt.
2. **Songtext laden** – über *Datei → Songtext online suchen…* (lrclib.net),
   *Songtext importieren* (.txt/.lrc) oder *manuell hinzufügen*. Ist bereits
   eine `song.lrc` neben der Audiodatei, wird sie automatisch geladen.
3. **▶ Auto-Sync** (F9) – zeilenweise Zeitstempel werden automatisch
   erzeugt (Whisper-Wortzeiten, sonst Sprachaktivitäts-Erkennung).
4. **Übersetzen** (F8) – englische Zeilen werden übersetzt und unter der
   jeweiligen Zeile abgelegt (ohne eigene Synchronisation).
5. **Feinschliff** – Doppelklick bearbeitet eine Zeile, F5 setzt den
   Zeitstempel an die aktuelle Abspielposition, ±0,1 s korrigiert Einzelzeilen,
   *Alle verschieben…* korrigiert einen globalen Offset.

### Manuelle Synchronisation (Sync-Modus)

Für perfekte Ergebnisse von Hand: *Extras → Manuell synchronisieren*
(F6) oder der Toolbar-Knopf **✋ Manuell syncen**. Die Wiedergabe startet,
und bei jedem Tastendruck auf die **Leertaste** wird die aktuelle Abspielzeit
in die ausgewählte Liedtextzeile geschrieben und die nächste Zeile ausgewählt.
**Strg + Leertaste** oder **N** fügt stattdessen eine ♪-Zeile für eine
Instrumentalpassage hinter der letzten synchronisierten Zeile ein und wählt
die nächste Liedtextzeile. Deren nächste
normale Leertaste setzt gleichzeitig das Ende der ♪-Passage.
**Rücktaste** springt eine Zeile zurück (zum Korrigieren), **P** oder der
**Pause-Knopf** pausiert, **Esc** beendet den Modus. Änderungen werden
automatisch gespeichert.

Über das **Tempo**-Feld neben der Zeitanzeige lässt sich die Wiedergabe auf
75 %, 50 % oder 25 % verlangsamen – ideal im Sync-Modus, um in Ruhe zu tippen.
Die Abspielposition bleibt dabei stets der echten Songzeit zugeordnet, alle
gesetzten Zeitstempel stimmen also auch bei verlangsamter Wiedergabe.

Datei-Dialoge öffnen standardmäßig im Ordner *Musik* (bzw. *Music*).
6. **Speichern** – passiert automatisch; Export als LRC/SRT/TXT im Menü.

### Tastenkürzel

| Taste | Aktion |
| --- | --- |
| `Strg+O` | Audio öffnen |
| `Strg+I` | Songtext importieren |
| `Strg+S` | LRC speichern |
| `Strg+E` | Zeile bearbeiten |
| `F5` | Zeit an Abspielposition übernehmen |
| `F6` | Sync-Modus (manuell synchronisieren) |
| `F8` | Übersetzen |
| `F9` | Auto-Sync |
| `Leertaste` | Im Sync-Modus Liedtextzeit setzen |
| `P` | Wiedergabe/Pause |
| `Strg+Leertaste` oder `N` | Im Sync-Modus ♪ für eine Instrumentalpassage einfügen |
| `Entf` | Zeile löschen |

## CLI

Die Kommandozeile bleibt vollständig nutzbar:

```bash
lyricsync sync song.mp3 lyrics.txt          # -> song.lrc
lyricsync sync song.mp3 lyrics.txt -o song.lrc --lang de --model small
lyricsync sync song.flac lyrics.lrc --lang fr --engine offline
lyricsync translate song.lrc --lang de      # bereits getimtes LRC übersetzen
lyricsync gui                               # GUI starten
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
| `--lang` | Zielsprache der Übersetzung (Standard: `de`) |
| `--source` | Quellsprache (Standard: `en`) |
| `--engine` | `auto` (DeepL/API-Key falls gesetzt, sonst Web/Offline), `api`, `deepl`, `web`, `offline` |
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
- **Web** (Standard ohne API-Key): kostenloser Google-Übersetzungs-Endpunkt,
  Fallback MyMemory. Benötigt Internet.
- **Offline**: argos-translate, keine Keys, läuft lokal. Installation siehe
  oben; zusätzlich Sprachpaket, z. B. `argospm install translate-en_de`.
  Übersetzt wörtlicher als DeepL und die API-Engines.

Beispiel mit DeepL:

```bash
export DEEPL_API_KEY=...
lyricsync sync song.mp3 lyrics.txt --engine deepl
```

## Ausgabeformat

```lrc
[ti:Song]
[re:lyricsync]
[x-lyricsync-translations:1,3]
[offset:0]

[00:12.35] I walk a lonely road
[00:12.35] Ich gehe eine einsame Straße
[00:15.20] The only one that I have ever known
[00:15.20] Der einzige, den ich je gekannt habe
```

Das Metadatum `x-lyricsync-translations` markiert Übersetzungszeilen eindeutig.
Ältere Dateien ohne diese Markierung werden nicht mehr allein aufgrund
identischer Zeitstempel als Original und Übersetzung zusammengeführt.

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

## Urheberrecht

Copyright © by eMBeOeL 2026 – unterstützt von Vibe. Alle Rechte vorbehalten.

Die App und ihr Quellcode sind kopiergeschützt (siehe `LICENSE`): Vervielfältigung,
Verbreitung oder Weitergabe – auch auszugsweise – nur mit schriftlicher
Zustimmung des Urhebers. Die mit der App erzeugten LRC-, SRT- und TXT-Dateien
gehören den jeweiligen Nutzern.
