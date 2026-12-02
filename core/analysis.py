
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from pathlib import Path

import librosa
import numpy as np


SAMPLE_RATE = 22050
HOP_LENGTH = 512

PITCH_NAMES = [
    "C", "C#", "D", "D#", "E", "F",
    "F#", "G", "G#", "A", "A#", "B",
]

# Krumhansl-Schmuckler key profiles, C-based.
MAJOR_PROFILE = np.array([
    6.35, 2.23, 3.48, 2.33, 4.38, 4.09,
    2.52, 5.19, 2.39, 3.66, 2.29, 2.88,
], dtype=np.float64)

MINOR_PROFILE = np.array([
    6.33, 2.68, 3.52, 5.38, 2.60, 3.53,
    2.54, 4.75, 3.98, 2.69, 3.34, 3.17,
], dtype=np.float64)


@dataclass(frozen=True)
class ChordEstimate:
    bar: int
    start_seconds: float
    end_seconds: float
    chord: str
    confidence: float


@dataclass(frozen=True)
class MusicAnalysis:
    file_path: str
    duration_seconds: float
    bpm: int
    raw_bpm: float
    meter: str
    meter_confidence: float
    key: str
    key_confidence: float
    chord_progression: tuple[str, ...]
    chord_segments: tuple[ChordEstimate, ...]
    analysis_notes: tuple[str, ...]

    def to_dict(self) -> dict:
        return asdict(self)


def _normalize_bpm(value: float) -> int:
    """Correct likely half/double tempo estimates conservatively."""
    if not math.isfinite(value) or value <= 0:
        return 120

    bpm = float(value)

    while bpm < 70:
        bpm *= 2

    while bpm > 180:
        bpm /= 2

    return int(round(bpm))


def _estimate_tempo(
    audio: np.ndarray,
    sr: int,
) -> tuple[int, float, np.ndarray]:
    """Estimate beats and correct common octave errors."""

    onset = librosa.onset.onset_strength(
        y=audio,
        sr=sr,
        hop_length=HOP_LENGTH,
    )

    tempo, beat_frames = librosa.beat.beat_track(
        onset_envelope=onset,
        sr=sr,
        hop_length=HOP_LENGTH,
        trim=False,
    )

    values = np.asarray(tempo).reshape(-1)
    raw_bpm = float(values[0]) if len(values) else 0.0

    bpm = _normalize_bpm(raw_bpm)

    return bpm, raw_bpm, np.asarray(beat_frames, dtype=int)


def _estimate_key(chroma: np.ndarray) -> tuple[str, float]:
    """Estimate key using Krumhansl-Schmuckler correlation."""

    profile = np.mean(chroma, axis=1).astype(np.float64)

    if not np.isfinite(profile).all() or np.max(profile) <= 1e-12:
        return "Unbekannt", 0.0

    profile = profile / (np.linalg.norm(profile) + 1e-12)

    candidates = []

    for root in range(12):
        for mode, reference in (
            ("major", MAJOR_PROFILE),
            ("minor", MINOR_PROFILE),
        ):
            rotated = np.roll(reference, root)
            rotated = rotated / (
                np.linalg.norm(rotated) + 1e-12
            )

            score = float(np.dot(profile, rotated))
            candidates.append((
                score,
                root,
                mode,
            ))

    candidates.sort(reverse=True)

    best = candidates[0]
    second = candidates[1]

    confidence = max(
        0.0,
        min(1.0, (best[0] - second[0]) * 5.0),
    )

    return (
        f"{PITCH_NAMES[best[1]]} {best[2]}",
        confidence,
    )


def _autocorrelation(
    signal: np.ndarray,
    lag: int,
) -> float:
    if lag < 1 or len(signal) <= lag:
        return 0.0

    a = signal[:-lag]
    b = signal[lag:]

    if np.std(a) < 1e-10 or np.std(b) < 1e-10:
        return 0.0

    value = np.corrcoef(a, b)[0, 1]

    return float(value) if np.isfinite(value) else 0.0


def _estimate_meter(
    onset: np.ndarray,
    beat_frames: np.ndarray,
    sr: int,
    bpm: int,
) -> tuple[str, float]:
    """
    Conservative meter estimation.

    6/8 is only returned when a duple compound-beat pattern
    and triple subdivision receive sufficient support.
    Otherwise 4/4 is reported as the standard assumption.
    """

    if len(beat_frames) < 12:
        return "4/4", 0.25

    beat_values = onset[
        np.clip(beat_frames, 0, len(onset) - 1)
    ]

    if len(beat_values) < 12:
        return "4/4", 0.25

    def periodic_score(period: int) -> float:
        pattern = np.array([
            np.mean(beat_values[i::period])
            for i in range(period)
        ])

        mean = float(np.mean(pattern))

        if mean < 1e-9:
            return 0.0

        return float(np.std(pattern) / mean)

    score_2 = periodic_score(2)
    score_4 = periodic_score(4)

    beat_lag = int(np.median(np.diff(beat_frames)))

    # Compare triple and duple subdivisions of the beat.
    lag_3 = max(1, round(beat_lag / 3))
    lag_2 = max(1, round(beat_lag / 2))

    triple = _autocorrelation(onset, lag_3)
    duple = _autocorrelation(onset, lag_2)

    compound_support = max(0.0, triple - duple)

    if (
        score_2 > score_4 * 1.15
        and compound_support > 0.08
    ):
        confidence = min(
            0.85,
            0.35 + compound_support + (score_2 - score_4),
        )
        return "6/8", confidence

    confidence = min(0.75, 0.25 + max(0, score_4 - score_2))

    return "4/4", confidence


