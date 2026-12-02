from __future__ import annotations

import xml.etree.ElementTree as ET

import pretty_midi

from core.mastering import PROFILES, _filters
from core.score_export import export_score_bundle


def _make_test_midi(path):
    midi = pretty_midi.PrettyMIDI(initial_tempo=112)
    piano = pretty_midi.Instrument(program=0, name="Piano")
    piano.notes.extend(
        [
            pretty_midi.Note(velocity=90, pitch=60, start=0.0, end=0.4),
            pretty_midi.Note(velocity=88, pitch=64, start=0.5, end=0.9),
            pretty_midi.Note(velocity=86, pitch=67, start=1.0, end=1.4),
        ]
    )
    midi.instruments.append(piano)
    midi.write(str(path))


def test_partitur_export_writes_musicxml_abc_and_text(tmp_path):
    midi_path = tmp_path / "demo.mid"
    _make_test_midi(midi_path)

    files = export_score_bundle(
        midi_path,
        tmp_path / "score",
        {
            "bpm": 112,
            "meter": "4/4",
            "key": "C major",
            "key_confidence": 0.9,
            "chord_progression": ["C", "F", "G"],
        },
        title="Demo Song",
    )

    assert set(files) == {"musicxml", "abc", "text"}
    for file_path in files.values():
        assert file_path.is_file() and file_path.stat().st_size > 0
    root = ET.parse(files["musicxml"]).getroot()
    assert root.tag == "score-partwise"
    assert "Demo Song" in files["text"].read_text(encoding="utf-8")
    assert "K:C" in files["abc"].read_text(encoding="utf-8")


def test_all_mastering_profiles_have_explicit_dynamics_and_no_hidden_processing():
    metrics = {
        "peak_dbfs": -2.0,
        "rms_dbfs": -14.0,
        "crest_db": 12.0,
        "low_band_ratio": 0.10,
        "high_band_ratio": 0.08,
    }
    assert set(PROFILES) == {"auto", "neutral", "bass", "clarity", "smooth", "warm", "streaming", "wide", "vocal", "punch", "reference"}
    for profile in PROFILES:
        curve = [(100.0, 1.0), (1000.0, 0.0), (8000.0, -1.0)] if profile == "reference" else None
        filters, notes = _filters(profile, 0.6, metrics, reference_curve=curve)
        assert not any(item.startswith("acompressor=") for item in filters)
        assert not any(item.startswith("alimiter=") for item in filters)
        assert notes
