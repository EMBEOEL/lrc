from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .lrc import render
from .lyrics import parse_lyrics
from .syncer import API_ENGINES, SyncOptions, SyncRunner, apply_offset, find_pairs
from .translate import TranslationError, translate_lines


def cmd_sync(args) -> int:
    audio = Path(args.audio)
    if not audio.exists():
        print(f"Fehler: Audiodatei nicht gefunden: {audio}", file=sys.stderr)
        return 1
    lyrics = Path(args.lyrics)
    if not lyrics.exists():
        print(f"Fehler: Lyrics-Datei nicht gefunden: {lyrics}", file=sys.stderr)
        return 1

    options = SyncOptions(
        lang=args.lang,
        source=args.source,
        engine=args.engine,
        model=args.model,
        device=args.device,
        compute_type=args.compute_type,
        offset=args.offset,
        realign=args.realign,
    )

    def on_event(event):
        if event["type"] == "log":
            print(event["message"], file=sys.stderr)
        elif event["type"] == "file_done":
            result = event["result"]
            if result.status == "error":
                print(f"Fehler bei {result.audio.name}: {result.message}", file=sys.stderr)
            else:
                print(f"Fertig: {result.output}", file=sys.stderr)

    runner = SyncRunner(options, on_event=on_event)
    results = runner.process([(audio, lyrics)])
    return 0 if results and results[0].status == "ok" else 1


def cmd_batch(args) -> int:
    folder = Path(args.folder)
    if not folder.is_dir():
        print(f"Fehler: Ordner nicht gefunden: {folder}", file=sys.stderr)
        return 1
    pairs = find_pairs(folder, recursive=args.recursive)
    if not pairs:
        print("Fehler: keine Audio+Lyrics-Paare gefunden.", file=sys.stderr)
        return 1
    print(f"{len(pairs)} Paar/Paare gefunden.", file=sys.stderr)

    options = SyncOptions(
        lang=args.lang,
        source=args.source,
        engine=args.engine,
        model=args.model,
        device=args.device,
        compute_type=args.compute_type,
        offset=args.offset,
        realign=args.realign,
        overwrite=args.overwrite,
        output_dir=Path(args.output_dir) if args.output_dir else None,
    )

    def on_event(event):
        if event["type"] == "log":
            print(event["message"], file=sys.stderr)
        elif event["type"] == "file_done":
            result = event["result"]
            if result.status == "error":
                print(f"Fehler bei {result.audio.name}: {result.message}", file=sys.stderr)
            elif result.status == "skipped":
                print(f"Übersprungen: {result.audio.name} ({result.message})", file=sys.stderr)
            else:
                print(f"Fertig: {result.output}", file=sys.stderr)

    runner = SyncRunner(options, on_event=on_event)
    results = runner.process(pairs)
    errors = [r for r in results if r.status == "error"]
    print(f"{len(results) - len(errors)} ok, {len(errors)} Fehler.", file=sys.stderr)
    return 1 if errors else 0


def cmd_translate(args) -> int:
    lines = parse_lyrics(args.lyrics)
    if not lines:
        print("Fehler: keine Textzeilen gefunden.", file=sys.stderr)
        return 1
    if not all(line.start is not None for line in lines):
        print("Fehler: LRC-Datei enthält Zeilen ohne Zeitstempel.", file=sys.stderr)
        return 1
    apply_offset(lines, args.offset)
    try:
        translations = translate_lines(
            [line.text for line in lines], target=args.lang, source=args.source, engine=args.engine
        )
    except TranslationError as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 1
    for line, translation in zip(lines, translations):
        line.translation = translation
    output = Path(args.output) if args.output else Path(args.lyrics).with_name(
        Path(args.lyrics).stem + f".{args.lang}.lrc"
    )
    output.write_text(render(lines, title=args.title), encoding="utf-8")
    print(f"Fertig: {output}", file=sys.stderr)
    return 0


def _add_sync_arguments(parser: argparse.ArgumentParser, single: bool) -> None:
    parser.add_argument("--lang", default="de", help="Zielsprache der Übersetzung (Standard: de)")
    parser.add_argument("--source", default="en", help="Quellsprache (Standard: en)")
    parser.add_argument("--engine", default="auto", choices=["auto", "api", "offline"], help="Übersetzungsmaschine")
    parser.add_argument("--model", default="small", help="Whisper-Modell (tiny, base, small, medium, large-v3)")
    parser.add_argument("--device", default="auto", help="Gerät: cpu oder cuda")
    parser.add_argument("--compute-type", default=None, help="z. B. int8, float16")
    parser.add_argument("--offset", type=float, default=0.0, help="Verschiebung aller Zeitstempel in Sekunden")
    parser.add_argument("--realign", action="store_true", help="Ausrichtung erzwingen, auch wenn Lyrics schon Zeitstempel haben")
    if single:
        parser.add_argument("-o", "--output", help="Ausgabe-LRC (Standard: neben der Audiodatei)")
    else:
        parser.add_argument("--output-dir", help="Ausgabeordner (Standard: neben den Audiodateien)")
        parser.add_argument("--no-overwrite", dest="overwrite", action="store_false", help="vorhandene LRC-Dateien überspringen")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lyricsync",
        description="Richtet Liedtexte an Audiodateien aus und ergänzt eine zeilenweise Übersetzung. Ausgabe: LRC.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sync = sub.add_parser("sync", help="eine Audio+Lyrics-Datei verarbeiten")
    sync.add_argument("audio", help="Audiodatei (mp3, wav, flac, m4a, ...)")
    sync.add_argument("lyrics", help="Textdatei mit Liedtext (.txt oder .lrc)")
    sync.add_argument("--title", default=None, help="Titel-Metadatum [ti:]")
    sync.add_argument("--artist", default=None, help="Künstler-Metadatum [ar:]")
    _add_sync_arguments(sync, single=True)
    sync.set_defaults(func=cmd_sync)

    batch = sub.add_parser("batch", help="ganzen Ordner mit Audio+Lyrics-Paaren verarbeiten")
    batch.add_argument("folder", help="Ordner mit Audiodateien und Lyrics (.txt/.lrc, gleicher Dateiname)")
    batch.add_argument("-r", "--recursive", action="store_true", help="Unterordner einbeziehen")
    _add_sync_arguments(batch, single=False)
    batch.set_defaults(func=cmd_batch)

    translate = sub.add_parser("translate", help="bereits getimtes LRC um Übersetzung ergänzen")
    translate.add_argument("lyrics", help="LRC-Datei mit Zeitstempeln")
    translate.add_argument("-o", "--output", help="Ausgabe-LRC")
    translate.add_argument("--lang", default="de", help="Zielsprache der Übersetzung (Standard: de)")
    translate.add_argument("--source", default="en", help="Quellsprache (Standard: en)")
    translate.add_argument("--engine", default="auto", choices=["auto", "api", "offline"], help="Übersetzungsmaschine")
    translate.add_argument("--offset", type=float, default=0.0, help="Verschiebung aller Zeitstempel in Sekunden")
    translate.add_argument("--title", default=None, help="Titel-Metadatum [ti:]")
    translate.set_defaults(func=cmd_translate)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