def _chord_templates() -> list[tuple[str, np.ndarray]]:
    templates = []

    chord_types = {
        "": (0, 4, 7),
        "m": (0, 3, 7),
        "dim": (0, 3, 6),
        "sus2": (0, 2, 7),
        "sus4": (0, 5, 7),
    }

    for root, name in enumerate(PITCH_NAMES):
        for suffix, intervals in chord_types.items():
            template = np.zeros(12, dtype=np.float64)

            for interval in intervals:
                template[(root + interval) % 12] = 1.0

            template /= np.linalg.norm(template)

            templates.append((
                name + suffix,
                template,
            ))

    return templates


CHORD_TEMPLATES = _chord_templates()


def _classify_section(section: np.ndarray) -> tuple[str, float]:
    """Akkord (Triaden-Templates) und Konfidenz für einen Chroma-Abschnitt."""
    if section.shape[1] == 0:
        return "N.C.", 0.0
    profile = np.mean(section, axis=1)
    if float(np.sum(profile)) <= 1e-10:
        return "N.C.", 0.0
    normalized = profile / (np.linalg.norm(profile) + 1e-12)
    active = np.count_nonzero(profile > np.max(profile) * 0.28)
    if active < 2:
        return "N.C.", 0.0
    scores = sorted(((float(np.dot(normalized, template)), name)
                     for name, template in CHORD_TEMPLATES), reverse=True)
    best_score, best_name = scores[0]
    margin = best_score - scores[1][0]
    confidence = max(0.0, min(1.0, margin * 5.0))
    if best_score < 0.42 or margin < 0.008:
        return "N.C.", confidence
    return best_name, confidence


def _align_beats_to_bpm(beat_frames: np.ndarray | None, bpm: float, frames_per_second: float):
    """Bringe Beat-Abstände auf das (ggf. halbierte/verdoppelte) normalisierte Tempo."""
    if beat_frames is None or len(beat_frames) < 3 or bpm <= 0:
        return beat_frames
    beats = np.asarray(beat_frames, dtype=float)
    ratio = float(np.median(np.diff(beats))) / frames_per_second / (60.0 / bpm)
    if 1.7 <= ratio <= 2.3:          # Beats liegen doppelt so weit auseinander -> Mittelpunkte ergänzen
        mids = (beats[:-1] + beats[1:]) / 2.0
        return np.sort(np.concatenate([beats, mids])).round().astype(int)
    if 0.43 <= ratio <= 0.58:        # Beats liegen halb so weit auseinander -> jeden zweiten nehmen
        return beats[::2].astype(int)
    return np.asarray(beat_frames, dtype=int)


def _bar_boundaries(
    beat_frames: np.ndarray | None,
    onset: np.ndarray | None,
    beats_per_bar: int,
    n_frames: int,
) -> list[int]:
    """Taktgrenzen (Frames) aus erkannten Beats.

    Der Taktanfang (Downbeat) wird als jener Beat-Versatz gewählt, an dem die
    Onset-Stärke im Mittel am größten ist. Ohne verwertbare Beats: leere Liste
    (Aufrufer fällt auf ein festes Raster ab).
    """
    if beat_frames is None or onset is None or beats_per_bar < 1:
        return []
    beats = np.asarray(beat_frames, dtype=int)
    beats = beats[(beats >= 0) & (beats < n_frames)]
    if len(beats) < beats_per_bar * 2:
        return []
    best_offset, best_strength = 0, -1.0
    for offset in range(beats_per_bar):
        picks = beats[offset::beats_per_bar]
        picks = picks[picks < len(onset)]
        if len(picks) == 0:
            continue
        strength = float(np.mean(onset[picks]))
        if strength > best_strength:
            best_offset, best_strength = offset, strength
    boundaries = [int(x) for x in beats[best_offset::beats_per_bar]]
    typical = int(np.median(np.diff(boundaries))) if len(boundaries) > 1 else 0
    if boundaries and typical > 0 and boundaries[0] > typical * 0.2:
        boundaries.insert(0, 0)          # Auftakt/Intro als eigener Abschnitt
    elif boundaries:
        boundaries[0] = 0
    boundaries.append(int(n_frames))
    return sorted(set(boundaries))


