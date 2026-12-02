"""Hilfsfunktionen für DAW-taugliche MIDI-Dateien."""
from __future__ import annotations

from pathlib import Path

import pretty_midi

# General-MIDI-Programme (0-basiert) je Stem, damit DAWs sofort passende Klänge laden.
STEM_PROGRAMS = {"piano": 0, "guitar": 25, "bass": 33, "vocals": 54, "other": 48}


def program_for_stem(stem_name: str) -> int:
    return STEM_PROGRAMS.get(str(stem_name).lower(), 0)


def retempo_midi(source: str | Path, destination: str | Path, bpm: float,
                 meter: str = "4/4") -> Path:
    """Schreibe dieselben Noten mit dem erkannten Tempo/Taktart als Tempo-Map.

    Basic Pitch liefert Noten in Sekunden; pretty_midi schreibt sie mit 120 BPM.
    Die Zeitpunkte bleiben identisch, aber das Raster der DAW (Takte/Beats)
    passt danach zum Song, sodass sich Noten leicht quantisieren lassen.
    """
    bpm = float(bpm)
    if not 30.0 <= bpm <= 300.0:
        raise ValueError(f"Unplausibles Tempo: {bpm}")
    original = pretty_midi.PrettyMIDI(str(source))
    result = pretty_midi.PrettyMIDI(initial_tempo=bpm)
    try:
        numerator, denominator = (int(x) for x in str(meter).split("/", 1))
        if numerator > 0 and denominator in (1, 2, 4, 8, 16, 32):
            result.time_signature_changes.append(pretty_midi.TimeSignature(numerator, denominator, 0.0))
    except (ValueError, TypeError):
        pass
    for instrument in original.instruments:
        result.instruments.append(instrument)
    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    result.write(str(target))
    return target
