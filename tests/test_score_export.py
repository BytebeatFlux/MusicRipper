import xml.etree.ElementTree as ET

import pretty_midi

from core.score_export import export_score_bundle


def test_score_bundle_exports_musicxml_abc_and_text(tmp_path):
    midi = pretty_midi.PrettyMIDI(initial_tempo=120)
    piano = pretty_midi.Instrument(program=0, name="Piano")
    piano.notes.extend([
        pretty_midi.Note(velocity=90, pitch=60, start=0.0, end=0.5),
        pretty_midi.Note(velocity=85, pitch=64, start=0.5, end=1.0),
        pretty_midi.Note(velocity=88, pitch=67, start=1.0, end=1.5),
    ])
    midi.instruments.append(piano)
    midi_path = tmp_path / "sample.mid"
    midi.write(str(midi_path))

    output = export_score_bundle(
        midi_path,
        tmp_path / "score",
        {"bpm": 120, "meter": "4/4", "key": "C major", "key_confidence": 0.9},
    )

    assert output["musicxml"].is_file()
    assert output["abc"].is_file()
    assert output["text"].is_file()
    root = ET.parse(output["musicxml"]).getroot()
    assert root.tag == "score-partwise"
    assert "K:C" in output["abc"].read_text(encoding="utf-8")
    text = output["text"].read_text(encoding="utf-8")
    assert "Tonart: C major" in text
    assert "Piano" in text
