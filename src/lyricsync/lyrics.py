# LyricSync – Copyright © by eMBeOeL 2026 – unterstützt von Vibe. Alle Rechte vorbehalten.
from __future__ import annotations

import re
from pathlib import Path

from .model import TRANSLATION_INDEX_TAG, LyricLine

LRC_TIMESTAMP = re.compile(r"\[(\d+):(\d+(?:[.:]\d+)?)\]")
TRANSLATION_INDEXES = re.compile(rf"^\[{TRANSLATION_INDEX_TAG}:([0-9,]+)\]$")
SECTION_MARKER = re.compile(r"^[\[\(](?![0-9]+:)[^\]\)]*[\]\)]$")
TIMESTAMP_ONLY = re.compile(r"^\[[0-9]+:[0-9]+(?:[.:][0-9]+)?\]$")


def parse_timestamp(value: str) -> float:
    if "." in value or ":" in value:
        if ":" in value:
            seconds, frac = value.replace(":", ".", 1).split(".", 1)
        else:
            seconds, frac = value.split(".", 1)
        return int(seconds) + float("0." + frac)
    return float(value)


def _strip_timestamps(text: str) -> tuple[str, list[float]]:
    stamps = [parse_timestamp(m.group(2)) for m in LRC_TIMESTAMP.finditer(text)]
    plain = LRC_TIMESTAMP.sub("", text).strip()
    return plain, stamps


def _is_noise(text: str) -> bool:
    stripped = text.strip()
    if not stripped:
        return True
    if SECTION_MARKER.match(stripped) and not TIMESTAMP_ONLY.match(stripped):
        return True
    return False


def parse_lyrics(path: str | Path) -> list[LyricLine]:
    raw = Path(path).read_text(encoding="utf-8", errors="replace")
    return parse_lyrics_text(raw)


def _parse_translation_indexes(raw: str) -> set[int]:
    indexes: set[int] = set()
    for entry in raw.splitlines():
        match = TRANSLATION_INDEXES.fullmatch(entry.strip())
        if match:
            indexes.update(int(value) for value in match.group(1).split(",") if value)
    return indexes


def parse_lyrics_text(raw: str) -> list[LyricLine]:
    lines: list[LyricLine] = []
    translation_indexes = _parse_translation_indexes(raw)
    line_index = 0
    for entry in raw.splitlines():
        plain, stamps = _strip_timestamps(entry)
        if not plain:
            continue
        if _is_noise(plain) and not stamps:
            continue
        if stamps:
            for stamp in stamps:
                previous = lines[-1] if lines else None
                if (
                    line_index in translation_indexes
                    and previous is not None
                    and previous.translation is None
                ):
                    previous.translation = plain
                else:
                    lines.append(LyricLine(text=plain, start=stamp, end=None))
                line_index += 1
        else:
            lines.append(LyricLine(text=plain))
    return lines


def has_timestamps(lines: list[LyricLine]) -> bool:
    return all(line.start is not None for line in lines) and bool(lines)


def parse_time_string(value: str) -> float | None:
    value = value.strip().strip("[]")
    if not value:
        return None
    match = re.fullmatch(r"(\d+):([0-5]?\d)(?:[.:](\d+))?", value)
    if match is None:
        try:
            seconds = float(value)
        except ValueError:
            return None
        return max(seconds, 0.0)
    minutes = int(match.group(1))
    seconds = int(match.group(2))
    fraction = match.group(3)
    total = minutes * 60 + seconds
    if fraction:
        total += float("0." + fraction)
    return float(total)
