"""Beat-genaue Taktaufteilung der Akkorderkennung (reine NumPy-Logik, ohne librosa-Aufrufe)."""
import sys
import types

import numpy as np

try:  # librosa wird nur importiert, nicht verwendet; in minimalen Umgebungen ersetzen
    import librosa  # noqa: F401
except Exception:  # pragma: no cover
    sys.modules.setdefault("librosa", types.ModuleType("librosa"))

from core import analysis

FPS = analysis.SAMPLE_RATE / analysis.HOP_LENGTH


def _chroma_for(chords, frames_per_chord):
    """Chroma-Matrix, in der jeder Abschnitt exakt ein Dur-/Moll-Dreiklang ist."""
    templates = dict(analysis.CHORD_TEMPLATES)
    columns = []
    for name in chords:
        vec = np.asarray(templates[name], dtype=float)
        columns.extend([vec] * frames_per_chord)
    return np.stack(columns, axis=1)


def test_downbeat_is_chosen_where_onsets_are_strongest():
    beats = np.arange(10, 10 + 16 * 40, 40)             # 16 Beats, Abstand 40 Frames
    onset = np.zeros(1000)
    onset[beats[2::4]] = 5.0                             # Downbeats = Beat 2, 6, 10 ...
    bounds = analysis._bar_boundaries(beats, onset, 4, 800)
    assert bounds[0] == 0 and bounds[-1] == 800
    assert beats[2] in bounds and beats[6] in bounds and beats[1] not in bounds


def test_chords_follow_beat_aligned_bars_even_with_an_intro_offset():
    bar_frames = 160
    intro = 80                                            # halber Takt Vorlauf
    chroma = np.concatenate([np.zeros((12, intro)),
                             _chroma_for(["C", "G", "Am", "F"], bar_frames)], axis=1)
    beats = np.arange(intro, chroma.shape[1], bar_frames // 4)
    onset = np.zeros(chroma.shape[1])
    onset[beats[::4]] = 3.0
    bpm = int(round(60.0 / (bar_frames / 4 / FPS)))
    duration = chroma.shape[1] / FPS
    progression, segments = analysis._estimate_chords(chroma, bpm, duration, "4/4",
                                                      beat_frames=beats, onset=onset)
    names = [s.chord for s in segments]
    assert names[0] == "N.C."                              # stiller Vorlauf
    assert names[1:5] == ["C", "G", "Am", "F"]
    assert progression[1:5] == ("C", "G", "Am", "F")
    assert abs(segments[1].start_seconds - intro / FPS) < 0.05


def test_fixed_grid_fallback_without_beats():
    chroma = _chroma_for(["C", "G"], 200)
    progression, segments = analysis._estimate_chords(chroma, 120, chroma.shape[1] / FPS, "4/4")
    assert segments and segments[0].bar == 1


def test_beats_are_aligned_to_normalized_tempo():
    beats = np.arange(0, 4000, 80)                         # Abstand 80 Frames
    spb = 80 / FPS
    doubled = analysis._align_beats_to_bpm(beats, 60.0 / (spb / 2), FPS)   # BPM wurde verdoppelt
    assert len(doubled) > len(beats) * 1.9
    halved = analysis._align_beats_to_bpm(beats, 60.0 / (spb * 2), FPS)    # BPM wurde halbiert
    assert len(halved) == len(beats) // 2
    same = analysis._align_beats_to_bpm(beats, 60.0 / spb, FPS)
    assert len(same) == len(beats)
