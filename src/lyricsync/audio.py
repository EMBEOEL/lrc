from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

TARGET_RATE = 22050
FRAME_SIZE = 1024
HOP_SIZE = 512
MIN_VOICE_SECONDS = 0.30
MERGE_GAP_SECONDS = 0.40
SILENCE_DB = -60.0


class AudioError(RuntimeError):
    pass


def load_mono(path: str | Path, rate: int = TARGET_RATE) -> tuple[np.ndarray, int]:
    try:
        import av
    except ImportError as exc:
        raise AudioError("PyAV nicht installiert: pip install av") from exc
    try:
        container = av.open(str(path))
    except Exception as exc:
        raise AudioError(f"Audiodatei konnte nicht geöffnet werden: {path}") from exc
    stream = container.streams.audio
    if not stream:
        container.close()
        raise AudioError("Keine Audiospur gefunden")
    resampler = av.AudioResampler(format="s16", layout="mono", rate=rate)
    chunks: list[np.ndarray] = []
    try:
        for frame in container.decode(stream[0]):
            for resampled in resampler.resample(frame):
                data = resampled.to_ndarray().reshape(-1)
                if data.size:
                    chunks.append(data)
    except Exception as exc:
        container.close()
        raise AudioError(f"Audiodatei konnte nicht dekodiert werden: {exc}") from exc
    container.close()
    if not chunks:
        raise AudioError("Audiodatei enthält keine Audiodaten")
    pcm = np.concatenate(chunks)
    return pcm.astype(np.float32) / 32768.0, rate


@dataclass
class VoiceAnalysis:
    duration: float
    envelope: np.ndarray
    envelope_times: np.ndarray
    voice_segments: list[tuple[float, float]]


def to_db(rms: np.ndarray) -> np.ndarray:
    db = 20.0 * np.log10(np.maximum(rms, 1e-8))
    return np.maximum(db, SILENCE_DB)


def analyze_voice(path: str | Path, rate: int = TARGET_RATE) -> VoiceAnalysis:
    audio, sr = load_mono(path, rate)
    duration = len(audio) / sr
    if len(audio) < FRAME_SIZE:
        envelope = np.array([np.sqrt(np.mean(audio ** 2)) if audio.size else 0.0])
    else:
        frames = 1 + max((len(audio) - FRAME_SIZE) // HOP_SIZE, 0)
        windows = np.lib.stride_tricks.as_strided(
            audio,
            shape=(frames, FRAME_SIZE),
            strides=(audio.strides[0] * HOP_SIZE, audio.strides[0]),
        )
        envelope = np.sqrt(np.mean(windows ** 2, axis=1))
    envelope_times = (np.arange(len(envelope)) * HOP_SIZE + FRAME_SIZE / 2) / sr
    segments = detect_voice_segments(to_db(envelope), envelope_times)
    return VoiceAnalysis(
        duration=duration,
        envelope=envelope,
        envelope_times=envelope_times,
        voice_segments=segments,
    )


def detect_voice_segments(db: np.ndarray, times: np.ndarray) -> list[tuple[float, float]]:
    if db.size == 0:
        return []
    low = float(np.percentile(db, 25))
    high = float(np.percentile(db, 95))
    threshold = low + 0.30 * (high - low)
    active = db > threshold
    segments: list[tuple[float, float]] = []
    start_index: int | None = None
    for index, flag in enumerate(active):
        if flag and start_index is None:
            start_index = index
        elif not flag and start_index is not None:
            segments.append((times[start_index], times[index]))
            start_index = None
    if start_index is not None:
        segments.append((times[start_index], float(times[-1])))

    merged: list[list[float]] = []
    for start, end in segments:
        if merged and start - merged[-1][1] <= MERGE_GAP_SECONDS:
            merged[-1][1] = end
        else:
            merged.append([start, end])
    return [
        (start, end)
        for start, end in merged
        if end - start >= MIN_VOICE_SECONDS
    ]


def distribute_lines_over_segments(
    count: int, segments: list[tuple[float, float]], duration: float
) -> list[tuple[float, float]]:
    if count <= 0:
        return []
    if not segments:
        slot = duration / count if duration > 0 else 1.0
        return [(i * slot, (i + 1) * slot) for i in range(count)]

    spans = [end - start for start, end in segments]
    total = sum(spans) or 1.0
    per_segment = [max(1, round(count * span / total)) for span in spans]
    while sum(per_segment) > count:
        per_segment[per_segment.index(max(per_segment))] -= 1
    while sum(per_segment) < count:
        per_segment[per_segment.index(min(per_segment))] += 1

    result: list[tuple[float, float]] = []
    for (start, end), slots in zip(segments, per_segment):
        slot = (end - start) / slots
        for i in range(slots):
            result.append((start + i * slot, start + (i + 1) * slot))
    return result[:count]
