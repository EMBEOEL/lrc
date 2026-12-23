# LyricSync – Copyright © by eMBeOeL 2026 – unterstützt von Vibe. Alle Rechte vorbehalten.
from __future__ import annotations

from dataclasses import dataclass, field

INSTRUMENTAL_SYMBOL = "♪"
TRANSLATION_INDEX_TAG = "x-lyricsync-translations"


def is_instrumental_text(text: str) -> bool:
    return text.strip() == INSTRUMENTAL_SYMBOL


@dataclass
class Word:
    start: float
    end: float
    text: str


@dataclass
class LyricLine:
    text: str
    start: float | None = None
    end: float | None = None
    translation: str | None = field(default=None)

    @property
    def is_timed(self) -> bool:
        return self.start is not None and self.end is not None
