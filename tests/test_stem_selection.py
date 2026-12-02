from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from core.stem_selection import resolve_stem_outputs


def test_quick_presets_are_resolved_for_one_click_selection():
    assert resolve_stem_outputs("instrumental", model_name="htdemucs_ft") == ("instrumental",)
    assert resolve_stem_outputs("vocals", model_name="htdemucs_ft") == ("vocals",)
    assert resolve_stem_outputs("vocals_instrumental", model_name="htdemucs_ft") == ("vocals", "instrumental")
    assert resolve_stem_outputs("all_stems", model_name="htdemucs_ft") == ("vocals", "drums", "bass", "other")
    assert resolve_stem_outputs("all_stems", model_name="htdemucs_6s") == (
        "vocals", "drums", "bass", "other", "guitar", "piano"
    )


def test_custom_output_rejects_guitar_or_piano_without_6s():
    with pytest.raises(ValueError, match="HT-Demucs 6s"):
        resolve_stem_outputs("custom", ["instrumental", "piano"], "htdemucs_ft")
    with pytest.raises(ValueError, match="mindestens eine"):
        resolve_stem_outputs("custom", [], "htdemucs_ft")


def test_instrumental_only_keeps_vocals_hidden_for_later_transcription(tmp_path: Path, monkeypatch):
    import core.stems as stems

    source = tmp_path / "source.wav"
    samples = np.zeros((4410, 2), dtype=np.float32)
    sf.write(source, samples, 44100)
    cache = tmp_path / "cache"
    destination = tmp_path / "output"

    def fake_torch_demucs(source_path, output_dir, selected_model, cache_root, allow_download, callback):
        output_dir.mkdir(parents=True, exist_ok=True)
        result = {}
        for name in ("vocals", "drums", "bass", "other"):
            path = output_dir / f"{name}.wav"
            sf.write(path, samples, 44100)
            result[name] = path
        instrumental = output_dir / "instrumental_full.wav"
        sf.write(instrumental, samples, 44100)
        result["instrumental_full"] = instrumental
        return result

    monkeypatch.setattr(stems, "get_model_cache_dir", lambda: cache)
    monkeypatch.setattr(stems, "_run_torch_demucs", fake_torch_demucs)
    monkeypatch.setattr(stems, "export_first_three_minutes", lambda src, dst, max_seconds=180: Path(dst).write_bytes(b"mp3"))

    result = stems.separate_song(
        source, destination, model_name="htdemucs_ft", engine="torch",
        requested_outputs=("instrumental",), preserve_vocals_internal=True,
    )

    assert (destination / "instrumental_full.wav").is_file()
    assert (destination / "instrumental_first_3min.mp3").is_file()
    assert (destination / "_internal" / "vocals.wav").is_file()
    assert not (destination / "vocals.wav").exists()
    assert not (destination / "drums.wav").exists()
    assert not (destination / "bass.wav").exists()
    assert not (destination / "other.wav").exists()
    assert result.vocals_wav == destination / "_internal" / "vocals.wav"
    assert result.stem_files == {}


def test_vocals_only_does_not_leave_instrumental_outputs(tmp_path: Path, monkeypatch):
    import core.stems as stems

    source = tmp_path / "source.wav"
    samples = np.zeros((4410, 2), dtype=np.float32)
    sf.write(source, samples, 44100)
    destination = tmp_path / "output"

    def fake_torch_demucs(source_path, output_dir, selected_model, cache_root, allow_download, callback):
        output_dir.mkdir(parents=True, exist_ok=True)
        result = {}
        for name in ("vocals", "drums", "bass", "other"):
            path = output_dir / f"{name}.wav"
            sf.write(path, samples, 44100)
            result[name] = path
        instrumental = output_dir / "instrumental_full.wav"
        sf.write(instrumental, samples, 44100)
        result["instrumental_full"] = instrumental
        return result

    monkeypatch.setattr(stems, "get_model_cache_dir", lambda: tmp_path / "cache")
    monkeypatch.setattr(stems, "_run_torch_demucs", fake_torch_demucs)

    result = stems.separate_song(
        source, destination, model_name="htdemucs_ft", engine="torch",
        requested_outputs=("vocals",), preserve_vocals_internal=False,
    )

    assert (destination / "vocals.wav").is_file()
    assert not (destination / "instrumental_full.wav").exists()
    assert not (destination / "instrumental_first_3min.mp3").exists()
    assert set(result.stem_files) == {"vocals"}


def test_internal_midi_stage_always_requests_all_six_sources():
    from core.stem_selection import outputs_for_separation_task, STEMS_6

    outputs, keep_internal = outputs_for_separation_task(
        "midi_stems", ("instrumental",), preserve_vocals_internal=True
    )
    assert outputs == STEMS_6
    assert keep_internal is False


def test_automatic_vocal_prerequisite_can_produce_internal_only_output():
    from core.stem_selection import outputs_for_separation_task

    outputs, keep_internal = outputs_for_separation_task(
        "stems", (), preserve_vocals_internal=True
    )
    assert outputs == ()
    assert keep_internal is True
