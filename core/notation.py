"""Reine Notationslogik (ohne pretty_midi/Audio-Abhängigkeiten, daher gut testbar).

Raster: alle Zeitwerte werden in Sechzehnteln gezählt (``16tel``). Ein Takt ist
``sixteenths_per_bar`` Sechzehntel lang (4/4 = 16, 3/4 = 12, 6/8 = 12 ...).

Die Schicht löst drei Probleme der früheren Export-Version:

* **Tonart**: Die Analyse liefert nur Kreuz-Schreibweisen ("A# major"); diese wurden
  für A#/D#/G# Dur nicht gefunden und als C-Dur exportiert. Jetzt werden
  enharmonisch einfachere Schreibweisen gewählt (Bb, Eb, Ab ...).
* **Überlappende Noten** wurden in *einer* Stimme mit backup/forward geschrieben
  (in MuseScore & Co. fehlerhaft). Jetzt gibt es bis zu vier Stimmen pro System.
* **Notenwerte**: Dauern, die sich nicht als einzelner Notenwert (ggf. punktiert)
  darstellen lassen, werden in gebundene Teilnoten zerlegt; Noten über Taktgrenzen
  ebenfalls.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Iterable, Sequence

SHARP_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
FLAT_NAMES = ("C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B")
_NAME_TO_PC = {name: i for i, name in enumerate(SHARP_NAMES)}
_NAME_TO_PC.update({name: i for i, name in enumerate(FLAT_NAMES)})
_NAME_TO_PC.update({"Cb": 11, "Fb": 4, "E#": 5, "B#": 0})

# Quintenzirkel-Position der Dur-Tonarten, Tonika-Pitchclass -> bevorzugte Schreibweise
# (Wahl mit den wenigsten Vorzeichen; Gb/F# sind gleichwertig -> F#).
_MAJOR_PREFERRED = {0: ("C", 0), 1: ("Db", -5), 2: ("D", 2), 3: ("Eb", -3), 4: ("E", 4),
                    5: ("F", -1), 6: ("F#", 6), 7: ("G", 1), 8: ("Ab", -4), 9: ("A", 3),
                    10: ("Bb", -2), 11: ("B", 5)}
_MINOR_PREFERRED = {0: ("C", -3), 1: ("C#", 4), 2: ("D", -1), 3: ("Eb", -6), 4: ("E", 1),
                    5: ("F", -4), 6: ("F#", 3), 7: ("G", -2), 8: ("G#", 5), 9: ("A", 0),
                    10: ("Bb", -5), 11: ("B", 2)}

# darstellbare Notenwerte in Sechzehnteln -> (MusicXML-Typ, Punkte, ABC-Länge)
NOTE_VALUES: dict[int, tuple[str, int]] = {
    1: ("16th", 0), 2: ("eighth", 0), 3: ("eighth", 1), 4: ("quarter", 0),
    6: ("quarter", 1), 8: ("half", 0), 12: ("half", 1), 16: ("whole", 0),
}
_ALLOWED_DESC = sorted(NOTE_VALUES, reverse=True)


@dataclass(frozen=True)
class KeyInfo:
    root: str          # bevorzugte Schreibweise, z. B. "Bb"
    mode: str          # "major" | "minor"
    fifths: int        # MusicXML <fifths>
    use_flats: bool    # Tonhöhen mit b statt # buchstabieren

    @property
    def abc(self) -> str:
        return self.root + ("m" if self.mode == "minor" else "")


def parse_key(key: str | None) -> KeyInfo:
    """Wandle "A# major", "Bb minor" oder "Unbekannt" in eine nutzbare Tonart um."""
    match = re.match(r"^\s*([A-Ga-g](?:#|b)?)\s+(major|minor|dur|moll)\s*$", key or "", re.I)
    if not match:
        return KeyInfo("C", "major", 0, False)
    raw = match.group(1)
    raw = raw[0].upper() + raw[1:]
    mode = "minor" if match.group(2).lower() in {"minor", "moll"} else "major"
    pitch_class = _NAME_TO_PC.get(raw)
    if pitch_class is None:
        return KeyInfo("C", "major", 0, False)
    table = _MINOR_PREFERRED if mode == "minor" else _MAJOR_PREFERRED
    root, fifths = table[pitch_class]
    return KeyInfo(root, mode, fifths, fifths < 0)


def spell_pitch(midi_pitch: int, use_flats: bool = False) -> tuple[str, int, int]:
    """MIDI-Tonhöhe -> (Stufe, Alteration, Oktave) nach wissenschaftlicher Notation (C4 = 60)."""
    name = (FLAT_NAMES if use_flats else SHARP_NAMES)[midi_pitch % 12]
    alter = 0 if len(name) == 1 else (1 if name[1] == "#" else -1)
    return name[0], alter, midi_pitch // 12 - 1


def abc_pitch(midi_pitch: int, use_flats: bool = False) -> str:
    step, alter, octave = spell_pitch(midi_pitch, use_flats)
    accidental = "" if alter == 0 else ("^" if alter > 0 else "_")
    letter = step if octave <= 4 else step.lower()
    if octave < 4:
        letter += "," * (4 - octave)
    elif octave > 5:
        letter += "'" * (octave - 5)
    return accidental + letter


def split_into_note_values(duration: int, maximum: int = 16) -> list[int]:
    """Zerlege eine Dauer (16tel) gierig in darstellbare Notenwerte (größte zuerst)."""
    remaining = int(duration)
    parts: list[int] = []
    while remaining > 0:
        for value in _ALLOWED_DESC:
            if value <= remaining and value <= maximum:
                parts.append(value)
                remaining -= value
                break
        else:  # pragma: no cover - 1 ist immer erlaubt
            break
    return parts


@dataclass
class NoteHead:
    pitch: int
    tie_in: bool = False
    tie_out: bool = False


@dataclass
class Event:
    """Ein Klang (Note, Akkord) oder eine Pause in *einer* Stimme eines Taktes."""
    onset: int                      # Beginn im Takt (16tel)
    duration: int                   # 16tel, immer ein darstellbarer Notenwert
    heads: list[NoteHead] = field(default_factory=list)  # leer = Pause

    @property
    def is_rest(self) -> bool:
        return not self.heads


@dataclass
class PartLayout:
    """Ergebnis: bars[bar_index][voice_index] -> Liste von Events (inkl. Pausen)."""
    bars: list[list[list[Event]]]
    sixteenths_per_bar: int
    dropped_notes: int = 0
    truncated_notes: int = 0
    note_count: int = 0

    @property
    def bar_count(self) -> int:
        return len(self.bars)


def meter_to_sixteenths(meter: str | None) -> tuple[int, int, int]:
    """"6/8" -> (6, 8, 12). Fehlerhafte Angaben ergeben 4/4."""
    try:
        beats, beat_type = (int(x) for x in str(meter).split("/", 1))
        if beats <= 0 or beat_type not in (1, 2, 4, 8, 16):
            raise ValueError
    except Exception:
        beats, beat_type = 4, 4
    return beats, beat_type, max(1, int(round(beats * 16 / beat_type)))


def quantize_notes(notes: Iterable[tuple[float, float, int]], seconds_per_quarter: float,
                   ) -> list[tuple[int, int, int]]:
    """(Start s, Ende s, Tonhöhe) -> (Start 16tel, Ende 16tel, Tonhöhe) mit Mindestlänge 1."""
    seconds_per_sixteenth = max(1e-6, float(seconds_per_quarter) / 4.0)
    result: list[tuple[int, int, int]] = []
    for start, end, pitch in notes:
        start16 = max(0, int(round(float(start) / seconds_per_sixteenth)))
        end16 = max(start16 + 1, int(round(float(end) / seconds_per_sixteenth)))
        result.append((start16, end16, int(pitch)))
    return result


def _split_at_barlines(start: int, end: int, bar16: int):
    """Zerlege [start, end) an Taktgrenzen -> [(bar, onset_im_takt, dauer, tie_in, tie_out)]."""
    pieces = []
    cursor = start
    first = True
    while cursor < end:
        bar = cursor // bar16
        stop = min(end, (bar + 1) * bar16)
        pieces.append((bar, cursor - bar * bar16, stop - cursor, not first, stop < end))
        cursor = stop
        first = False
    return pieces


def _fill_with_rests(events: list[Event], bar16: int) -> list[Event]:
    """Fülle Lücken (und den Taktrest) einer Stimme mit Pausen in darstellbaren Werten."""
    filled: list[Event] = []
    cursor = 0
    for event in sorted(events, key=lambda e: e.onset):
        if event.onset > cursor:
            for value in split_into_note_values(event.onset - cursor, bar16):
                filled.append(Event(cursor, value))
                cursor += value
        filled.append(event)
        cursor = event.onset + event.duration
    if cursor < bar16:
        for value in split_into_note_values(bar16 - cursor, bar16):
            filled.append(Event(cursor, value))
            cursor += value
    return filled


def layout_part(notes16: Sequence[tuple[int, int, int]], bar16: int, *,
                max_voices: int = 4, min_bars: int = 1) -> PartLayout:
    """Ordne quantisierte Noten Takten und Stimmen zu."""
    per_bar: dict[int, list[tuple[int, int, int, bool, bool]]] = {}
    for start, end, pitch in notes16:
        for bar, onset, duration, tie_in, tie_out in _split_at_barlines(start, end, bar16):
            per_bar.setdefault(bar, []).append((onset, duration, pitch, tie_in, tie_out))

    bar_total = max(min_bars, (max(per_bar) + 1) if per_bar else 1)
    bars: list[list[list[Event]]] = []
    truncated = 0
    note_count = len(notes16)

    for bar in range(bar_total):
        pieces = per_bar.get(bar, [])
        # gleiche (Beginn, Dauer) -> Akkord; doppelte Tonhöhen entfernen
        grouped: dict[tuple[int, int], dict[int, NoteHead]] = {}
        for onset, duration, pitch, tie_in, tie_out in pieces:
            head = grouped.setdefault((onset, duration), {}).get(pitch)
            if head is None:
                grouped[(onset, duration)][pitch] = NoteHead(pitch, tie_in, tie_out)
            else:
                head.tie_in = head.tie_in or tie_in
                head.tie_out = head.tie_out or tie_out
        chords = [(onset, duration, sorted(heads.values(), key=lambda h: h.pitch))
                  for (onset, duration), heads in grouped.items()]
        chords.sort(key=lambda item: (item[0], -item[1]))

        voices: list[list[Event]] = []
        voice_end: list[int] = []
        for onset, duration, heads in chords:
            target = next((i for i, end in enumerate(voice_end) if end <= onset), None)
            if target is None and len(voices) < max_voices:
                voices.append([])
                voice_end.append(0)
                target = len(voices) - 1
            if target is None:
                # Alle Stimmen belegt: die Stimme mit dem frühesten Ende wählen und die
                # dort noch klingende Note an diesem Einsatz kürzen (Notenbeginn bleibt erhalten).
                target = min(range(len(voices)), key=lambda i: voice_end[i])
                previous = voices[target][-1]
                if previous.onset == onset:
                    known = {h.pitch for h in previous.heads}
                    previous.heads.extend(h for h in heads if h.pitch not in known)
                    previous.heads.sort(key=lambda h: h.pitch)
                    truncated += len(heads)
                    continue
                previous.duration = max(1, onset - previous.onset)
                for head in previous.heads:
                    head.tie_out = False
                truncated += len(previous.heads)
                voice_end[target] = onset
            # nicht darstellbare Dauern in gebundene Teile zerlegen
            parts = split_into_note_values(duration, bar16)
            cursor = onset
            for index, value in enumerate(parts):
                piece_heads = [
                    NoteHead(h.pitch,
                             tie_in=h.tie_in if index == 0 else True,
                             tie_out=h.tie_out if index == len(parts) - 1 else True)
                    for h in heads
                ]
                voices[target].append(Event(cursor, value, piece_heads))
                cursor += value
            voice_end[target] = onset + duration

        if not voices:
            voices = [[]]
        bars.append([_fill_with_rests(voice, bar16) for voice in voices])

    return PartLayout(bars=bars, sixteenths_per_bar=bar16,
                      truncated_notes=truncated, note_count=note_count)


def median_pitch(notes16: Sequence[tuple[int, int, int]]) -> float:
    pitches = sorted(p for _, _, p in notes16)
    if not pitches:
        return 60.0
    mid = len(pitches) // 2
    return float(pitches[mid] if len(pitches) % 2 else (pitches[mid - 1] + pitches[mid]) / 2)


def choose_clef(notes16: Sequence[tuple[int, int, int]]) -> str:
    """'F' für tiefe Stimmen (Bass), sonst 'G'."""
    return "F" if median_pitch(notes16) < 54 else "G"


# -- Akkordsymbole ----------------------------------------------------------------------

_CHORD_KINDS = {
    "": "major", "m": "minor", "dim": "diminished", "aug": "augmented",
    "sus2": "suspended-second", "sus4": "suspended-fourth",
    "7": "dominant", "maj7": "major-seventh", "m7": "minor-seventh",
}


def parse_chord(symbol: str) -> tuple[str, int, str, str] | None:
    """"F#m" -> ("F", +1, "minor", "m"); Pausen-/Fehlwerte ("N.C.") -> None."""
    match = re.match(r"^([A-G])(#|b)?(.*)$", (symbol or "").strip())
    if not match:
        return None
    step, accidental, suffix = match.group(1), match.group(2), match.group(3)
    kind = _CHORD_KINDS.get(suffix)
    if kind is None:
        return None
    return step, (1 if accidental == "#" else -1 if accidental == "b" else 0), kind, suffix


def respell_chord(symbol: str, use_flats: bool) -> str:
    """"A#m" -> "Bbm" (bzw. umgekehrt), passend zur Schreibweise der Tonart."""
    match = re.match(r"^([A-G](?:#|b)?)(.*)$", (symbol or "").strip())
    if not match or match.group(1) not in _NAME_TO_PC:
        return symbol
    names = FLAT_NAMES if use_flats else SHARP_NAMES
    return names[_NAME_TO_PC[match.group(1)]] + match.group(2)


def chord_segments_to_bars(segments: Iterable[dict], seconds_per_bar: float) -> dict[int, str]:
    """Ordne Akkord-Segmente der Analyse (start_seconds, chord) dem nächstliegenden Taktanfang zu."""
    result: dict[int, str] = {}
    if seconds_per_bar <= 0:
        return result
    last = None
    for segment in segments or ():
        chord = str(segment.get("chord", "")).strip()
        if not chord or chord == "N.C.":
            continue
        bar = int(math.floor(float(segment.get("start_seconds", 0.0)) / seconds_per_bar + 0.5))
        if chord != last:
            result.setdefault(bar, chord)
            last = chord
    return result
