from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .align import align_lines
from .lrc import render
from .lyrics import parse_lyrics
from .model import LyricLine, Word
from .translate import TranslationError, translate_lines


def transcribe(audio: Path, model: str, device: str, compute_type: str | None) -> tuple[list[Word], float]:
    from faster_whisper import WhisperModel

    if compute_type is None:
        compute_type = "int8" if device == "cpu" else "default"
    whisper = WhisperModel(model, device=device, compute_type=compute_type)
    segments, info = whisper.transcribe(str(audio), word_timestamps=True)
    words: list[Word] = []
    for segment in segments:
        for word in segment.words or []:
            words.append(Word(start=word.start, end=word.end, text=word.word))
    return words, float(info.duration)


def apply_offset(lines: list[LyricLine], offset: float) -> None:
    if not offset:
        return
    for line in lines:
        if line.start is not None:
            line.start = max(line.start + offset, 0.0)
        if line.end is not None:
            line.end = max(line.end + offset, 0.0)


def _add_translation(lines: list[LyricLine], args) -> None:
    texts = [line.text for line in lines]
    try:
        translations = translate_lines(texts, target=args.lang, source=args.source, engine=args.engine)
    except TranslationError as exc:
        print(f"Warnung: Übersetzung fehlgeschlagen ({exc})", file=sys.stderr)
        if args.engine in ("api", "deepl", "mistral", "openai"):
            raise
        return
    for line, translation in zip(lines, translations):
        line.translation = translation


def _write_translation_file(path: Path, lines: list[LyricLine]) -> bool:
    texts = [line.translation for line in lines if line.translation]
    if not texts:
        return False
    path.write_text("\n".join(texts) + "\n", encoding="utf-8")
    return True


def _translation_path(output: Path, lang: str, custom: str | None) -> Path:
    if custom:
        return Path(custom)
    stem = output.stem
    suffix = f".{lang}"
    if stem.endswith(suffix):
        stem = stem[: -len(suffix)]
    return output.with_name(f"{stem}.{lang}.txt")


def cmd_sync(args) -> int:
    audio = Path(args.audio)
    if not audio.exists():
        print(f"Fehler: Audiodatei nicht gefunden: {audio}", file=sys.stderr)
        return 1
    lines = parse_lyrics(args.lyrics)
    if not lines:
        print("Fehler: keine Textzeilen in der Lyrics-Datei gefunden.", file=sys.stderr)
        return 1

    print(f"Transkribiere {audio.name} (Modell: {args.model}) ...", file=sys.stderr)
    words, duration = transcribe(audio, args.model, args.device, args.compute_type)
    if not words:
        print("Warnung: keine gesprochene/gsungene Sprache erkannt, verteile Zeilen gleichmig.", file=sys.stderr)

    already_timed = all(line.start is not None for line in lines)
    if already_timed and not args.realign:
        print("Lyrics enthalten bereits Zeitstempel, berspringe Ausrichtung (--realign erzwingt neu).", file=sys.stderr)
    else:
        align_lines(lines, words, duration)

    apply_offset(lines, args.offset)
    _add_translation(lines, args)

    title = args.title or audio.stem
    output = Path(args.output) if args.output else audio.with_suffix(".lrc")
    output.write_text(render(lines, title=title, artist=args.artist), encoding="utf-8")
    translation_output = _translation_path(output, args.lang, args.translation_output)
    if _write_translation_file(translation_output, lines):
        print(f"Übersetzung gespeichert: {translation_output}", file=sys.stderr)
    print(f"Fertig: {output}", file=sys.stderr)
    return 0


def cmd_translate(args) -> int:
    lines = parse_lyrics(args.lyrics)
    if not lines:
        print("Fehler: keine Textzeilen gefunden.", file=sys.stderr)
        return 1
    if not all(line.start is not None for line in lines):
        print("Fehler: LRC-Datei enthlt Zeilen ohne Zeitstempel.", file=sys.stderr)
        return 1
    apply_offset(lines, args.offset)
    _add_translation(lines, args)
    output = Path(args.output) if args.output else Path(args.lyrics).with_name(
        Path(args.lyrics).stem + f".{args.lang}.lrc"
    )
    output.write_text(render(lines, title=args.title), encoding="utf-8")
    translation_output = _translation_path(output, args.lang, args.translation_output)
    if _write_translation_file(translation_output, lines):
        print(f"Übersetzung gespeichert: {translation_output}", file=sys.stderr)
    print(f"Fertig: {output}", file=sys.stderr)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lyricsync",
        description="Richtet Liedtexte an Audiodateien aus und ergnzt eine zeilenweise bersetzung. Ausgabe: LRC.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sync = sub.add_parser("sync", help="Audio + Lyrics -> LRC mit Zeitstempeln und bersetzung")
    sync.add_argument("audio", help="Audiodatei (mp3, wav, flac, m4a, ...)")
    sync.add_argument("lyrics", help="Textdatei mit Liedtext (.txt oder .lrc)")
    sync.add_argument("-o", "--output", help="Ausgabe-LRC (Standard: neben der Audiodatei)")
    sync.add_argument("--lang", default="de", help="Zielsprache der bersetzung (Standard: de)")
    sync.add_argument("--source", default="en", help="Quellsprache (Standard: en)")
    sync.add_argument("--engine", default="auto", choices=["auto", "api", "deepl", "offline"], help="bersetzungsmaschine (deepl bentigt DEEPL_API_KEY)")
    sync.add_argument("--model", default="small", help="Whisper-Modell (tiny, base, small, medium, large-v3)")
    sync.add_argument("--device", default="auto", help="Gerät: cpu oder cuda")
    sync.add_argument("--compute-type", default=None, help="z. B. int8, float16")
    sync.add_argument("--offset", type=float, default=0.0, help="Verschiebung aller Zeitstempel in Sekunden")
    sync.add_argument("--realign", action="store_true", help="Ausrichtung erzwingen, auch wenn Lyrics schon Zeitstempel haben")
    sync.add_argument("--title", default=None, help="Titel-Metadatum [ti:]")
    sync.add_argument("--artist", default=None, help="Knstler-Metadatum [ar:]")
    sync.add_argument("--translation-output", default=None, help="Pfad der bersetzungs-Datei (Standard: song.de.txt neben der LRC)")
    sync.set_defaults(func=cmd_sync)

    translate = sub.add_parser("translate", help="bereits getimtes LRC um bersetzung ergnzen")
    translate.add_argument("lyrics", help="LRC-Datei mit Zeitstempeln")
    translate.add_argument("-o", "--output", help="Ausgabe-LRC")
    translate.add_argument("--lang", default="de", help="Zielsprache der bersetzung (Standard: de)")
    translate.add_argument("--source", default="en", help="Quellsprache (Standard: en)")
    translate.add_argument("--engine", default="auto", choices=["auto", "api", "deepl", "offline"], help="bersetzungsmaschine (deepl bentigt DEEPL_API_KEY)")
    translate.add_argument("--offset", type=float, default=0.0, help="Verschiebung aller Zeitstempel in Sekunden")
    translate.add_argument("--title", default=None, help="Titel-Metadatum [ti:]")
    translate.add_argument("--translation-output", default=None, help="Pfad der bersetzungs-Datei (Standard: song.de.txt neben der LRC)")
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
