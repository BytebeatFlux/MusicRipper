from pathlib import Path

from core.worker_tasks import cleanup_skipped_output


def test_skipping_midi_preserves_reusable_source_stems(tmp_path):
    output = tmp_path / "MIDI"
    stems = output / "_source_stems"
    stems.mkdir(parents=True)
    (stems / "vocals.wav").write_bytes(b"reusable")
    (output / "melody_chords.mid").write_bytes(b"partial midi")
    (output / "notes.txt").write_text("partial", encoding="utf-8")

    cleanup_skipped_output("midi", output)

    assert (stems / "vocals.wav").read_bytes() == b"reusable"
    assert not (output / "melody_chords.mid").exists()
    assert not (output / "notes.txt").exists()


def test_skipping_other_task_removes_its_partial_output(tmp_path):
    output = tmp_path / "Stemtrennung"
    output.mkdir()
    (output / "drums.wav").write_bytes(b"partial")

    cleanup_skipped_output("stems", output)

    assert not output.exists()
