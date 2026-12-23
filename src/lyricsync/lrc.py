# LyricSync – Copyright © by eMBeOeL 2026 – unterstützt von Vibe. Alle Rechte vorbehalten.
from __future__ import annotations

from .model import TRANSLATION_INDEX_TAG, LyricLine


def format_timestamp(seconds: float) -> str:
    total = max(int(round(round(seconds, 2) * 100)), 0)
    minutes = total // 6000
    secs = (total // 100) % 60
    hundredths = total % 100
    return f"[{minutes:02d}:{secs:02d}.{hundredths:02d}]"


def format_time_string(seconds: float) -> str:
    stamp = format_timestamp(seconds)
    return stamp[1:-1]


def _translation_indexes(lines: list[LyricLine]) -> list[int]:
    indexes: list[int] = []
    position = 0
    for line in lines:
        position += 1
        if line.translation:
            indexes.append(position)
            position += 1
    return indexes


def render(
    lines: list[LyricLine],
    title: str | None = None,
    artist: str | None = None,
) -> str:
    out: list[str] = []
    if title:
        out.append(f"[ti:{title}]")
    if artist:
        out.append(f"[ar:{artist}]")
    out.append("[re:lyricsync]")
    translation_indexes = _translation_indexes(lines)
    if translation_indexes:
        indexes = ",".join(str(index) for index in translation_indexes)
        out.append(f"[{TRANSLATION_INDEX_TAG}:{indexes}]")
    if lines:
        out.append("[offset:0]")
    out.append("")
    for line in lines:
        stamp = format_timestamp(line.start if line.start is not None else 0.0)
        out.append(f"{stamp} {line.text}")
        if line.translation:
            out.append(f"{stamp} {line.translation}")
    return "\n".join(out) + "\n"