def _estimate_chords(
    chroma: np.ndarray,
    bpm: int,
    duration: float,
    meter: str,
    beat_frames: np.ndarray | None = None,
    onset: np.ndarray | None = None,
) -> tuple[tuple[str, ...], tuple[ChordEstimate, ...]]:
    """Schätze einen Akkord pro Takt aus gemitteltem Chroma.

    Mit ``beat_frames``/``onset`` werden die Takte an den erkannten Beats
    ausgerichtet (Downbeat-Schätzung); sonst gilt ein festes, bei 0 s beginnendes
    Raster – das verschiebt Akkordwechsel, wenn der Song nicht exakt bei Takt 1 beginnt.
    """
    beats_per_bar = 2 if meter == "6/8" else 4
    bar_duration = beats_per_bar * 60.0 / bpm
    if bar_duration <= 0:
        return (), ()

    frames_per_second = SAMPLE_RATE / HOP_LENGTH
    n_frames = chroma.shape[1]
    beat_frames = _align_beats_to_bpm(beat_frames, bpm, frames_per_second)
    boundaries = _bar_boundaries(beat_frames, onset, beats_per_bar, n_frames)
    if not boundaries:
        bar_count = int(math.ceil(duration / bar_duration))
        boundaries = [min(n_frames, int(i * bar_duration * frames_per_second))
                      for i in range(bar_count)] + [n_frames]

    segments: list[ChordEstimate] = []
    progression: list[str] = []
    for index in range(len(boundaries) - 1):
        start_frame, end_frame = boundaries[index], boundaries[index + 1]
        chord, confidence = _classify_section(chroma[:, start_frame:end_frame])
        if end_frame <= start_frame:
            continue
        segments.append(ChordEstimate(
            bar=len(segments) + 1,
            start_seconds=round(start_frame / frames_per_second, 2),
            end_seconds=round(min(duration, end_frame / frames_per_second), 2),
            chord=chord,
            confidence=round(confidence, 3),
        ))
        if not progression or progression[-1] != chord:
            progression.append(chord)
    return tuple(progression), tuple(segments)


def analyze_audio(
    input_path: str | Path,
) -> MusicAnalysis:
    """Run local tempo, meter, key and chord analysis."""

    source = Path(input_path).expanduser().resolve()

    if not source.is_file():
        raise FileNotFoundError(source)

    if source.suffix.lower() not in {
        ".wav", ".flac", ".ogg", ".mp3", ".m4a", ".aac", ".opus", ".aiff", ".aif"
    }:
        raise ValueError(
            f"Nicht unterstütztes Audioformat: {source.suffix}"
        )

    audio, sr = librosa.load(
        str(source),
        sr=SAMPLE_RATE,
        mono=True,
    )

    if audio.size == 0:
        raise ValueError("Audiodatei ist leer.")

    if not np.isfinite(audio).all():
        raise ValueError("Audiodatei enthält ungültige Werte.")

    duration = float(len(audio) / sr)

    notes = []

    if np.max(np.abs(audio)) < 1e-7:
        return MusicAnalysis(
            file_path=str(source),
            duration_seconds=duration,
            bpm=120,
            raw_bpm=0.0,
            meter="4/4",
            meter_confidence=0.0,
            key="Unbekannt",
            key_confidence=0.0,
            chord_progression=("N.C.",),
            chord_segments=(),
            analysis_notes=("Audiosignal ist nahezu stumm.",),
        )

    bpm, raw_bpm, beat_frames = _estimate_tempo(audio, sr)

    onset = librosa.onset.onset_strength(
        y=audio,
        sr=sr,
        hop_length=HOP_LENGTH,
    )

    chroma = librosa.feature.chroma_stft(
        y=audio,
        sr=sr,
        n_fft=4096,
        hop_length=HOP_LENGTH,
    )

    key, key_confidence = _estimate_key(chroma)

    meter, meter_confidence = _estimate_meter(
        onset,
        beat_frames,
        sr,
        bpm,
    )

    if meter == "4/4" and meter_confidence <= 0.35:
        notes.append(
            "4/4 ist eine Standardannahme; die Taktart ist unsicher."
        )

    if key_confidence < 0.10:
        notes.append(
            "Die Tonart ist nur schwach ausgeprägt."
        )

    progression, segments = _estimate_chords(
        chroma,
        bpm,
        duration,
        meter,
        beat_frames=beat_frames,
        onset=onset,
    )

    if not progression or all(c == "N.C." for c in progression):
        notes.append(
            "Keine verlässliche Akkordfolge erkannt."
        )

    return MusicAnalysis(
        file_path=str(source),
        duration_seconds=round(duration, 3),
        bpm=bpm,
        raw_bpm=round(raw_bpm, 2),
        meter=meter,
        meter_confidence=round(meter_confidence, 3),
        key=key,
        key_confidence=round(key_confidence, 3),
        chord_progression=progression,
        chord_segments=segments,
        analysis_notes=tuple(notes),
    )
