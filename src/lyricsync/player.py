# LyricSync – Copyright © by eMBeOeL 2026 – unterstützt von Vibe. Alle Rechte vorbehalten.
from __future__ import annotations

from pathlib import Path

from .audio import AudioError, load_mono


class PlaybackError(RuntimeError):
    pass


class AudioPlayer:
    def __init__(self) -> None:
        self._data = None
        self._rate = 0
        self._stream = None
        self._frame = 0
        self._playing = False
        self._speed = 1.0

    def set_speed(self, speed: float) -> None:
        self._speed = max(0.05, min(float(speed), 4.0))
        if self._playing:
            position = self.position()
            self.pause()
            self.play(position)

    def load(self, path: str | Path) -> None:
        self.stop()
        data, rate = load_mono(path)
        self._data = data
        self._rate = rate
        self._frame = 0

    @property
    def duration(self) -> float:
        if self._data is None:
            return 0.0
        return len(self._data) / self._rate

    @property
    def loaded(self) -> bool:
        return self._data is not None

    @property
    def playing(self) -> bool:
        return self._playing

    def position(self) -> float:
        if self._data is None or self._rate == 0:
            return 0.0
        return min(self._frame / self._rate, self.duration)

    def play(self, start: float | None = None) -> None:
        if self._data is None:
            raise PlaybackError("Keine Audiodatei geladen")
        self.pause()
        if start is not None:
            self._frame = int(max(start, 0.0) * self._rate)
        if self._frame >= len(self._data):
            self._frame = 0
        try:
            import sounddevice as sd
        except Exception as exc:
            raise PlaybackError(
                f"Audioausgabe nicht verfügbar ({exc}). "
                "Prüfe die Lautsprecherinstallation oder 'pip install sounddevice'."
            ) from exc

        data = self._data
        rate = self._rate

        def callback(outdata, frames, time_info, status):
            remaining = len(data) - self._frame
            take = min(frames, remaining)
            if take <= 0:
                outdata[:] = 0.0
                raise sd.CallbackStop
            chunk = data[self._frame:self._frame + take]
            outdata[:take, 0] = chunk
            if take < frames:
                outdata[take:, 0] = 0.0
            self._frame += take

        def on_finished():
            self._playing = False

        try:
            self._stream = sd.OutputStream(
                samplerate=int(rate * self._speed),
                channels=1,
                dtype="float32",
                callback=callback,
                finished_callback=on_finished,
            )
            self._stream.start()
        except Exception as exc:
            self._stream = None
            raise PlaybackError(f"Audioausgabe konnte nicht gestartet werden: {exc}") from exc
        self._playing = True

    def pause(self) -> None:
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
        self._stream = None
        self._playing = False

    def stop(self) -> None:
        self.pause()
        self._frame = 0

    def seek(self, seconds: float) -> None:
        if self._data is None or self._rate == 0:
            return
        self._frame = int(max(seconds, 0.0) * self._rate)
        if self._playing:
            start = self._frame / self._rate
            self.pause()
            self.play(start)

    def toggle(self) -> None:
        if self._playing:
            self.pause()
        else:
            self.play()
