from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import pretty_midi

from core import notation as nt
from core.version import APP_NAME, APP_VERSION

DIVISIONS = 480            # pro Viertelnote
TICKS_PER_16TH = DIVISIONS // 4


def _instrument_notes(instrument) -> list[tuple[float, float, int]]:
    return [(n.start, n.end, n.pitch) for n in instrument.notes if n.end > n.start]


def _add_pitch(note_el: ET.Element, midi_pitch: int, use_flats: bool) -> None:
    pitch_el = ET.SubElement(note_el, "pitch")
    step, alter, octave = nt.spell_pitch(midi_pitch, use_flats)
    ET.SubElement(pitch_el, "step").text = step
    if alter:
        ET.SubElement(pitch_el, "alter").text = str(alter)
    ET.SubElement(pitch_el, "octave").text = str(octave)




def _write_event(measure: ET.Element, event: nt.Event, voice: int, use_flats: bool) -> None:
    note_type, dots = nt.NOTE_VALUES[event.duration]
    if event.is_rest:
        note_el = ET.SubElement(measure, "note")
        ET.SubElement(note_el, "rest")
        ET.SubElement(note_el, "duration").text = str(event.duration * TICKS_PER_16TH)
        ET.SubElement(note_el, "voice").text = str(voice)
        ET.SubElement(note_el, "type").text = note_type
        for _ in range(dots):
            ET.SubElement(note_el, "dot")
        return
    for index, head in enumerate(event.heads):
        note_el = ET.SubElement(measure, "note")
        if index > 0:
            ET.SubElement(note_el, "chord")
        _add_pitch(note_el, head.pitch, use_flats)
        ET.SubElement(note_el, "duration").text = str(event.duration * TICKS_PER_16TH)
        if head.tie_in:
            ET.SubElement(note_el, "tie", type="stop")
        if head.tie_out:
            ET.SubElement(note_el, "tie", type="start")
        ET.SubElement(note_el, "voice").text = str(voice)
        ET.SubElement(note_el, "type").text = note_type
        for _ in range(dots):
            ET.SubElement(note_el, "dot")
        if head.tie_in or head.tie_out:
            notations = ET.SubElement(note_el, "notations")
            if head.tie_in:
                ET.SubElement(notations, "tied", type="stop")
            if head.tie_out:
                ET.SubElement(notations, "tied", type="start")


def _write_harmony(measure: ET.Element, chord: str) -> None:
    parsed = nt.parse_chord(chord)
    if parsed is None:
        return
    step, alter, kind, suffix = parsed
    harmony = ET.SubElement(measure, "harmony")
    root = ET.SubElement(harmony, "root")
    ET.SubElement(root, "root-step").text = step
    if alter:
        ET.SubElement(root, "root-alter").text = str(alter)
    kind_el = ET.SubElement(harmony, "kind", text=suffix)
    kind_el.text = kind


def _prepare_parts(midi: pretty_midi.PrettyMIDI, bpm: float, bar16: int):
    seconds_per_quarter = 60.0 / max(1.0, float(bpm))
    parts = []
    instruments = [i for i in midi.instruments if not getattr(i, "is_drum", False)]
    for idx, instrument in enumerate(instruments, start=1):
        name = (instrument.name or f"Spur {idx}").strip() or f"Spur {idx}"
        notes16 = nt.quantize_notes(_instrument_notes(instrument), seconds_per_quarter)
        parts.append((name, notes16))
    if not parts:
        parts = [("Unbekannt", [])]
    return parts, seconds_per_quarter


def build_layouts(midi: pretty_midi.PrettyMIDI, bpm: float, meter: str):
    beats, beat_type, bar16 = nt.meter_to_sixteenths(meter)
    parts, spq = _prepare_parts(midi, bpm, bar16)
    layouts = [(name, notes16, nt.layout_part(notes16, bar16)) for name, notes16 in parts]
    bar_total = max(layout.bar_count for _, _, layout in layouts)
    # alle Systeme gleich lang machen
    for _, notes16, layout in layouts:
        while layout.bar_count < bar_total:
            layout.bars.append([nt._fill_with_rests([], bar16)])
    return layouts, (beats, beat_type, bar16), spq


