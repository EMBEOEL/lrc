from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .align import align_lines
from .lrc import render
from .lyrics import parse_lyrics
from .model import LyricLine, Word
from .translate import TranslationError, translate_lines

AUDIO_EXTENSIONS = {
    ".mp3", ".wav", ".flac", ".m4a", ".ogg", ".opus", ".wma", ".aac", ".aiff", ".aif",
}
LYRICS_SUFFIXES = (".lrc", ".txt")

API_ENGINES = ("api", "mistral", "openai")


@dataclass
class SyncOptions:
    lang: str = "de"
    source: str = "en"
    engine: str = "auto"
    model: str = "small"
    device: str = "auto"
    compute_type: str | None = None
    offset: float = 0.0
    realign: bool = False
    overwrite: bool = True
    output_dir: Path | None = None


@dataclass
class SyncResult:
    audio: Path
    lyrics: Path
    output: Path | None
    status: str
    message: str = ""


def resolve_device(device: str) -> str:
    if device != "auto":
        return device
    try:
        import ctranslate2

        return "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
    except Exception:
        return "cpu"


def find_lyrics(audio: Path) -> Path | None:
    for suffix in LYRICS_SUFFIXES:
        candidate = audio.with_suffix(suffix)
        if candidate.exists():
            return candidate
    return None


def find_pairs(folder: str | Path, recursive: bool = False) -> list[tuple[Path, Path]]:
    folder = Path(folder)
    pattern = "**/*" if recursive else "*"
    pairs: list[tuple[Path, Path]] = []
    for path in sorted(folder.glob(pattern)):
        if not path.is_file() or path.suffix.lower() not in AUDIO_EXTENSIONS:
            continue
        lyrics = find_lyrics(path)
        if lyrics is not None:
            pairs.append((path, lyrics))
    return pairs


def apply_offset(lines: list[LyricLine], offset: float) -> None:
    if not offset:
        return
    for line in lines:
        if line.start is not None:
            line.start = max(line.start + offset, 0.0)
        if line.end is not None:
            line.end = max(line.end + offset, 0.0)


class SyncRunner:
    def __init__(self, options: SyncOptions, on_event=None):
        self.options = options
        self.on_event = on_event or (lambda event: None)
        self._model = None
        self.cancelled = False

    def emit(self, event_type: str, **data) -> None:
        self.on_event({"type": event_type, **data})

    def load_model(self):
        if self._model is not None:
            return self._model
        from faster_whisper import WhisperModel

        device = resolve_device(self.options.device)
        compute_type = self.options.compute_type or ("int8" if device == "cpu" else "default")
        self.emit(
            "log",
            message=f"Lade Whisper-Modell '{self.options.model}' ({device}, {compute_type}) ...",
        )
        self._model = WhisperModel(self.options.model, device=device, compute_type=compute_type)
        return self._model

    def transcribe(self, audio: Path) -> tuple[list[Word], float]:
        model = self.load_model()
        segments, info = model.transcribe(str(audio), word_timestamps=True)
        words = [
            Word(start=word.start, end=word.end, text=word.word)
            for segment in segments
            for word in segment.words or []
        ]
        return words, float(info.duration)

    def sync_file(self, audio: Path, lyrics_path: Path) -> SyncResult:
        try:
            return self._sync_file(audio, lyrics_path)
        except TranslationError as exc:
            return SyncResult(audio, lyrics_path, None, "error", f"Übersetzung: {exc}")
        except Exception as exc:
            return SyncResult(audio, lyrics_path, None, "error", f"{type(exc).__name__}: {exc}")

    def _sync_file(self, audio: Path, lyrics_path: Path) -> SyncResult:
        options = self.options
        lines = parse_lyrics(lyrics_path)
        if not lines:
            return SyncResult(audio, lyrics_path, None, "error", "keine Textzeilen gefunden")
        output = self._output_path(audio)
        if output.exists() and not options.overwrite:
            return SyncResult(audio, lyrics_path, output, "skipped", "Ausgabedatei existiert bereits")

        self.emit("log", message=f"Transkribiere {audio.name} ...")
        words, duration = self.transcribe(audio)
        if not words:
            self.emit("log", message=f"Warnung: keine Sprache in {audio.name} erkannt, verteile Zeilen gleichmäßig.")

        already_timed = all(line.start is not None for line in lines)
        if already_timed and not options.realign:
            self.emit("log", message=f"{lyrics_path.name} enthält Zeitstempel, überspringe Ausrichtung.")
        else:
            align_lines(lines, words, duration)

        apply_offset(lines, options.offset)
        self._add_translation(lines)

        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(render(lines, title=audio.stem), encoding="utf-8")
        return SyncResult(audio, lyrics_path, output, "ok", "")

    def _add_translation(self, lines: list[LyricLine]) -> None:
        options = self.options
        try:
            translations = translate_lines(
                [line.text for line in lines],
                target=options.lang,
                source=options.source,
                engine=options.engine,
            )
        except TranslationError as exc:
            if options.engine in API_ENGINES:
                raise
            self.emit("log", message=f"Übersetzung fehlgeschlagen ({exc}), fahre ohne Übersetzung fort.")
            return
        for line, translation in zip(lines, translations):
            line.translation = translation

    def _output_path(self, audio: Path) -> Path:
        if self.options.output_dir is not None:
            return Path(self.options.output_dir) / f"{audio.stem}.lrc"
        return audio.with_suffix(".lrc")

    def process(self, pairs: list[tuple[Path, Path]]) -> list[SyncResult]:
        results: list[SyncResult] = []
        self.emit("start", total=len(pairs))
        for index, (audio, lyrics_path) in enumerate(pairs):
            if self.cancelled:
                self.emit("log", message="Abgebrochen.")
                break
            self.emit("file_start", index=index, audio=str(audio))
            result = self.sync_file(audio, lyrics_path)
            results.append(result)
            self.emit("file_done", index=index, result=result)
        self.emit("done", results=results)
        return results
