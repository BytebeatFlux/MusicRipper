"""Tests der reinen Notationsschicht und des darauf aufbauenden Partitur-Exports."""
import xml.etree.ElementTree as ET

import pretty_midi

from core import notation as nt
from core.score_export import export_score_bundle


def test_key_spelling_uses_flats_where_fewer_accidentals():
    # Früher fielen A#/D#/G# Dur auf C-Dur (0 Vorzeichen) zurück.
    assert nt.parse_key("A# major").fifths == -2 and nt.parse_key("A# major").root == "Bb"
    assert nt.parse_key("D# major").fifths == -3
    assert nt.parse_key("G# major").fifths == -4
    assert nt.parse_key("C# major").fifths == -5          # Db-Dur statt 7 Kreuze
    assert nt.parse_key("A# minor").fifths == -5          # Bb-Moll
    assert nt.parse_key("A minor").fifths == 0
    assert nt.parse_key("F# minor").fifths == 3
    assert nt.parse_key("Unbekannt").fifths == 0
    assert nt.parse_key("Bb major").use_flats and not nt.parse_key("G major").use_flats


def test_every_key_roundtrips_to_a_valid_abc_header():
    for name in nt.SHARP_NAMES:
        for mode in ("major", "minor"):
            key = nt.parse_key(f"{name} {mode}")
            assert -7 <= key.fifths <= 7
            assert key.abc[0] in "ABCDEFG"


def test_split_into_note_values_is_exact():
    for duration in range(1, 40):
        parts = nt.split_into_note_values(duration)
        assert sum(parts) == duration
        assert all(p in nt.NOTE_VALUES for p in parts)
    assert nt.split_into_note_values(5) == [4, 1]
    assert nt.split_into_note_values(14, 12) == [12, 2]


def test_notes_crossing_barlines_are_tied_and_every_voice_fills_the_bar():
    layout = nt.layout_part([(12, 20, 60)], 16)          # beginnt in Takt 1, endet in Takt 2
    assert layout.bar_count == 2
    first = [e for e in layout.bars[0][0] if not e.is_rest][0]
    second = [e for e in layout.bars[1][0] if not e.is_rest][0]
    assert first.heads[0].tie_out and second.heads[0].tie_in
    for bar in layout.bars:
        for voice in bar:
            assert sum(e.duration for e in voice) == 16


def test_overlapping_notes_get_separate_voices():
    layout = nt.layout_part([(0, 16, 48), (0, 4, 60), (4, 8, 62), (8, 12, 64)], 16)
    assert len(layout.bars[0]) == 2          # Bassnote + Melodie in zwei Stimmen
    assert layout.truncated_notes == 0
    for voice in layout.bars[0]:
        assert sum(e.duration for e in voice) == 16


def test_voice_overflow_truncates_instead_of_losing_note_starts():
    notes = [(0, 16, 40 + i) for i in range(3)] + [(0, 16, 60), (4, 8, 70)]
    layout = nt.layout_part(notes, 16, max_voices=2)
    starts = sum(1 for v in layout.bars[0] for e in v if not e.is_rest for _ in e.heads)
    assert starts >= 5 or layout.truncated_notes > 0
    for voice in layout.bars[0]:
        assert sum(e.duration for e in voice) == 16


def test_chord_symbols_and_clef():
    assert nt.parse_chord("F#m") == ("F", 1, "minor", "m")
    assert nt.parse_chord("Bbsus4")[2] == "suspended-fourth"
    assert nt.parse_chord("N.C.") is None
    segs = [{"start_seconds": 0, "chord": "C"}, {"start_seconds": 2.0, "chord": "G"},
            {"start_seconds": 4.0, "chord": "G"}, {"start_seconds": 6.0, "chord": "N.C."}]
    assert nt.chord_segments_to_bars(segs, 2.0) == {0: "C", 1: "G"}
    assert nt.respell_chord("A#m", True) == "Bbm" and nt.respell_chord("Bb", False) == "A#"
    assert nt.choose_clef([(0, 4, 36)]) == "F" and nt.choose_clef([(0, 4, 72)]) == "G"


def _midi(path, notes_by_instrument):
    midi = pretty_midi.PrettyMIDI(initial_tempo=120)
    for name, notes in notes_by_instrument.items():
        instrument = pretty_midi.Instrument(program=0, name=name)
        for start, end, pitch in notes:
            instrument.notes.append(pretty_midi.Note(velocity=90, pitch=pitch, start=start, end=end))
        midi.instruments.append(instrument)
    midi.write(str(path))


def test_export_writes_valid_musicxml_with_voices_ties_key_and_harmony(tmp_path):
    midi_path = tmp_path / "x.mid"
    _midi(midi_path, {
        "Piano": [(0.0, 2.0, 48), (0.0, 0.5, 60), (0.5, 1.0, 62), (1.0, 1.5, 64), (1.75, 2.6, 65)],
        "Bass": [(0.0, 0.5, 36), (0.5, 1.0, 38)],
    })
    analysis = {"bpm": 120, "meter": "4/4", "key": "A# major", "key_confidence": 0.8,
                "chord_progression": ["A#", "F"],
                "chord_segments": [{"start_seconds": 0.0, "chord": "A#"}, {"start_seconds": 2.0, "chord": "F"}]}
    files = export_score_bundle(midi_path, tmp_path / "score", analysis, title="T")
    root = ET.parse(files["musicxml"]).getroot()
    assert root.find("part/measure/attributes/key/fifths").text == "-2"
    assert len(root.findall("part")) == 2
    # Jede Stimme jedes Taktes summiert sich exakt auf die Taktlänge (1920 Ticks bei 4/4)
    for part in root.findall("part"):
        for measure in part.findall("measure"):
            per_voice: dict[str, int] = {}
            for note in measure.findall("note"):
                if note.find("chord") is not None:
                    continue
                voice = note.find("voice").text
                per_voice[voice] = per_voice.get(voice, 0) + int(note.find("duration").text)
            assert per_voice and all(total == 1920 for total in per_voice.values()), per_voice
    assert root.find("part/measure/harmony/root/root-step") is not None
    assert root.find(".//part[@id='P2']/measure/attributes/clef/sign").text == "F"
    abc = files["abc"].read_text(encoding="utf-8")
    assert "K:Bb" in abc and '"Bb"' in abc and '"A#"' not in abc