def _musicxml(midi: pretty_midi.PrettyMIDI, title: str, bpm: float, meter: str, key: str,
              chord_segments: list[dict] | None = None) -> bytes:
    key_info = nt.parse_key(key)
    layouts, (beats, beat_type, bar16), spq = build_layouts(midi, bpm, meter)
    measure_ticks = bar16 * TICKS_PER_16TH
    bar_seconds = spq * bar16 / 4.0
    chord_by_bar = nt.chord_segments_to_bars(chord_segments or [], bar_seconds)

    root = ET.Element("score-partwise", version="4.0")
    work = ET.SubElement(root, "work")
    ET.SubElement(work, "work-title").text = title
    identification = ET.SubElement(root, "identification")
    encoding = ET.SubElement(identification, "encoding")
    ET.SubElement(encoding, "software").text = f"{APP_NAME} {APP_VERSION}"
    part_list = ET.SubElement(root, "part-list")
    for idx, (name, _, _) in enumerate(layouts, start=1):
        score_part = ET.SubElement(part_list, "score-part", id=f"P{idx}")
        ET.SubElement(score_part, "part-name").text = name

    for idx, (name, notes16, layout) in enumerate(layouts, start=1):
        part = ET.SubElement(root, "part", id=f"P{idx}")
        clef_sign = nt.choose_clef(notes16)
        for bar_index, voices in enumerate(layout.bars):
            measure = ET.SubElement(part, "measure", number=str(bar_index + 1))
            if bar_index == 0:
                attributes = ET.SubElement(measure, "attributes")
                ET.SubElement(attributes, "divisions").text = str(DIVISIONS)
                key_el = ET.SubElement(attributes, "key")
                ET.SubElement(key_el, "fifths").text = str(key_info.fifths)
                ET.SubElement(key_el, "mode").text = key_info.mode
                time_el = ET.SubElement(attributes, "time")
                ET.SubElement(time_el, "beats").text = str(beats)
                ET.SubElement(time_el, "beat-type").text = str(beat_type)
                clef = ET.SubElement(attributes, "clef")
                ET.SubElement(clef, "sign").text = clef_sign
                ET.SubElement(clef, "line").text = "4" if clef_sign == "F" else "2"
                direction = ET.SubElement(measure, "direction", placement="above")
                direction_type = ET.SubElement(direction, "direction-type")
                metronome = ET.SubElement(direction_type, "metronome")
                ET.SubElement(metronome, "beat-unit").text = "quarter"
                ET.SubElement(metronome, "per-minute").text = str(round(bpm, 1))
                ET.SubElement(direction, "sound", tempo=str(round(bpm, 1)))
            if idx == 1 and bar_index in chord_by_bar:
                _write_harmony(measure, nt.respell_chord(chord_by_bar[bar_index], key_info.use_flats))
            for voice_no, events in enumerate(voices, start=1):
                if voice_no > 1:
                    backup = ET.SubElement(measure, "backup")
                    ET.SubElement(backup, "duration").text = str(measure_ticks)
                for event in events:
                    _write_event(measure, event, voice_no, key_info.use_flats)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _abc_event(event: nt.Event, use_flats: bool) -> str:
    length = "" if event.duration == 1 else str(event.duration)
    if event.is_rest:
        return "z" + length
    if len(event.heads) == 1:
        head = event.heads[0]
        return nt.abc_pitch(head.pitch, use_flats) + length + ("-" if head.tie_out else "")
    inner = "".join(nt.abc_pitch(h.pitch, use_flats) + ("-" if h.tie_out else "") for h in event.heads)
    return "[" + inner + "]" + length


