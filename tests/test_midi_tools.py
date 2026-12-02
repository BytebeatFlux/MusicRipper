import pretty_midi

from core.midi_tools import STEM_PROGRAMS, program_for_stem, retempo_midi


def test_stems_map_to_general_midi_programs():
    assert program_for_stem("bass") == 33 and program_for_stem("guitar") == 25
    assert program_for_stem("vocals") == 54 and program_for_stem("unbekannt") == 0
    assert all(0 <= value <= 127 for value in STEM_PROGRAMS.values())


def test_retempo_keeps_notes_and_sets_tempo_and_meter(tmp_path):
    source = pretty_midi.PrettyMIDI(initial_tempo=120)
    instrument = pretty_midi.Instrument(program=0, name="Piano")
    instrument.notes.append(pretty_midi.Note(velocity=90, pitch=60, start=0.0, end=0.5))
    source.instruments.append(instrument)
    source.write(str(tmp_path / "in.mid"))
    target = retempo_midi(tmp_path / "in.mid", tmp_path / "out" / "daw.mid", 97.0, "6/8")
    result = pretty_midi.PrettyMIDI(str(target))
    try:
        estimated_tempo = result.estimate_tempo()
    except ValueError:  # PrettyMIDI cannot infer a global tempo from a single note.
        _times, tempi = result.get_tempo_changes()
        estimated_tempo = float(tempi[0])
    assert abs(estimated_tempo - 97.0) < 1.0
    assert len(result.instruments[0].notes) == 1
    assert abs(result.instruments[0].notes[0].end - 0.5) < 0.01   # absolute Zeit bleibt erhalten
    assert (result.time_signature_changes[0].numerator, result.time_signature_changes[0].denominator) == (6, 8)