def _abc(midi: pretty_midi.PrettyMIDI, title: str, bpm: float, meter: str, key: str,
         chord_segments: list[dict] | None = None) -> str:
    key_info = nt.parse_key(key)
    layouts, (beats, beat_type, bar16), spq = build_layouts(midi, bpm, meter)
    chord_by_bar = nt.chord_segments_to_bars(chord_segments or [], spq * bar16 / 4.0)
    lines = ["X:1", f"T:{title}", f"M:{beats}/{beat_type}", "L:1/16",
             f"Q:1/4={round(bpm, 1)}", f"K:{key_info.abc}"]
    for idx, (name, notes16, layout) in enumerate(layouts, start=1):
        clef = "bass" if nt.choose_clef(notes16) == "F" else "treble"
        voice_count = max(len(v) for v in layout.bars)
        for voice_no in range(voice_count):
            label = f"{idx}" if voice_count == 1 else f"{idx}.{voice_no + 1}"
            display = name.replace('"', "'") + (f" ({voice_no + 1})" if voice_count > 1 else "")
            lines.append(f'V:{label} name="{display}" clef={clef}')
            tokens: list[str] = []
            for bar_index, voices in enumerate(layout.bars):
                events = voices[voice_no] if voice_no < len(voices) else nt._fill_with_rests([], bar16)
                text = " ".join(_abc_event(e, key_info.use_flats) for e in events)
                if idx == 1 and voice_no == 0 and bar_index in chord_by_bar:
                    text = f'"{nt.respell_chord(chord_by_bar[bar_index], key_info.use_flats)}"' + text
                tokens.append(text)
            rows = [" | ".join(tokens[i:i + 4]) + " |" for i in range(0, len(tokens), 4)]
            lines.extend(rows)
    return "\n".join(lines) + "\n"


def export_score_bundle(midi_path: str | Path, output_dir: str | Path,
                        analysis: Any | None = None, *, title: str | None = None) -> dict[str, Path]:
    """Export a MIDI-derived MusicXML score, ABC notation and readable note list.

    The notation is a transcription aid; MIDI note quantization and automatic
    key/meter analysis can still require manual correction in a score editor.
    """
    source = Path(midi_path).expanduser().resolve()
    destination = Path(output_dir).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(f"MIDI-Datei nicht gefunden: {source}")
    destination.mkdir(parents=True, exist_ok=True)
    midi = pretty_midi.PrettyMIDI(str(source))

    def read_field(name: str, default):
        if analysis is None:
            return default
        if isinstance(analysis, dict):
            return analysis.get(name, default)
        return getattr(analysis, name, default)

    bpm = float(read_field("bpm", 120) or 120)
    meter = str(read_field("meter", "4/4") or "4/4")
    key = str(read_field("key", "Unbekannt") or "Unbekannt")
    confidence = float(read_field("key_confidence", 0.0) or 0.0)
    chords = read_field("chord_progression", ()) or ()
    segments = [s if isinstance(s, dict) else getattr(s, "__dict__", {})
                for s in (read_field("chord_segments", ()) or ())]
    title = (title or source.stem).strip() or source.stem
    title = re.sub(r'[<>:"/\\|?*]+', "_", title).strip(" ._") or source.stem

    xml_path = destination / f"{title}_Partitur.musicxml"
    abc_path = destination / f"{title}_Partitur.abc"
    txt_path = destination / f"{title}_Notenliste.txt"
    xml_path.write_bytes(_musicxml(midi, title, bpm, meter, key, segments))
    abc_path.write_text(_abc(midi, title, bpm, meter, key, segments), encoding="utf-8")

    rows = [
        f"Titel: {title}", f"Tonart: {key}",
        f"Tonart-Konfidenz: {confidence:.0%}",
        f"Tempo: {bpm:.1f} BPM", f"Taktart: {meter}",
        "Akkordfolge (geschätzt): " + (" | ".join(str(x) for x in chords) if chords else "nicht verfügbar"),
        "", "Noten pro Spur:",
    ]
    for index, instrument in enumerate(midi.instruments, start=1):
        name = instrument.name or f"Spur {index}"
        rows.append(f"\n[{name}] – {len(instrument.notes)} erkannte Noten")
        for note in sorted(instrument.notes, key=lambda n: (n.start, n.pitch)):
            note_name = pretty_midi.note_number_to_name(note.pitch)
            rows.append(f"{note.start:09.3f}s  {note_name:<5}  Dauer {note.end-note.start:.3f}s  Velocity {note.velocity}")
    rows.extend([
        "", "Hinweis:",
        "Die Partitur wird aus der automatisch erkannten MIDI-Datei erzeugt.",
        "Tonart, Taktart, Notenlängen und Instrumentenzuordnung sind Schätzungen; bitte vor Veröffentlichung musikalisch prüfen.",
        "MusicXML kann in MuseScore und anderen Notensatzprogrammen weiterbearbeitet werden.",
    ])
    txt_path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return {"musicxml": xml_path, "abc": abc_path, "text": txt_path}
